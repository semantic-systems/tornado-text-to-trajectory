"""Recognition, usage, calibration and role scores (guide §5, D10).

Matching is one-to-one. *Strict*: identical start and end. *Relaxed*: any
character overlap, pairs chosen greedily by overlap size so that one
prediction can never be credited for two gold spans (or the reverse).

All corpus-level scores are micro-averaged over mentions; their intervals come
from resampling articles (:mod:`.stats`). Every function takes per-article
span lists, so the same code scores members, the LLM alone, the ensemble, and
human annotators against each other (agreement, guide §4).
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any, Iterable, Sequence

from . import stats as st

Span = tuple[int, int]


def match(pred: Sequence[Span], gold: Sequence[Span], mode: str) -> list[tuple[int, int]]:
    """Pairs (pred index, gold index) under a one-to-one matching."""
    if mode == "strict":
        g_index: dict[Span, list[int]] = defaultdict(list)
        for j, g in enumerate(gold):
            g_index[tuple(g)].append(j)
        pairs = []
        for i, p in enumerate(pred):
            js = g_index.get(tuple(p))
            if js:
                pairs.append((i, js.pop(0)))
        return pairs
    cands = []
    for i, p in enumerate(pred):
        for j, g in enumerate(gold):
            ov = min(p[1], g[1]) - max(p[0], g[0])
            if ov > 0:
                cands.append((ov, -abs(p[0] - g[0]) - abs(p[1] - g[1]), i, j))
    cands.sort(reverse=True)
    used_p, used_g, pairs = set(), set(), []
    for _, _, i, j in cands:
        if i not in used_p and j not in used_g:
            used_p.add(i)
            used_g.add(j)
            pairs.append((i, j))
    return pairs


def counts(pred: Sequence[Span], gold: Sequence[Span], mode: str) -> st.Counts:
    m = len(match(pred, gold, mode))
    return m, len(pred) - m, len(gold) - m


# ── the published papers' own counting rules ───────────────────────────────
# Published scores are put beside ours only when ours are counted the same way.
# Each rule below re-implements the paper's code (or, for the survey, its stated
# rule) on our span lists; ``protocol_counts`` needs the article text because two
# of them compare strings.
PROTOCOLS = ("eupeg", "survey", "cafferata_exact", "cafferata_partial")


def _eupeg(text: str, pred: Sequence[Span], gold: Sequence[Span]) -> st.Counts:
    """EUPEG (Wang & Hu 2019, evaluation servlet): for each gold toponym in order, the
    first unused prediction whose string equals it case-insensitively and whose
    midpoint lies < 10 characters away is a hit; unused predictions are false positives.
    Text equality makes this near-strict: a prediction that only overlaps ("the
    Houston") is a miss and a false positive."""
    left = list(pred)
    tp = fn = 0
    for g in gold:
        gs, gm = text[g[0]:g[1]].lower(), (g[0] + g[1]) / 2
        hit = next((p for p in left if abs((p[0] + p[1]) / 2 - gm) < 10
                    and text[p[0]:p[1]].lower() == gs), None)
        if hit is None:
            fn += 1
        else:
            tp += 1
            left.remove(hit)
    return tp, len(left), fn


def _survey(pred: Sequence[Span], gold: Sequence[Span]) -> st.Counts:
    """Hu et al. (2023, §4.2, after Al-Olimat et al.): an exact span is a hit; an
    overlapping but different span costs ½ FP and ½ FN; a prediction overlapping no
    gold span is a FP, a gold span nothing overlaps a FN. One-to-one: exact pairs
    first, then overlap pairs by size (the survey's code is not public; this is its
    stated rule, as in GazPNE2's utility.interset_num)."""
    exact = match(pred, gold, "strict")
    pi = {i for i, _ in exact}
    gi = {j for _, j in exact}
    rp = [p for i, p in enumerate(pred) if i not in pi]
    rg = [g for j, g in enumerate(gold) if j not in gi]
    part = len(match(rp, rg, "relaxed"))
    tp = len(exact)
    fp = (len(rp) - part) + 0.5 * part
    fn = (len(rg) - part) + 0.5 * part
    return tp, fp, fn


_COERCE_GAP = re.compile(r"^\s*(, | and | in |\s|-)\s*$", re.I)


def _coerce(text: str, pred: Sequence[Span]) -> list[Span]:
    """Cafferata et al.'s coerce_tags: adjacent predictions, or ones separated only by
    ', ', ' and ', ' in ', one whitespace or '-', are merged into one tag."""
    out: list[Span] = []
    for p in sorted(pred):
        if out:
            gap = text[out[-1][1]:p[0]]
            if out[-1][1] == p[0] or (gap.strip() == "" and len(gap) <= 1) or _COERCE_GAP.match(gap):
                out[-1] = (out[-1][0], p[1])
                continue
        out.append(tuple(p))
    return out


def _cafferata(text: str, pred: Sequence[Span], gold: Sequence[Span], partial: bool) -> st.Counts:
    """Cafferata et al. (2026), Metrics.ipynb ``take_metrics``: after coercion, a
    prediction equal to a gold tag (or differing only by a leading "the ") is a true
    positive; one overlapping a gold tag is *incomplete* (once per gold tag; further
    overlaps of the same gold tag are ignored); others are false positives; a gold tag
    no prediction overlaps is a false negative. Exact: P = TP/(TP+inc+FP),
    R = TP/(TP+inc+FN). Partial: incomplete counts as a hit."""
    gset = {tuple(g) for g in gold}
    gsorted = sorted(gold)

    def overlap(t, spans):
        return next((s for s in spans if t[0] < s[1] and s[0] < t[1]), None)

    preds = _coerce(text, pred)
    fn = sum(1 for g in gold if overlap(g, preds) is None)
    tp = inc = fp = 0
    seen: set = set()
    for t in preds:
        if t in gset:
            tp += 1
            continue
        w = overlap(t, gsorted)
        tt, wt = text[t[0]:t[1]], (text[w[0]:w[1]] if w else "")
        if w and ("the " + wt == tt or wt == "the " + tt):
            tp += 1
        elif w and w not in seen:
            seen.add(w)
            inc += 1
        elif w:
            continue
        else:
            fp += 1
    if partial:
        return tp + inc, fp, fn
    return tp, inc + fp, inc + fn


def protocol_counts(text: str, pred: Sequence[Span], gold: Sequence[Span], mode: str) -> st.Counts:
    if mode in ("strict", "relaxed"):
        return counts(pred, gold, mode)
    if mode == "eupeg":
        return _eupeg(text, pred, gold)
    if mode == "survey":
        return _survey(pred, gold)
    if mode in ("cafferata_exact", "cafferata_partial"):
        return _cafferata(text, pred, gold, mode == "cafferata_partial")
    raise ValueError(f"unknown matching rule {mode!r}")


def score(per_doc: Sequence[tuple[Sequence[Span], Sequence[Span]]], mode: str,
          n_boot: int, seed: int, partial_gold: bool = False, beta: float = 1.0) -> dict[str, Any]:
    c = [protocol_counts(d[2], d[0], d[1], mode) if len(d) > 2 else counts(d[0], d[1], mode)
         for d in per_doc]
    tp = sum(x[0] for x in c)
    fp = sum(x[1] for x in c)
    fn = sum(x[2] for x in c)
    p, r, f = st.prf(tp, fp, fn)
    out = {"mode": mode, "articles": len(c), "gold": tp + fn, "pred": tp + fp, "tp": tp,
           "fp": fp, "fn": fn, "recall": r,
           "recall_ci": st.bootstrap(c, n_boot, seed, "recall")}
    if partial_gold:
        # One annotated span per article (GANDR): the share of annotated descriptions
        # recognised, reported as accuracy (guide §4, as Wang & Hu 2019 for partly
        # annotated data). Precision is undefined: unannotated references exist.
        out.update(accuracy=r, accuracy_ci=out["recall_ci"])
    else:
        out.update(precision=p, f1=f,
                   precision_ci=st.bootstrap(c, n_boot, seed, "precision"),
                   f1_ci=st.bootstrap(c, n_boot, seed, "f1"))
        if beta != 1.0:
            out[f"f{beta:g}"] = st.fbeta(tp, fp, fn, beta)
    out["_counts"] = c
    return out


def recall_by(per_doc: Sequence[tuple[Sequence[Span], Sequence[Span], Sequence[str]]],
              mode: str) -> dict[str, dict[str, float]]:
    """Recall per gold category (precision needs predicted categories; see precision_by)."""
    hit: Counter = Counter()
    tot: Counter = Counter()
    for pred, gold, cats in per_doc:
        matched = {j for _, j in match(pred, gold, mode)}
        for j, cat in enumerate(cats):
            tot[cat] += 1
            hit[cat] += j in matched
    return {k: {"gold": tot[k], "recall": hit[k] / tot[k]} for k in sorted(tot)}


def precision_by(per_doc: Sequence[tuple[Sequence[Span], Sequence[Span], Sequence[str]]],
                 mode: str) -> dict[str, dict[str, float]]:
    hit: Counter = Counter()
    tot: Counter = Counter()
    for pred, gold, cats in per_doc:
        matched = {i for i, _ in match(pred, gold, mode)}
        for i, cat in enumerate(cats):
            tot[cat] += 1
            hit[cat] += i in matched
    return {k: {"pred": tot[k], "precision": hit[k] / tot[k]} for k in sorted(tot)}


def usage(per_doc: Iterable[tuple[Sequence[Span], Sequence[str | None], Sequence[Span],
                                  Sequence[str | None]]]) -> dict[str, Any]:
    """Usage accuracy and macro-F1 on strictly matched toponyms with a gold usage label."""
    g_all, p_all = [], []
    for pred, p_usage, gold, g_usage in per_doc:
        for i, j in match(pred, gold, "strict"):
            if g_usage[j] in ("literal", "associative") and p_usage[i] in ("literal", "associative"):
                g_all.append(g_usage[j])
                p_all.append(p_usage[i])
    n = len(g_all)
    return {"matched": n,
            "accuracy": sum(a == b for a, b in zip(g_all, p_all)) / n if n else float("nan"),
            "macro_f1": st.macro_f1(g_all, p_all, ["literal", "associative"]),
            "kappa": st.cohen_kappa(g_all, p_all),
            "gold_distribution": dict(Counter(g_all))}


def decisions(pred: Sequence[Span], gold: Sequence[Span], units: Sequence[Span],
              mode: str = "strict") -> list[bool]:
    """Per-unit correctness for McNemar: a gold unit is correct if predicted, a
    non-gold unit is correct if not predicted (units = gold ∪ every system's predictions)."""
    g = set(map(tuple, gold))
    if mode == "strict":
        p = set(map(tuple, pred))
        return [(u in p) == (u in g) for u in map(tuple, units)]
    matched_gold = {tuple(gold[j]) for _, j in match(pred, gold, mode)}
    out = []
    for u in map(tuple, units):
        if u in g:
            out.append(u in matched_gold)
        else:
            out.append(not any(min(u[1], s[1]) > max(u[0], s[0]) for s in pred))
    return out


# ── step 7 ─────────────────────────────────────────────────────────────────
def roles_vs_gandr(pred: dict[str, Any] | None, gold: dict[str, Any]) -> dict[str, Any]:
    """Compare a step-7 record with GANDR's generation parameters (exact by construction).

    GANDR gives: relation (a compass word, "near" or "between"), the landmark(s)
    and, for offsets, the expression's stated distance ("1.0 km"). The expected
    class is OFFSET_HEADING for compass relations, NEAR and BETWEEN otherwise.
    GANDR states no extent in its reports' annotation, so extent is not scored here.
    """
    from .roles import WORDS, bearing
    rel = gold["relation"]
    exp_class = "BETWEEN" if rel == "between" else "NEAR" if rel == "near" else "OFFSET_HEADING"
    exp_dir = None if rel in ("between", "near") else WORDS.get(rel)
    exp_lms = [x for x in (gold["landmark"], gold.get("landmark_2")) if x]
    exp_dist = None
    if exp_class == "OFFSET_HEADING":
        num, unit = gold["expression"].split(" ")[:2]
        exp_dist = (float(num), unit)
    out = {"class_expected": exp_class, "parsed": pred is not None and pred.get("status") == "ok"}
    if not out["parsed"]:
        return {**out, "class_ok": False, "direction_ok": None if exp_dir is None else False,
                "distance_ok": None if exp_dist is None else False, "landmarks_ok": False,
                "second_landmark_ok": None if len(exp_lms) < 2 else False}
    rels = pred.get("relations", [])
    els = {e["id"]: e for e in pred.get("elements", [])}
    classes = [r["class"] for r in rels]
    out["class_ok"] = exp_class in classes
    r = next((r for r in rels if r["class"] == exp_class), rels[0] if rels else None)
    lm_texts = [els[l]["text"] for l in (r or {}).get("landmarks", []) if l in els]
    out["landmarks_ok"] = all(any(t == x or x in t for t in lm_texts) for x in exp_lms)
    out["second_landmark_ok"] = (None if len(exp_lms) < 2 else
                                 len(lm_texts) >= 2 and any(exp_lms[1] in t for t in lm_texts))
    if exp_dir:
        d = els.get((r or {}).get("direction") or "")
        out["direction_ok"] = bool(d) and bearing(d.get("value", ""))[0] == bearing(exp_dir)[0]
    else:
        out["direction_ok"] = None
    if exp_dist:
        d = els.get((r or {}).get("distance") or "")
        out["distance_ok"] = bool(d) and d.get("value") is not None and math.isclose(
            float(d["value"]), exp_dist[0]) and (d.get("unit") or "").lower() == exp_dist[1].lower()
    else:
        out["distance_ok"] = None
    return out


def roles_vs_gold(pred: dict[str, Any] | None, gold: dict[str, Any]) -> dict[str, Any]:
    """Element, relation and attribute scores against a hand-annotated role record.

    Both records follow the step-7 output format. Elements match on type and
    span (strict or relaxed); a relation counts when its indicator, landmarks
    and class match (and, in the second variant, its trajector too).
    """
    out: dict[str, Any] = {"elements": {}, "relations": {}, "attributes": {}}
    p_els = (pred or {}).get("elements", []) or []
    g_els = gold.get("elements", []) or []
    for mode in ("strict", "relaxed"):
        per_type: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        for t in sorted({e["type"] for e in p_els + g_els}):
            ps = [tuple(e["span"]) for e in p_els if e["type"] == t and e.get("span")]
            gs = [tuple(e["span"]) for e in g_els if e["type"] == t and e.get("span")]
            tp, fp, fn = counts(ps, gs, mode)
            per_type[t] = [tp, fp, fn]
        out["elements"][mode] = dict(per_type)
    # Element alignment (strict) used for relations and attributes.
    emap: dict[str, str] = {}
    for t in {e["type"] for e in g_els}:
        ps = [e for e in p_els if e["type"] == t and e.get("span")]
        gs = [e for e in g_els if e["type"] == t and e.get("span")]
        for i, j in match([tuple(e["span"]) for e in ps], [tuple(e["span"]) for e in gs], "strict"):
            emap[ps[i]["id"]] = gs[j]["id"]

    def key(r: dict[str, Any], with_traj: bool, mapped: bool) -> tuple:
        f = (lambda x: emap.get(x, f"?{x}")) if mapped else (lambda x: x)
        k = (r["class"], f(r.get("indicator")), tuple(sorted(f(l) for l in r.get("landmarks", []))))
        return k + ((f(r.get("trajector")),) if with_traj else ())

    for with_traj in (False, True):
        pk = Counter(key(r, with_traj, True) for r in (pred or {}).get("relations", []) or [])
        gk = Counter(key(r, with_traj, False) for r in gold.get("relations", []) or [])
        tp = sum((pk & gk).values())
        out["relations"]["with_trajector" if with_traj else "without_trajector"] = [
            tp, sum(pk.values()) - tp, sum(gk.values()) - tp]
    g_by = {e["id"]: e for e in g_els}
    for pe in p_els:
        ge = g_by.get(emap.get(pe["id"], ""))
        if not ge:
            continue
        for attr in ("value", "unit", "degrees", "frame", "geospatial", "kind", "part", "mode"):
            if attr in ge:
                out["attributes"].setdefault(attr, []).append((ge.get(attr), pe.get(attr)))
    return out
