#!/usr/bin/env python
"""Why do the NER members (not) help the LLM, and what does the adjudicator change?

Reads stored answers on the development parts only; calls no model and changes no setting. The
toponym part uses GeoWebNews, the only toponym dataset with a development part, strict match.

1. Every system alone, and recall by GeoWebNews' own toponym types.
2. How many members support the LLM's correct and wrong toponyms, and the ones it misses.
3. More general voting rules than stage 67 tries, where every voter weighs 1. A rule accepts an LLM
   toponym with at least a members in support, and one without the LLM from b members on; it may let
   the LLM alone decide adjectival forms ("American"). Two estimates: the best rule on all articles
   (too optimistic) and the best rule chosen on the other articles (cross-validated).
4. A logistic-regression stacker with and without the members' votes (cross-fitted).
5. The adjudicator: what it removed and added, right or wrong, and its unusable answers.

    python scripts/67b_diagnose_members.py
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset import config                                                   # noqa: E402
from tornado_dataset.locref import datasets as ds, settings, stacking, stats as st, tuning  # noqa: E402
from tornado_dataset.locref.adjudicate import Adjudicator                            # noqa: E402
from tornado_dataset.locref.experiments import (DESCRIPTION_SETS, TOPONYM_SETS, Layout,  # noqa: E402
                                                 development_sets, fmt, gold_spans, load_part,
                                                 member_spans, run_ensemble, split_version, system_refs)
from tornado_dataset.locref.llm import from_settings                                 # noqa: E402
from tornado_dataset.locref.pipeline import adjudicate, view                         # noqa: E402

GWN = "geowebnews"


def count(pred: set, gold: set) -> tuple[int, int, int]:
    tp = len(pred & gold)
    return tp, len(pred) - tp, len(gold) - tp


def prf(counts) -> tuple[float, float, float]:
    return st.prf(*(int(x) for x in np.sum(counts, axis=0)))


def delta(d: dict) -> str:
    return f"{100 * d['diff']:+.1f} [{100 * d['lo']:+.1f}, {100 * d['hi']:+.1f}]"


def clusters(lay, s, model, members):
    """Article → (span, LLM proposed it, members in support, adjectival, decision) per cluster."""
    s = s.with_overrides({"vote.k": 1.0, "vote.method": "rule", "adjudicator.enabled": False})
    _, decs, _ = run_ensemble(lay, s, GWN, "dev", model, list(members))
    return {k: [((d.start, d.end), "llm" in d.voters, len(set(d.voters) - {"llm"}), d.adjectival, d)
                for d in v if d.kind == "toponym"] for k, v in decs.items()}


def rule_counts(cl, gold, a, b, adj):
    return [count({sp for sp, llm, n, is_adj, _ in cl[k]
                   if ((n >= a or (adj and is_adj)) if llm else n >= b)}, g) for k, g in gold.items()]


def cross_validated(configs: list[np.ndarray], docs: list[str], folds: int, seed: int) -> np.ndarray:
    """Each article is scored with the rule that is best on the other folds."""
    f = stacking.folds_of(docs, folds, seed)
    f = np.array([f[d] for d in docs])
    out = np.zeros_like(configs[0])
    for i in range(folds):
        best = max(range(len(configs)), key=lambda j: (prf(configs[j][f != i])[2], -j))
        out[f == i] = configs[best][f == i]
    return out


def stacked(cl, gold, sources, folds, seed):
    rows = [(k, stacking.features(x[4], sources), int(x[0] in g)) for k, g in gold.items() for x in cl[k]]
    acc = stacking.cross_fit("logreg", rows, {k: len(g) for k, g in gold.items()}, folds, seed)
    out = []
    for k, g in gold.items():
        thr, probs = acc.get(k, (0.5, []))
        out.append(count({x[0] for x, p in zip(cl[k], probs) if p >= thr}, g))
    return out


def adjudicator_rows(s, model: str) -> list[str]:
    """Per dataset: the decisions at the adjudicator's best setting, replayed from stored answers."""
    esc = tuning.stages(model).get("escalation")
    if not esc or not esc["why"]["best_point"].get("adjudicator.enabled"):
        return []
    s = tuning.apply(s, model, "escalation").with_overrides(esc["why"]["best_point"])
    lay, served = Layout(s), s.require("llm.adjudicator_model")
    client = from_settings(s, served, lay.llm_cache(served, "adjudicate"))
    client.attempts = 0                                          # stored answers only
    out = []
    for name in development_sets(s, TOPONYM_SETS) + development_sets(s, DESCRIPTION_SETS):
        arts, decs, _ = run_ensemble(lay, s, name, "dev", model, list(s["vote"]["members"]))
        sc = ds.SCORING[name]

        def spans():
            refs = system_refs(decs)
            return {x["doc_id"]: set(view(refs.get(x["doc_id"], []), sc.view, sc.usage, sc.adjectival,
                                          sc.whole_categories, sc.whole_if_single, sc.outside_words)) for x in arts}
        gold = {x["doc_id"]: {(g["start"], g["end"]) for g in gold_spans(x, sc)} for x in arts}
        before = spans()
        res = adjudicate(decs, {x["doc_id"]: x for x in arts}, Adjudicator(s, client), s)
        after = spans()
        n = Counter()
        for k, g in gold.items():
            for what, x in (("removed", before[k] - after[k]), ("added", after[k] - before[k])):
                n[what, True] += len(x & g)
                n[what, False] += len(x - g)
        asked, bad = (sum(r.get(q, 0) for r in res.values()) for q in ("escalated", "fallback"))
        f = [prf([count(p[k], g) for k, g in gold.items()])[2] for p in (before, after)]
        out.append(f"| {model} | {name} | {asked} | {bad} | {fmt(f[0])} → {fmt(f[1])} | {n['removed', False]} | "
                   f"{n['removed', True]} | {n['added', True]} | {n['added', False]} |")
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--models", nargs="+", default=None, help="default: every model of the comparison")
    a = p.parse_args()
    s0 = settings.load(a.config)
    models = [tuning.version(m) for m in a.models or s0["llm"]["pipeline_models"]]
    members = s0.member_names()
    lay = Layout(s0)
    ev, cfg = s0["evaluation"], s0["stacking"]
    n_boot, bseed, folds, seed = (int(x) for x in (ev["bootstrap_resamples"], ev["bootstrap_seed"],
                                                   cfg["folds"], cfg["seed"]))
    arts, _ = load_part(lay, GWN, "dev")
    sc = ds.SCORING[GWN]
    gold = {x["doc_id"]: {(g["start"], g["end"]) for g in gold_spans(x, sc)} for x in arts}
    typ = {(x["doc_id"], g["start"], g["end"]): g["source_type"] for x in arts for g in gold_spans(x, sc)}
    text = {x["doc_id"]: x["text"] for x in arts}
    ner = member_spans(lay, members, GWN, "dev")
    tuned = {m: tuning.apply(s0, m, "members") for m in models}

    # every system alone
    alone = {m: {k: {(q["start"], q["end"]) for q in ner.get(k, {}).get(m, [])} for k in gold} for m in members}
    llm_only = {m: clusters(lay, tuned[m], m, ()) for m in models}
    for m in models:
        alone[m] = {k: {x[0] for x in llm_only[m][k]} for k in gold}
    L = [f"# Why do the NER members (not) help? — GeoWebNews development part, {len(gold)} articles, strict match", "",
         "## 1. Every system alone", "", "| system | P | R | F1 |", "|---|---|---|---|"]
    for m, pred in alone.items():
        L.append(f"| {m} | " + " | ".join(fmt(x) for x in prf([count(pred[k], g) for k, g in gold.items()])) + " |")
    L += ["", "Recall by GeoWebNews type:", "", "| type | n | " + " | ".join(alone) + " |", "|---|---|" + "---|" * len(alone)]
    for t, n in Counter(typ.values()).most_common():
        of_t = [k for k, v in typ.items() if v == t]
        L.append(f"| {t} | {n} | " + " | ".join(fmt(sum(x[1:] in pred[x[0]] for x in of_t) / n)
                                                for pred in alone.values()) + " |")

    full = {m: clusters(lay, tuned[m], m, members) for m in models}
    L += ["", "## 2. How many members support a toponym?", "",
          "\"Boundary\": overlaps a gold toponym, but is not exactly it. \"NER has it right\": a member "
          "proposed exactly the gold span there.", "",
          "| model | toponyms | " + " | ".join(f"{n} members" for n in range(len(members) + 1)) + " | NER has it right |",
          "|---|---|" + "---|" * (len(members) + 2)]
    for m in models:
        table, fixable = {}, Counter()
        for k, g in gold.items():
            for sp, llm, n, _, d in full[m][k]:
                kind = ("correct" if sp in g else
                        "wrong boundary" if any(sp[0] < y[1] and y[0] < sp[1] for y in g) else "not a place")
                key = f"{'LLM' if llm else 'only NER'}: {kind}"
                table.setdefault(key, Counter())[n] += 1
                fixable[key] += sp not in g and any((c["start"], c["end"]) in g for c in d.candidates)
        for key in sorted(table):
            L.append(f"| {m} | {key} | " + " | ".join(str(table[key][n]) for n in range(len(members) + 1))
                     + f" | {fixable[key] if 'correct' not in key else '–'} |")

    L += ["", "## 3. and 4. Could another voting rule or a stacker use the members?", "",
          "Differences in F1 with 95 % intervals (paired bootstrap over articles). \"Perfect choice\": F1 if every "
          "wrong span were rejected, for the LLM's spans and for all spans.", "",
          "| model | LLM alone | best rule of stage 67 | best general rule (optimistic) | general rule, "
          "cross-validated | stacker, LLM only | stacker with members vs LLM only | perfect choice: LLM → with members |",
          "|---|---|---|---|---|---|---|---|"]
    docs = list(gold)
    for m in models:
        base = np.array(rule_counts(llm_only[m], gold, 0, 99, False))
        configs, names, equal = [base], ["LLM alone"], [0]
        for r in range(1, len(members) + 1):
            for sub in combinations(members, r):
                cl = full[m] if r == len(members) else clusters(lay, tuned[m], m, sub)
                for x in range(r + 1):
                    for b in range(1, r + 2):
                        for adj in (False, True) if x else (False,):
                            if b == x + 1 and not adj:           # every voter weighs 1: k = b
                                equal.append(len(configs))
                            configs.append(np.array(rule_counts(cl, gold, x, b, adj)))
                            names.append(f"{', '.join(sub)}; LLM needs {x}{' (not for adjectives)' if adj else ''}, "
                                         f"without LLM {b if b <= r else 'never'}")
        top = lambda idx: max(idx, key=lambda j: (prf(configs[j])[2], -j))                      # noqa: E731
        vs = lambda c, ref=base: delta(st.paired_bootstrap(c, ref, n_boot, bseed))              # noqa: E731
        e, g_ = top(equal), top(range(len(configs)))
        cv = cross_validated(configs, docs, folds, seed)
        s_llm = stacked(llm_only[m], gold, ["llm"], folds, seed)
        s_all = stacked(full[m], gold, [*members, "llm"], folds, seed)
        perfect = [prf([count({x[0] for x in c[k]} & g, g) for k, g in gold.items()])[2] for c in (llm_only[m], full[m])]
        L.append(f"| {m} | {fmt(prf(base)[2])} | {vs(configs[e])} ({names[e]}) | {vs(configs[g_])} ({names[g_]}) | "
                 f"{vs(cv)} | {vs(s_llm)} | {vs(s_all, s_llm)} | {fmt(perfect[0])} → {fmt(perfect[1])} |")

    L += ["", "## 5. What does the adjudicator change?", "",
          "At its best setting, also where it is not used. An unusable answer leaves the earlier decision in place.", "",
          "| model | dataset | asked | unusable | F1 | removed, rightly | removed, wrongly | added, rightly | added, wrongly |",
          "|---|---|---|---|---|---|---|---|---|"]
    for m in models:
        L += adjudicator_rows(s0, m)

    L += ["", "## 6. Most frequent errors of the LLM alone (number of members that agree with the gold in brackets)", ""]
    for m in models:
        miss, extra = Counter(), Counter()
        for k, g in gold.items():
            cut = lambda sp: " ".join(text[k][sp[0]:sp[1]].split())                             # noqa: E731
            for sp in g - alone[m][k]:
                miss[f"{cut(sp)} / {typ[(k, *sp)]} ({sum(sp in alone[x][k] for x in members)})"] += 1
            for sp in alone[m][k] - g:
                extra[f"{cut(sp)} ({sum(sp not in alone[x][k] for x in members)})"] += 1
        for label, c in (("missed", miss), ("extra", extra)):
            L.append(f"- {m}, {label}: " + "; ".join(f"{n}× {x}" for x, n in c.most_common(15)))
    out = config.OUTPUT_DIR / "locref" / "diagnose_members.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
