"""Step 3 — map LLM strings to offsets, drop absent strings, cluster overlapping spans (D5).

**Mapping.** The extractor lists mentions in order of appearance, one entry per
occurrence. Each string is placed at its first exact occurrence at or after the
end of the previous placement (a monotone alignment), falling back to the first
exact occurrence anywhere that is not already taken by an identical string.
Nested toponyms are placed inside their description's span in the same way.
Only exact matches count: a string that is not in the text verbatim is dropped
and counted (``absent``), never fuzzily placed — a hallucinated or corrected
string must not become a span.

**Clustering.** Toponym candidates from the LLM (top-level and nested) and from
every NER member are grouped by single linkage on character IoU ≥ the
configured threshold. Descriptions are not clustered with NER spans, because
no NER member proposes descriptions; they are voted on through their nested
toponyms (step 4).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Candidate:
    source: str                        # "llm" or a member name
    start: int
    end: int
    text: str
    level: str = "toponym"             # "toponym" or "description"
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


def iou(a: tuple[int, int], b: tuple[int, int]) -> float:
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    if inter == 0:
        return 0.0
    return inter / (max(a[1], b[1]) - min(a[0], b[0]))


@dataclass
class Cluster:
    members: list[Candidate]
    start: int = 0
    end: int = 0
    text: str = ""

    @property
    def sources(self) -> set[str]:
        return {c.source for c in self.members}

    def llm(self) -> list[Candidate]:
        return [c for c in self.members if c.source == "llm"]

    def boundaries(self) -> set[tuple[int, int]]:
        return {(c.start, c.end) for c in self.members}


def cluster(candidates: list[Candidate], threshold: float, boundary_rule: str,
            text: str) -> list[Cluster]:
    """Single-linkage clusters of toponym candidates on character IoU ≥ threshold."""
    tops = [c for c in candidates if c.level == "toponym"]
    tops.sort(key=lambda c: (c.start, c.end, c.source))
    parent = list(range(len(tops)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # Sweep: only spans that overlap can reach the threshold.
    for i in range(len(tops)):
        for j in range(i + 1, len(tops)):
            if tops[j].start >= tops[i].end:
                break
            if iou((tops[i].start, tops[i].end), (tops[j].start, tops[j].end)) >= threshold:
                parent[find(i)] = find(j)
    groups: dict[int, list[Candidate]] = {}
    for i, c in enumerate(tops):
        groups.setdefault(find(i), []).append(c)
    out = []
    for members in groups.values():
        cl = Cluster(members)
        cl.start, cl.end = _boundary(members, boundary_rule)
        cl.text = text[cl.start:cl.end]
        out.append(cl)
    out.sort(key=lambda c: (c.start, c.end))
    return out


def _boundary(members: list[Candidate], rule: str) -> tuple[int, int]:
    llm = [c for c in members if c.source == "llm"]
    if rule == "llm" and llm:
        return llm[0].start, llm[0].end
    if rule == "longest":
        c = max(members, key=lambda c: (c.end - c.start, -c.start))
        return c.start, c.end
    counts = Counter((c.start, c.end) for c in members)
    best = max(counts.items(), key=lambda kv: (kv[1], kv[0][1] - kv[0][0], -kv[0][0]))
    return best[0]
