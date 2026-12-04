"""Steps 4–5 — two-level voting and the agreement check (D6, D7).

**Toponyms.** The voters vote on exact spans. Every NER member has one vote, the LLM
``vote.weights.llm`` votes, and a span is accepted with ``k`` votes. Two accepted names never overlap: the guidelines mark a place's full
name once, so the one with more votes stays, then the longer one (``pipeline.references``).

**Descriptions.** An LLM description is accepted when one of its nested
toponyms is accepted, or when its calibrated confidence reaches ``τ``.

**Agreement check.** A decision is *disputed* — and goes to the adjudicator in
step 6 — when any enabled trigger fires:

* ``ner_only``: NER members found a place where the LLM marked nothing;
* ``llm_only_low_confidence``: only the LLM proposed the toponym and its
  calibrated confidence is below ``τ``;
* for a description: a nested toponym is disputed, or its confidence lies in
  ``[τ − band, τ)`` with no nested toponym accepted.

Undisputed decisions stand. Disputed ones keep their rule decision as a
default, which is what the "without adjudicator" ablation reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import calibration
from .align import AlignStats, Candidate, add_repeats, mark_organisation, place_mentions, trim_name


@dataclass
class Decision:
    kind: str                       # "toponym" or "description"
    start: int
    end: int
    text: str
    accepted: bool
    disputed: bool = False
    triggers: list[str] = field(default_factory=list)
    score: float = 0.0
    voters: dict[str, float] = field(default_factory=dict)
    confidence: float | None = None
    calibrated: float | None = None
    usage: str | None = None
    usage_source: str | None = None
    category: str | None = None
    adjectival: bool = False
    nested: list[int] = field(default_factory=list)      # toponym decision indices (descriptions)
    candidates: list[dict[str, Any]] = field(default_factory=list)
    decided_by: str = "vote"
    reason: str | None = None
    id: str = ""
    parent: str | None = None                             # accepted description holding this toponym
    children: list[str] = field(default_factory=list)     # accepted toponyms inside this description

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Decision":
        return cls(**d)


def _cfg(settings) -> dict[str, Any]:
    v = settings["vote"]
    members = v.get("members") or settings.member_names()
    return {
        "k": float(v["k"]), "tau": float(v["tau"]),
        "band": float(v["desc_dispute_band"]), "weights": dict(v["weights"]),
        "members": list(members), "use_llm": bool(v.get("use_llm", True)),
        "triggers": set(settings["adjudicator"]["triggers"]) if settings["adjudicator"]["enabled"] else set(),
    }


def llm_candidates(text: str, llm_rec: dict[str, Any] | None, settings,
                   stats: AlignStats | None = None) -> list[Candidate]:
    """The LLM's mentions, placed in the text and cleaned up."""
    if not llm_rec or llm_rec.get("status") != "ok":
        return []
    cands = place_mentions(text, llm_rec["mentions"], llm_rec.get("confidence"),
                           llm_rec.get("nested_confidence"), stats)
    if settings["align"]["trim_names"]:
        cands = [trim_name(c) for c in cands]
    if settings["align"]["drop_organisations"]:
        cands = [mark_organisation(c) for c in cands]
    return add_repeats(text, cands) if settings["align"]["repeat_names"] else cands


def candidates_for(article: dict[str, Any], llm_rec: dict[str, Any] | None,
                   member_spans: dict[str, list[dict[str, Any]]], settings,
                   stats: AlignStats | None = None) -> list[Candidate]:
    text = article["text"]
    cands = llm_candidates(text, llm_rec, settings, stats)
    for member, spans in member_spans.items():
        for s in spans:
            if text[s["start"]:s["end"]] != s["text"]:
                continue                          # protocol guarantees this; be strict anyway
            c = Candidate(member, s["start"], s["end"], s["text"], label=s.get("label"))
            if settings["align"]["trim_names"]:
                c = trim_name(c)
            c.index = len(cands)
            cands.append(c)
    return cands


def decide(article: dict[str, Any], cands: list[Candidate], settings,
           cal_maps: dict[str, Any] | None = None) -> list[Decision]:
    c = _cfg(settings)
    cal_maps = cal_maps or {}
    active = set(c["members"]) | ({"llm"} if c["use_llm"] else set())
    use = [x for x in cands if x.source in active]
    spans: dict[tuple[int, int], list[Candidate]] = {}
    for x in use:
        if x.level == "toponym":
            spans.setdefault((x.start, x.end), []).append(x)
    by_llm = [(x.start, x.end) for x in use if x.source == "llm" and x.level == "toponym"]

    decisions: list[Decision] = []
    cand_to_dec: dict[int, int] = {}
    for (a, b), members in sorted(spans.items()):
        new = not any(a < y and x < b for x, y in by_llm)
        decisions.append(_toponym(members, new, c, cal_maps))
        for m in members:
            cand_to_dec[m.index] = len(decisions) - 1

    for d in [x for x in use if x.source == "llm" and x.level == "description"]:
        nested_ids = sorted({cand_to_dec[n.index] for n in use
                             if n.parent == d.index and n.index in cand_to_dec})
        cal = calibration.apply(cal_maps.get("description"), d.confidence)
        nested_ok = any(decisions[i].accepted for i in nested_ids)
        accepted = nested_ok or (cal is not None and cal >= c["tau"])
        triggers = []
        if not accepted and c["triggers"]:
            if any(decisions[i].disputed for i in nested_ids):
                triggers.append("nested_disputed")
            if cal is not None and c["tau"] - c["band"] <= cal < c["tau"]:
                triggers.append("description_near_tau")
        decisions.append(Decision(
            "description", d.start, d.end, d.text, accepted, bool(triggers), triggers,
            score=float(nested_ok), voters={"llm": c["weights"].get("llm", 1.0)},
            confidence=d.confidence, calibrated=cal,
            usage=None, category=d.category, nested=nested_ids, candidates=[d.as_dict()]))
    for i, dec in enumerate(decisions):
        dec.id = f"{'t' if dec.kind == 'toponym' else 'd'}{i}"
    return decisions


def _toponym(members: list[Candidate], new: bool, c: dict[str, Any], cal_maps: dict[str, Any]) -> Decision:
    """The vote on one exact span; ``new``: the LLM marked nothing here."""
    sources = {m.source for m in members}
    first = next((m for m in members if m.source == "llm"), None)
    voters = {src: float(c["weights"].get(src, 1.0)) for src in sorted(sources)}
    score = sum(voters.values())
    accepted = score >= c["k"] - 1e-9
    conf = first.confidence if first else None
    cal = calibration.apply(cal_maps.get("toponym"), conf)
    trig = c["triggers"]
    fired = []
    if "llm_only_low_confidence" in trig and sources == {"llm"} and (cal is None or cal < c["tau"]):
        fired.append("llm_only_low_confidence")
    if "ner_only" in trig and new:
        fired.append("ner_only")
    if first is not None:
        usage, usage_source = first.usage, "llm"
    else:
        usage, usage_source = "literal", "default_literal"   # D1: ambiguous counts as literal
    return Decision(
        "toponym", members[0].start, members[0].end, members[0].text, accepted, bool(fired), fired,
        score, voters, conf, cal, usage, usage_source,
        first.category if first else None, bool(first.adjectival) if first else False,
        candidates=[m.as_dict() for m in members])
