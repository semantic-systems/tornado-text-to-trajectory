"""Steps 4–5 — two-level voting and the agreement check (D6, D7).

**Toponyms.** A cluster's score is the sum of the weights of the members that
proposed a span in it; the LLM's weight is multiplied by its category weight,
which lets the LLM alone accept categories the NER members cannot detect
(house-number addresses, postal codes, highway exits). A cluster is accepted
when its score reaches ``k``.

**Descriptions.** An LLM description is accepted when one of its nested
toponyms is accepted, or when its calibrated confidence reaches ``τ``.

**Agreement check.** A decision is *disputed* — and goes to the adjudicator in
step 6 — when any enabled trigger fires:

* ``near_threshold``: a toponym score within ``dispute_margin`` of ``k``;
* ``boundary_conflict``: voters of a cluster at or near acceptance disagree on
  the span boundaries;
* ``llm_only_low_confidence``: only the LLM proposed the toponym and its
  calibrated confidence is below ``τ``;
* ``ner_only``: NER members proposed a toponym the LLM did not;
* for a description: a nested toponym is disputed, or its confidence lies in
  ``[τ − band, τ)`` with no nested toponym accepted.

Undisputed decisions stand. Disputed ones keep their rule decision as a
default, which is what the "without adjudicator" ablation reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import calibration
from .align import Candidate, Cluster, cluster, place_mentions, AlignStats

TOPONYM_TRIGGERS = ("near_threshold", "boundary_conflict", "llm_only_low_confidence", "ner_only")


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
    boundaries: list[tuple[int, int]] = field(default_factory=list)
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
    stack_p: float | None = None                          # stacker probability (vote.method = "stack")

    def as_dict(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        d["boundaries"] = [list(b) for b in self.boundaries]
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Decision":
        d = dict(d)
        d["boundaries"] = [tuple(b) for b in d.get("boundaries", [])]
        return cls(**d)


def _cfg(settings) -> dict[str, Any]:
    v = settings["vote"]
    members = v.get("members") or settings.member_names()
    return {
        "k": float(v["k"]), "tau": float(v["tau"]), "margin": float(v["dispute_margin"]),
        "band": float(v["desc_dispute_band"]), "weights": dict(v["weights"]),
        "cat_weights": dict(v.get("category_weights", {})), "members": list(members),
        "use_llm": bool(v.get("use_llm", True)),
        "stack_margin": float(v.get("stack_margin", 0.1)),
        "threshold": float(settings["align"]["cluster_overlap"]),
        "boundary_rule": settings["align"]["boundary_rule"],
        "triggers": set(settings["adjudicator"]["triggers"]) if settings["adjudicator"]["enabled"] else set(),
    }


def candidates_for(article: dict[str, Any], llm_rec: dict[str, Any] | None,
                   member_spans: dict[str, list[dict[str, Any]]],
                   stats: AlignStats | None = None) -> list[Candidate]:
    text = article["text"]
    cands: list[Candidate] = []
    if llm_rec and llm_rec.get("status") == "ok":
        cands = place_mentions(text, llm_rec["mentions"], llm_rec.get("confidence"),
                               llm_rec.get("nested_confidence"), stats)
    for member, spans in member_spans.items():
        for s in spans:
            if text[s["start"]:s["end"]] != s["text"]:
                continue                          # protocol guarantees this; be strict anyway
            c = Candidate(member, s["start"], s["end"], s["text"], label=s.get("label"))
            c.index = len(cands)
            cands.append(c)
    return cands


def decide(article: dict[str, Any], cands: list[Candidate], settings,
           cal_maps: dict[str, Any] | None = None, stacker=None) -> list[Decision]:
    """``stacker`` (stacking.load) replaces the toponym rule ``score ≥ k`` when given;
    its ``near_threshold`` trigger is then ``|p − threshold| < vote.stack_margin``."""
    c = _cfg(settings)
    text = article["text"]
    cal_maps = cal_maps or {}
    active = set(c["members"]) | ({"llm"} if c["use_llm"] else set())
    use = [x for x in cands if x.source in active]
    clusters = cluster(use, c["threshold"], c["boundary_rule"], text)

    decisions: list[Decision] = []
    cand_to_dec: dict[int, int] = {}
    for cl in clusters:
        decisions.append(_toponym(cl, c, cal_maps))
        if stacker is not None:
            d = decisions[-1]
            d.accepted, d.stack_p = stacker(d)
            d.triggers = [t for t in d.triggers if t != "near_threshold"]
            if ("near_threshold" in c["triggers"]
                    and abs(d.stack_p - stacker.threshold) < c["stack_margin"]):
                d.triggers.insert(0, "near_threshold")
            d.disputed = bool(d.triggers)
        for m in cl.members:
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
            boundaries=[(d.start, d.end)], confidence=d.confidence, calibrated=cal,
            usage=None, category=d.category, nested=nested_ids, candidates=[d.as_dict()]))
    for i, dec in enumerate(decisions):
        dec.id = f"{'t' if dec.kind == 'toponym' else 'd'}{i}"
    return decisions


def _toponym(cl: Cluster, c: dict[str, Any], cal_maps: dict[str, Any]) -> Decision:
    llm = cl.llm()
    first = llm[0] if llm else None
    voters: dict[str, float] = {}
    for src in sorted(cl.sources):
        w = float(c["weights"].get(src, 1.0))
        if src == "llm" and first is not None and first.category:
            w *= float(c["cat_weights"].get(first.category, 1.0))
        voters[src] = w
    score = sum(voters.values())
    accepted = score >= c["k"] - 1e-9
    conf = first.confidence if first else None
    cal = calibration.apply(cal_maps.get("toponym"), conf)
    trig = c["triggers"]
    fired = []
    if "near_threshold" in trig and abs(score - c["k"]) < c["margin"] - 1e-9:
        fired.append("near_threshold")
    if "boundary_conflict" in trig and len(cl.boundaries()) > 1 and score >= c["k"] - c["margin"]:
        fired.append("boundary_conflict")
    if "llm_only_low_confidence" in trig and cl.sources == {"llm"} and (cal is None or cal < c["tau"]):
        fired.append("llm_only_low_confidence")
    if "ner_only" in trig and "llm" not in cl.sources:
        fired.append("ner_only")
    if first is not None:
        usage, usage_source = first.usage, "llm"
    else:
        usage, usage_source = "literal", "default_literal"   # D1: ambiguous counts as literal
    return Decision(
        "toponym", cl.start, cl.end, cl.text, accepted, bool(fired), fired, score, voters,
        sorted(cl.boundaries()), conf, cal, usage, usage_source,
        first.category if first else None, bool(first.adjectival) if first else False,
        candidates=[m.as_dict() for m in cl.members])
