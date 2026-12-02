"""Temporal expressions in news, by four extractors that can be compared.

Each extractor returns the calendar days an article names, as
``[(date, position, kind)]``: ``position`` is the character offset in the text
it was given (so callers can tell headline and lead from the rest), ``kind``
says how the day was found. Only day-granular values are returned; a month, a
year or a week pins no day and cannot give δ = 0.

- :func:`regex_v1`: the linker's ``stated_dates_typed`` as it is
  (``linking.py``), restricted to its day-granular kinds;
- :func:`regex_v2`: the same with two fixes. A weekday that is the publication
  weekday is that day, not a week earlier ("early Sunday" in Sunday's paper),
  and yesterday / last night / overnight / today / tonight / this morning are
  resolved;
- :func:`heideltime`: HeidelTime 2.2.1 standalone (Strötgen & Gertz, 2013) in
  *news* mode with the publication date as document creation time, with
  TreeTagger part-of-speech tags or without (``pos="no"``);
- :func:`llm_dates`: the vLLM server, asked for every expression with its
  normalised day, the same task HeidelTime does.

HeidelTime and TreeTagger live in ``local/tools`` (not in git; see
``docs/temporal_benchmark.md`` for the install). Their answers are cached per
text under ``data/interim/heideltime/``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import config
from . import linking

TOOLS = config.REPO_ROOT / "local" / "tools"
HEIDELTIME_DIR = TOOLS / "heideltime-standalone"
HEIDELTIME_JAR = HEIDELTIME_DIR / "de.unihd.dbs.heideltime.standalone.jar"
CACHE_DIR = config.DATA_DIR / "interim" / "heideltime"

Found = list[tuple[dt.date, int, str]]

# ── regex ────────────────────────────────────────────────────────────────────
_DAY_KINDS = {"month_day_year", "month_day", "weekday"}


def _positions(pattern: re.Pattern, text: str) -> list[int]:
    return [m.start() for m in pattern.finditer(text)]


def regex_v1(text: str, published: dt.date | None) -> Found:
    """The linker's dates as they are, day-granular kinds only.

    ``stated_dates_typed`` returns no offsets, so each date is placed at the
    first match of its kind's pattern that produces it (good enough for zones).
    """
    out: Found = []
    md = list(linking._MONTH_DAY_RE.finditer(text))
    wd = list(linking._WEEKDAY_RE.finditer(text))
    found = linking.stated_dates_typed(text, published)
    md_iter, wd_iter = iter(md), iter(wd)
    for date, kind in found:
        if kind not in _DAY_KINDS:
            continue
        m = next(wd_iter if kind == "weekday" else md_iter, None)
        out.append((date, m.start() if m else 0, kind))
    return out


_RELATIVE = [
    (re.compile(r"\byesterday\b", re.I), -1, "yesterday"),
    (re.compile(r"\blast\s+night\b", re.I), -1, "last_night"),
    (re.compile(r"\bovernight\b", re.I), -1, "overnight"),
    (re.compile(r"\b(?:today|tonight|this\s+(?:morning|afternoon|evening))\b", re.I), 0, "today"),
]


def regex_v2(text: str, published: dt.date | None) -> Found:
    """``regex_v1`` with the same-weekday rule fixed and relative days added."""
    out: Found = [f for f in regex_v1(text, published) if f[2] != "weekday"]
    if published is None:
        return out
    for m in linking._WEEKDAY_RE.finditer(text):
        target = linking._WEEKDAYS.index(m.group(1).lower())
        back = (published.weekday() - target) % 7     # same weekday = the publication day
        out.append((published - dt.timedelta(days=back), m.start(), "weekday"))
    for pattern, offset, kind in _RELATIVE:
        for m in pattern.finditer(text):
            out.append((published + dt.timedelta(days=offset), m.start(), kind))
    return sorted(out, key=lambda f: f[1])


# ── HeidelTime ───────────────────────────────────────────────────────────────
_TIMEX_RE = re.compile(r'<TIMEX3 [^>]*?type="(?P<type>\w+)"[^>]*?value="(?P<value>[^"]*)"[^>]*>'
                       r"(?P<text>.*?)</TIMEX3>", re.S)
_DAY_VALUE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_CLOCK_ONLY_RE = re.compile(r"^(?:(?:about|around|at|near|approximately|shortly\s+(?:before|after)|"
                            r"just\s+(?:before|after)|before|after|by|until)\s+)*"
                            r"(?:\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?|noon|midnight)"
                            r"(?:\s+(?:[A-Z]{3}|local\s+time))?$", re.I)


def heideltime_available() -> bool:
    return HEIDELTIME_JAR.exists()


def _config_path(pos: str) -> Path:
    """config.props with TreeTagger's home set; HeidelTime reads it relative to nothing."""
    props = HEIDELTIME_DIR / "config.props"
    text = props.read_text(encoding="utf-8")
    if "SET ME" in text.split("treeTaggerHome", 1)[1].split("\n", 1)[0]:
        text = re.sub(r"^treeTaggerHome = .*$", f"treeTaggerHome = {TOOLS / 'treetagger'}",
                      text, flags=re.M)
        props.write_text(text, encoding="utf-8")
    return props


def _run_heideltime(text: str, published: dt.date, pos: str) -> str:
    key = hashlib.sha256(f"{pos}\x00{published}\x00{text}".encode()).hexdigest()[:24]
    cached = CACHE_DIR / pos / f"{key}.xml"
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        fh.write(text)
        path = fh.name
    cmd = ["java", "-jar", str(HEIDELTIME_JAR), path, "-l", "english", "-t", "news",
           "-dct", published.isoformat(), "-c", str(_config_path(pos))]
    if pos == "no":
        cmd += ["-pos", "no"]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=HEIDELTIME_DIR, timeout=300)
    Path(path).unlink(missing_ok=True)
    if "<TimeML>" not in result.stdout:
        raise RuntimeError(f"HeidelTime failed: {result.stderr[-400:]}")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(result.stdout, encoding="utf-8")
    return result.stdout


def parse_timeml(xml: str) -> Found:
    """Day-granular TIMEX3 values with their offsets in the original text."""
    body = xml.split("<TimeML>", 1)[1].rsplit("</TimeML>", 1)[0].lstrip("\n")
    out: Found = []
    plain_len, last = 0, 0
    for m in _TIMEX_RE.finditer(body):
        # Text before this tag (other tags stripped) advances the plain offset.
        plain_len += len(re.sub(r"<[^>]+>", "", body[last:m.start()]))
        last = m.end()
        day = _DAY_VALUE_RE.match(m.group("value"))
        if day and m.group("type") in ("DATE", "TIME"):
            kind = f"heideltime_{m.group('type').lower()}"
            # A bare clock time ("around 5:41 p.m.") gets the document date from
            # HeidelTime; it names no day of its own.
            if kind == "heideltime_time" and _CLOCK_ONLY_RE.match(m.group("text").strip()):
                kind = "heideltime_clock"
            try:
                out.append((dt.date(int(day[1]), int(day[2]), int(day[3])), plain_len, kind))
            except ValueError:
                pass
        plain_len += len(re.sub(r"<[^>]+>", "", m.group("text")))
    return out


def heideltime(texts: list[tuple[str, dt.date]], pos: str = "treetagger",
               workers: int = 4) -> list[Found]:
    """HeidelTime on many texts (one JVM per text, run in parallel, cached)."""
    def one(item):
        text, published = item
        return parse_timeml(_run_heideltime(text, published, pos))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, texts))


# ── LLM ──────────────────────────────────────────────────────────────────────
LLM_SYSTEM = ("You are a temporal tagger for news articles. You normalise expressions "
              "of time to calendar dates, like TimeML/TIMEX3, and do nothing else.")
LLM_PROMPT = """Document creation date (the publication date): {dct} ({weekday}).

List every expression in the article that refers to a specific calendar day, including
relative ones ("Sunday night", "yesterday", "last week Tuesday", "early Monday"), and
give the day it refers to as YYYY-MM-DD, resolved against the publication date and the
article's tense. Skip expressions that name only a month, a year, a season or a duration.

Answer with JSON only: {{"dates": [{{"text": "<the expression as written>", "value": "YYYY-MM-DD"}}]}}

ARTICLE:
{text}"""
LLM_SCHEMA = {"type": "object", "properties": {"dates": {"type": "array", "items": {
    "type": "object", "properties": {"text": {"type": "string"}, "value": {"type": "string"}},
    "required": ["text", "value"]}}}, "required": ["dates"]}

# The same task with the help a careful user would give: the week up to the
# publication date as a calendar (LLMs get weekday arithmetic wrong; with two
# weeks listed, Qwen3 took the first matching weekday, a week too early), the
# instruction to anchor on the publication date even when the text carries a
# later update stamp, and each distinct expression once (long articles otherwise
# loop on "Sunday").
LLM_PROMPT_CAL = """Document creation date (the publication date): {dct} ({weekday}).
Resolve every relative expression against this date, even if the text mentions a later
update date.

The week up to the publication date, and the days after it:
{calendar}

List every distinct expression in the article that refers to a specific calendar day,
including relative ones ("Sunday night", "yesterday", "last week Tuesday", "early Monday"),
and give the day it refers to as YYYY-MM-DD, resolved against the publication date and
the article's tense. Look the weekday up in the calendar. Give each distinct
(expression, day) pair only once. Skip expressions that name only a month, a year, a
season or a duration.

Answer with JSON only: {{"dates": [{{"text": "<the expression as written>", "value": "YYYY-MM-DD"}}]}}

ARTICLE:
{text}"""
LLM_PROMPTS = {"plain": LLM_PROMPT, "calendar": LLM_PROMPT_CAL}


def _calendar(published: dt.date, before: int = 6, after: int = 3) -> str:
    days = [published + dt.timedelta(days=k) for k in range(-before, after + 1)]
    return "\n".join(f"{d.isoformat()} {d.strftime('%A')}" + ("  <- publication date" if d == published else "")
                     for d in days)


def llm_dates(client, texts: list[tuple[str, dt.date]], max_chars: int = 12_000,
              prompt: str = "plain", max_tokens: int = 1500) -> list[Found | None]:
    """The LLM as a temporal tagger. Offsets come from finding each quoted
    expression in the text (first occurrence); ``None`` where the call failed.

    With a client whose ``thinking`` is on, the answer is free text (a strict
    JSON schema would suppress the reasoning) and the JSON after ``</think>`` is
    read; the cache entry is kept apart with ``variant="thinking"``."""
    from ..llm import extract_json

    def one(item):
        text, published = item
        filled = LLM_PROMPTS[prompt].format(dct=published.isoformat(), weekday=published.strftime("%A"),
                                            calendar=_calendar(published), text=text[:max_chars])
        if client.thinking:
            answer = client.complete(filled, system=LLM_SYSTEM, max_tokens=max_tokens, variant="thinking")
            answer = answer.rsplit("</think>", 1)[-1] if answer and "</think>" in answer else None
        else:
            answer = client.complete(filled, system=LLM_SYSTEM, max_tokens=max_tokens, schema=LLM_SCHEMA)
        parsed = extract_json(answer) if answer else None
        if parsed is None:
            return None
        out: Found = []
        for d in parsed.get("dates", []):
            day = _DAY_VALUE_RE.match(str(d.get("value", "")))
            if not day:
                continue
            try:
                date = dt.date(int(day[1]), int(day[2]), int(day[3]))
            except ValueError:
                continue
            where = text.find(str(d.get("text", ""))) if d.get("text") else -1
            out.append((date, where if where >= 0 else len(text), "llm"))
        return out
    with ThreadPoolExecutor(max_workers=client.concurrency) as pool:
        return list(pool.map(one, texts))
