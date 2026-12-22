"""Steps 3–8 for one article, and the output records (D9).

The model-running steps (2a, 2b, 6, 7) write their raw outputs to files; this
module combines them. Keeping combination separate from inference is what
lets the voting and adjudication grids (D5–D7) run over stored outputs
without re-running any model (guide §7).
"""

from __future__ import annotations

import re
from typing import Any

from .align import AlignStats
from .text import normalise
from .vote import Decision, candidates_for, decide


def combine(article: dict[str, Any], llm_rec: dict[str, Any] | None,
            member_spans: dict[str, list[dict[str, Any]]], settings,
            cal_maps: dict[str, Any] | None = None,
            stats: AlignStats | None = None) -> list[Decision]:
    cands = candidates_for(article, llm_rec, member_spans, settings, stats)
    return decide(article, cands, settings, cal_maps)


def adjudicate(decisions: dict[str, list[Decision]], articles: dict[str, dict[str, Any]],
               adjudicator, settings) -> dict[str, Any]:
    """Step 6 in two rounds: disputed toponyms first, then descriptions re-checked against
    the adjudicated toponyms (step 4's rule), then the descriptions still disputed."""
    tau = float(settings["vote"]["tau"])
    band = float(settings["vote"]["desc_dispute_band"])
    tops = [(articles[k], d) for k, v in decisions.items() for d in v
            if d.kind == "toponym" and d.disputed]
    others = {id(d): overlapping(v, d) for v in decisions.values() for d in v if d.kind == "toponym" and d.disputed}
    st1 = adjudicator.run(tops, others=others) if tops else {}
    for v in decisions.values():
        for d in v:
            if d.kind != "description" or d.decided_by != "vote":
                continue
            nested_ok = any(v[i].accepted for i in d.nested)
            d.accepted = nested_ok or (d.calibrated is not None and d.calibrated >= tau)
            d.score = float(nested_ok)
            d.triggers = [t for t in d.triggers if t != "nested_disputed"]
            d.disputed = (not d.accepted and d.calibrated is not None
                          and tau - band <= d.calibrated < tau and bool(d.triggers))
    descs = [(articles[k], d) for k, v in decisions.items() for d in v
             if d.kind == "description" and d.disputed]
    st2 = adjudicator.run(descs) if descs else {}
    return {"toponyms": st1, "descriptions": st2}


def overlapping(decisions: list[Decision], d: Decision) -> list[Decision]:
    """The names that only NER members proposed and that overlap ``d``, accepted or not."""
    return [e for e in decisions if e is not d and e.kind == "toponym" and "llm" not in e.voters
            and e.start < d.end and d.start < e.end]


def references(decisions: list[Decision]) -> list[Decision]:
    """Accepted decisions, with toponyms nested in the accepted descriptions that contain them.
    Of toponyms that overlap, the one with more votes stays, then the longer one."""
    acc = [d for d in decisions if d.accepted and d.kind == "description"]
    tops: list[Decision] = []
    for t in sorted((d for d in decisions if d.accepted and d.kind == "toponym"),
                    key=lambda d: (-d.score, d.start - d.end, d.start)):
        if not any(t.start < x.end and x.start < t.end for x in tops):
            tops.append(t)
    acc += tops
    descs = [d for d in acc if d.kind == "description"]
    for d in acc:
        d.parent, d.children = None, []
    for t in acc:
        if t.kind != "toponym":
            continue
        holders = [d for d in descs if d.start <= t.start and t.end <= d.end and d is not t]
        if holders:
            p = min(holders, key=lambda d: d.end - d.start)
            t.parent = p.id
            p.children.append(t.id)
    return sorted(acc, key=lambda d: (d.start, -(d.end - d.start)))


def _kept_whole(d: Decision, by_id: dict[str, Decision], whole, whole_if_single, outside) -> bool:
    """Under view "units": does description ``d`` match the dataset's unit as one span?"""
    if d.category in whole:
        return True
    kids = [by_id[c] for c in d.children if c in by_id]
    if d.category not in whole_if_single or len(kids) != 1:
        return False
    k = kids[0]
    rest = (d.text[:k.start - d.start] + " " + d.text[k.end - d.start:]).lower().split()
    return not set(rest) & set(outside)


def view(refs: list[Decision], mode: str, usage: str = "all", adjectival: bool = True,
         whole: tuple[str, ...] = (), whole_if_single: tuple[str, ...] = (),
         outside: tuple[str, ...] = ()) -> list[tuple[int, int]]:
    """The spans a dataset's gold is compared with (datasets.Scoring)."""
    keep = []
    by_id = {d.id: d for d in refs}
    split = {d.id for d in refs if d.kind == "description"
             and any(c in by_id for c in d.children)
             and not _kept_whole(d, by_id, whole, whole_if_single, outside)}
    for d in refs:
        if d.kind == "toponym":
            if usage == "literal" and d.usage == "associative":
                continue
            if not adjectival and d.adjectival:
                continue
        if mode == "toponyms" and d.kind == "toponym":
            keep.append((d.start, d.end))
        elif mode == "descriptions" and d.kind == "description":
            keep.append((d.start, d.end))
        elif mode == "outermost" and (d.kind == "description" or d.parent is None):
            keep.append((d.start, d.end))
        elif mode == "units":
            if d.kind == "description" and d.id not in split:
                keep.append((d.start, d.end))
            elif d.kind == "toponym" and (d.parent is None or d.parent in split):
                keep.append((d.start, d.end))
    return sorted(set(keep))


# An address starts with a house number; its city, state and postal code may follow.
_HOUSE = re.compile(r"\d+\s+(?!block\b)\S*[a-z]", re.I)
_GAP = re.compile(r"[\s,.]{1,3}|,?\s+in\s+")
_POSTAL = re.compile(r"[\s,]+\d{5}\b")


def scored_spans(refs: list[Decision], sc, text: str) -> list[tuple[int, int]]:
    """The spans of one article as dataset mapping ``sc`` (datasets.Scoring) counts them."""
    refs = [d for d in refs if d.category not in sc.drop_categories]
    spans = view(refs, sc.view, sc.usage, sc.adjectival, sc.whole_categories, sc.whole_if_single,
                 sc.outside_words)
    if sc.whole_addresses:
        out: list[tuple[int, int]] = []
        for a, b in spans:
            if out and b <= out[-1][1]:
                continue                                 # the postal code the address already has
            if out and _HOUSE.match(text, out[-1][0]) and _GAP.fullmatch(text, out[-1][1], a):
                a = out.pop()[0]
            m = _POSTAL.match(text, b) if _HOUSE.match(text, a) else None
            out.append((a, m.end() if m else b))
        spans = out
    return sorted({sc.trim(text, x) for x in spans})


def records(article: dict[str, Any], refs: list[Decision], roles: dict[str, dict[str, Any]],
            settings) -> list[dict[str, Any]]:
    omap = None
    if "text_original" in article:
        _, omap = normalise(article["text_original"])
    out = []
    for d in refs:
        rid = f"{article['doc_id']}#{d.id}"
        role = roles.get(d.id)            # descriptions, and toponyms outside them (decision 42)
        out.append({
            "id": rid, "doc_id": article["doc_id"], "level": d.kind, "span": [d.start, d.end],
            "span_original": list(omap.to_orig(d.start, d.end)) if omap else None,
            "text": d.text, "usage": d.usage if d.kind == "toponym" else None,
            "usage_source": d.usage_source if d.kind == "toponym" else None,
            "category": d.category, "adjectival": bool(d.adjectival),
            "parent_description": f"{article['doc_id']}#{d.parent}" if d.parent else None,
            "nested_toponyms": [f"{article['doc_id']}#{c}" for c in d.children],
            "voters": d.voters, "score": d.score, "confidence": d.confidence,
            "confidence_calibrated": d.calibrated,
            "provenance": {"decided_by": d.decided_by, "adjudication_reason": d.reason,
                           "triggers": d.triggers},
            "roles": ({k: role[k] for k in ("combine", "relations", "path_trigger", "path_trigger_span",
                                             "path_role", "violations", "status")
                       if k in role} if role else None),
            "document": {"id": article["doc_id"], "date": article.get("date") or "",
                         "source": article.get("source") or ""},
            "pipeline_version": settings.version,
        })
    return out
