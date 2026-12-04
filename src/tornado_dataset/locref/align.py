"""Step 3 — map LLM strings to offsets, drop absent strings, clean up (D5).

**Mapping.** The extractor lists mentions in order of appearance, one entry per
occurrence. Each string is placed at its first exact occurrence at or after the
end of the previous placement (a monotone alignment), falling back to the first
exact occurrence anywhere that is not already taken by an identical string.
Nested toponyms are placed inside their description's span in the same way.
Only exact matches count: a string that is not in the text verbatim is dropped
and counted (``absent``), never fuzzily placed — a hallucinated or corrected
string must not become a span.

**Clean-up** (decisions 29 and 30), three rules with a switch each in ``[align]``. They enforce the
guidelines: words that are not part of a name are cut off ("Florida's", "Texas-based"), the name of an
organisation is not a place, and a name the LLM marked once counts wherever the article uses it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any


@dataclass
class Candidate:
    source: str                        # "llm" or a member name
    start: int
    end: int
    text: str
    level: str = "toponym"             # "toponym", "description" or "organisation" (does not count)
    usage: str | None = None
    category: str | None = None
    adjectival: bool = False
    confidence: float | None = None    # LLM: exp(aggregate log-probability) of the span's tokens
    parent: int | None = None          # index of the description a nested toponym belongs to
    label: str | None = None           # NER label
    index: int = -1

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items()}


@dataclass
class AlignStats:
    mentions: int = 0
    placed: int = 0
    absent: int = 0
    nested: int = 0
    nested_placed: int = 0
    nested_absent: int = 0
    out_of_order: int = 0
    absent_examples: list[str] = field(default_factory=list)


def _word_edge(text: str, i: int) -> bool:
    """May a mention start or end at offset ``i``? Not inside a word or a number; the parts of a
    joined hashtag or road name count as words ("Houston" in "HoustonFlood", "I10" in "I10E")."""
    if i <= 0 or i >= len(text):
        return True
    a, b = text[i - 1], text[i]
    return not (a.isalnum() and b.isalnum()) or a.isdigit() != b.isdigit() or (a.islower() and b.isupper())


def _find(text: str, s: str, lo: int, hi: int, taken: set[tuple[int, int]]) -> int:
    """The first free occurrence of ``s`` as whole words ("Africa" is not found in "African")."""
    pos = text.find(s, lo, hi)
    while pos >= 0 and ((pos, pos + len(s)) in taken
                        or not (_word_edge(text, pos) and _word_edge(text, pos + len(s)))):
        pos = text.find(s, pos + 1, hi)
    return pos


def place_mentions(text: str, mentions: list[dict[str, Any]],
                   confidences: list[float | None] | None = None,
                   nested_conf: list[list[float | None]] | None = None,
                   stats: AlignStats | None = None) -> list[Candidate]:
    stats = stats or AlignStats()
    out: list[Candidate] = []
    taken: set[tuple[int, int]] = set()
    cursor = 0
    for i, m in enumerate(mentions):
        stats.mentions += 1
        s = m["text"]
        if not s:
            stats.absent += 1
            continue
        pos = _find(text, s, cursor, len(text), taken)
        if pos < 0:
            pos = _find(text, s, 0, len(text), taken)
            if pos >= 0:
                stats.out_of_order += 1
        if pos < 0:
            stats.absent += 1
            if len(stats.absent_examples) < 50:
                stats.absent_examples.append(s)
            continue
        stats.placed += 1
        taken.add((pos, pos + len(s)))
        cursor = pos + len(s)
        is_desc = m["level"] == "description"
        cand = Candidate("llm", pos, pos + len(s), s, level=m["level"],
                         usage=None if is_desc else m["usage"], category=m["category"],
                         adjectival=bool(m.get("adjectival")) and not is_desc,
                         confidence=confidences[i] if confidences else None)
        cand.index = len(out)
        out.append(cand)
        if is_desc:
            parent = cand.index
            inner_cursor = pos
            inner_taken: set[tuple[int, int]] = set()
            for j, n in enumerate(m.get("nested", [])):
                stats.nested += 1
                t = n["text"]
                p = _find(text, t, inner_cursor, pos + len(s), inner_taken) if t else -1
                if p < 0 and t:
                    p = _find(text, t, pos, pos + len(s), inner_taken)
                if p < 0:
                    stats.nested_absent += 1
                    continue
                stats.nested_placed += 1
                inner_taken.add((p, p + len(t)))
                inner_cursor = p + len(t)
                c = Candidate("llm", p, p + len(t), t, level="toponym", usage=n["usage"],
                              category=n["category"], adjectival=bool(n.get("adjectival")),
                              confidence=(nested_conf[i][j] if nested_conf else None),
                              parent=parent)
                c.index = len(out)
                out.append(c)
    return out


_BEFORE = re.compile(r"the\s+|(?:anti|pro|non|ex|pan)-(?=[A-Z])")
_AFTER = re.compile(r"(?<=\w)['’]s$|(?<=s)['’]$|(?<=\w)-(?:[a-z]*ed|born|bound|wide)$")


def trim_name(c: Candidate) -> Candidate:
    """"the Valley" → "Valley", "Florida's" → "Florida", "Texas-based" → "Texas", "anti-Russian" →
    "Russian"; "St. John's" stays, the 's belongs to the name."""
    if c.level != "toponym":
        return c
    m, n = _BEFORE.match(c.text), _AFTER.search(c.text)
    if n and re.match(r"(St\.?|Saint)\s", c.text):
        n = None
    a, b = m.end() if m else 0, n.start() if n else len(c.text)
    return replace(c, start=c.start + a, end=c.start + b, text=c.text[a:b]) if a < b else c


def mark_organisation(c: Candidate) -> Candidate:
    """The LLM says itself that this is no region, road or natural feature and that it does not stand
    for a site: the name of an organisation ("New York Times"), not a toponym."""
    org = (c.level == "toponym" and c.usage == "associative" and c.category in ("poi", "other")
           and not c.adjectival)
    return replace(c, level="organisation") if org else c


def add_repeats(text: str, cands: list[Candidate]) -> list[Candidate]:
    """The candidates and every other occurrence, as whole words, of the capitalised names among
    them, longest names first; an occurrence that overlaps a marked toponym is left alone."""
    out = list(cands)
    taken = [(c.start, c.end) for c in cands if c.level == "toponym"]
    first: dict[str, Candidate] = {}
    for c in cands:
        if c.level == "toponym" and len(c.text) > 1 and c.text[0].isupper():
            first.setdefault(c.text, c)
    for name, c in sorted(first.items(), key=lambda x: -len(x[0])):
        for m in re.finditer(re.escape(name), text):
            a, b = m.span()
            if (_word_edge(text, a) and _word_edge(text, b)
                    and not any(a < y and x < b for x, y in taken)):
                taken.append((a, b))
                out.append(replace(c, start=a, end=b, parent=None, index=len(out)))
    return out
