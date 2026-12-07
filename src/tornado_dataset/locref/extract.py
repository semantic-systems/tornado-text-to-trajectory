"""Step 2a — the LLM extractor: one greedy, schema-constrained pass per whole article.

The answer is parsed, validated against the schema, and each mention's
confidence is computed from the log-probabilities of the tokens that spell its
``text`` value in the raw JSON (mean or minimum, D4). The confidence is the
exponential of that aggregate, i.e. a (geometric-mean) token probability in
[0, 1]; calibration onto observed precision happens in :mod:`.calibration`.

Raw answers, with their token log-probabilities, are cached by :mod:`.llm`,
so every score can be recomputed from stored output (guide §7).
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import jsonschema

from .llm import Answer, Client
from .settings import Settings

_TEXT_VALUE = re.compile(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)"')


def load_prompt(path: Path) -> tuple[str, str]:
    raw = path.read_text(encoding="utf-8")
    if "### SYSTEM" not in raw or "### USER" not in raw:
        raise ValueError(f"{path}: prompt needs '### SYSTEM' and '### USER' sections")
    system, user = raw.split("### USER", 1)
    return system.replace("### SYSTEM", "").strip(), user.strip()


# FIXED (2 Dec 2026, LOCREF.md decision 19): a prompt line that holds only a label and one of
# these fields ("Title: {title}") is left out when the field is empty, in every prompt (extractor,
# adjudicator, roles, readouts). Most development datasets have no title or date (61b).
OMIT_WHEN_EMPTY = ("title", "date", "alternatives")


def fill(template: str, **fields: str) -> str:
    """Placeholder substitution that leaves braces in article text alone.

    Lines consisting of a label and an empty field of :data:`OMIT_WHEN_EMPTY` are removed
    before substitution, so the model never sees "Date:" with nothing after it.
    """
    out = template
    for k in OMIT_WHEN_EMPTY:
        if k in fields and not str(fields[k]).strip():
            out = re.sub(r"^[^\n{}]*\{" + k + r"\}[ \t]*(?:\n|$)", "", out, flags=re.M)
    for k, v in fields.items():
        out = out.replace("{" + k + "}", v)
    return out


def load_fewshot(path: Path, n: int) -> str:
    if n <= 0:
        return ""
    if not path.exists():
        raise FileNotFoundError(f"{path}: n_fewshot = {n} but the few-shot file does not exist")
    examples = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    if len(examples) < n:
        raise ValueError(f"{path}: {len(examples)} examples, configuration asks for {n}")
    if not any(ex["output"]["mentions"] for ex in examples[:n]):
        raise ValueError(f"{path}: the examples are not annotated yet (R3.4)")
    blocks = []
    for k, ex in enumerate(examples[:n], 1):
        if not ex.get("source_part") == "train":
            raise ValueError(f"{path}: example {k} is not from a train part ({ex.get('source_part')!r})")
        blocks.append(f"Example {k}\nText:\n{ex['text']}\nAnswer:\n"
                      f"{json.dumps(ex['output'], ensure_ascii=False)}")
    return "\nExamples\n" + "\n\n".join(blocks) + "\n"


class Extractor:
    def __init__(self, settings: Settings, client: Client):
        self.s = settings
        self.client = client
        self.system, self.user = load_prompt(settings.resource(settings["extractor"]["prompt"]))
        self.schema = json.loads(settings.resource(settings["extractor"]["schema"]).read_text())
        self.fewshot = load_fewshot(settings.resource(settings["extractor"]["fewshot"]),
                                    int(settings["extractor"]["n_fewshot"]))
        self.aggregate = settings["extractor"]["confidence_aggregate"]
        self.max_tokens = int(settings["llm"]["max_tokens_extract"])

    def prompt(self, article: dict[str, Any]) -> tuple[str, str]:
        return self.system, fill(self.user, fewshot=self.fewshot, title=article.get("title") or "",
                                 date=article.get("date") or "", text=article["text"])

    def run(self, articles: list[dict[str, Any]], progress=None, variant: str = "") -> list[dict[str, Any]]:
        jobs = [self.prompt(a) for a in articles]
        answers = self.client.complete_many(jobs, self.schema, self.max_tokens, progress, variant)
        return [self.parse(a, ans) for a, ans in zip(articles, answers)]

    def parse(self, article: dict[str, Any], ans: Answer) -> dict[str, Any]:
        rec: dict[str, Any] = {"doc_id": article["doc_id"], "model": self.client.model,
                               "status": "ok", "mentions": [], "usage": ans.usage}
        if ans.key:
            rec["cache_key"] = ans.key                 # the raw answer in cache_extract.jsonl
        if ans.text is None:
            rec["status"] = "failed"
            rec["error"] = ans.error
            return rec
        if ans.finish_reason == "length":
            rec["status"] = "truncated"
            return rec
        try:
            data = json.loads(ans.text)
            jsonschema.validate(data, self.schema)
        except (ValueError, jsonschema.ValidationError) as exc:
            rec["status"] = "invalid"
            rec["error"] = str(exc)[:300]
            return rec
        confs = confidences(ans, data["mentions"], self.aggregate)
        if confs is None:
            rec["confidence_status"] = "unavailable"
            confs = ([None] * len(data["mentions"]),
                     [[None] * len(m["nested"]) for m in data["mentions"]])
        rec["mentions"] = data["mentions"]
        rec["confidence"] = confs[0]
        rec["nested_confidence"] = confs[1]
        return rec


def confidences(ans: Answer, mentions: list[dict[str, Any]], aggregate: str
                ) -> tuple[list[float | None], list[list[float | None]]] | None:
    """Per-mention and per-nested confidences from the token log-probabilities.

    The ``"text": "..."`` values appear in the raw JSON in depth-first order
    (mention, its nested toponyms, next mention), which is the schema's key
    order. If the matches do not line up with the parsed values one to one, the
    confidences are reported as unavailable rather than guessed.
    """
    if not ans.tokens or ans.text is None:
        return None
    spans = [(m.start(1), m.end(1), json.loads('"' + m.group(1) + '"'))
             for m in _TEXT_VALUE.finditer(ans.text)]
    expected = []
    for m in mentions:
        expected.append(m["text"])
        expected.extend(n["text"] for n in m["nested"])
    if [s[2] for s in spans] != expected:
        return None
    it = iter(spans)

    def conf() -> float | None:
        a, b, _ = next(it)
        lps = ans.substring_logprobs(a, b) if b > a else []
        if not lps:
            return None
        agg = min(lps) if aggregate == "min" else sum(lps) / len(lps)
        return math.exp(agg)

    top, nested = [], []
    for m in mentions:
        top.append(conf())
        nested.append([conf() for _ in m["nested"]])
    return top, nested
