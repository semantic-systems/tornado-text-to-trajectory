#!/usr/bin/env python
"""Stage 67 — choose the NER members (D3) on development parts.

For every candidate member, on the development parts of the toponym datasets:
single-member P/R/F1; pairwise agreement (span F1 of one member against
another); error overlap (Jaccard of the gold toponyms each misses); oracle
recall of the union. Then every combination of members is scored together with
the LLM, each at its own best vote threshold ``k`` (D6 is tuned only after D3, so
selection must not depend on one tuned ``k``). The best combination is taken if it
beats the LLM alone (paired bootstrap, Holm over the combinations), otherwise no
member (R4 in docs/LOCREF.md; it replaces the guide's forward selection, which stalls
because a single noisy voter rarely helps).

Speed is read from each member's sidecar and reported, never used (Q5).

    python scripts/67_select_members.py --llm-model <id> --part dev
"""

from __future__ import annotations

import argparse
import json
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset import config                                                   # noqa: E402
from tornado_dataset.locref import datasets as ds, scoring, settings, stats as st, tuning  # noqa: E402
from tornado_dataset.locref.experiments import (TOPONYM_SETS, Layout, development_sets,  # noqa: E402
                                                 fmt, gold_spans, load_part,
                                                 member_as_refs, member_spans, run_ensemble,
                                                 slug, system_refs, write_json)
from tornado_dataset.locref.pipeline import view                                     # noqa: E402


def pooled(lay, s, sets, part, refs_fn):
    """Per-article counts pooled over datasets (each under its own mapping), strict."""
    counts, misses = [], {}
    for name in sets:
        arts, _ = load_part(lay, name, part)
        sc = ds.SCORING[name]
        refs = refs_fn(name, arts)
        for a in arts:
            g = [(x["start"], x["end"]) for x in gold_spans(a, sc)]
            p = view(refs.get(a["doc_id"], []), sc.view, sc.usage, sc.adjectival,
                 sc.whole_categories, sc.whole_if_single, sc.outside_words)
            counts.append(scoring.counts(p, g, "strict"))
            matched = {j for _, j in scoring.match(p, g, "strict")}
            misses.update({(a["doc_id"], g[j]): True for j in range(len(g)) if j not in matched})
    return counts, set(misses)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--llm-model", required=True)
    p.add_argument("--candidates", nargs="+", default=None)
    p.add_argument("--datasets", nargs="+", default=None,
                   help="default: the toponym datasets with a development part (Q8)")
    p.add_argument("--part", default="dev")
    a = p.parse_args()
    gaps = tuning.missing(a.llm_model, "members")
    if gaps:
        print(f"refusing: {a.llm_model} has not been through {', '.join(gaps)}")
        return 2
    a.llm_model = tuning.version(a.llm_model)
    s = tuning.apply(settings.load(a.config), a.llm_model, "members")
    lay = Layout(s)
    a.datasets = a.datasets or development_sets(s, TOPONYM_SETS)
    ev = s["evaluation"]
    n_boot, seed = int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"])
    cands = a.candidates or s.member_names()
    clash = {n: [m for m in cands if m in ds.TRAINED_ON.get(n, ())] for n in a.datasets}
    clash = {n: v for n, v in clash.items() if v}
    if clash:                                 # selection pools every member over the same articles
        print(f"refusing: {clash} — these members were trained on these datasets "
              "(datasets.TRAINED_ON); leave the datasets out or the members out")
        return 2
    avail = [m for m in cands if all(lay.member(m, d, a.part).exists() for d in a.datasets)]
    print("members with outputs on every dataset:", avail)

    single, missed, speed = {}, {}, {}
    for m in avail:
        c, miss = pooled(lay, s, a.datasets, a.part,
                         lambda name, arts, m=m: member_as_refs(arts, member_spans(lay, [m], name, a.part), m))
        single[m] = st.prf(sum(x[0] for x in c), sum(x[1] for x in c), sum(x[2] for x in c))
        missed[m] = miss
        metas = [json.loads(Path(str(lay.member(m, d, a.part)) + ".meta.json").read_text())
                 for d in a.datasets if Path(str(lay.member(m, d, a.part)) + ".meta.json").exists()]
        w = sum(x["words"] for x in metas)
        speed[m] = {"seconds_per_1000_words": 1000 * sum(x["wall_seconds"] for x in metas) / max(w, 1),
                    "device": sorted({x["device"] for x in metas})}
    gold_total = None
    pair = {}
    for x, y in combinations(avail, 2):
        agree = []
        for name in a.datasets:
            arts, _ = load_part(lay, name, a.part)
            sp = member_spans(lay, [x, y], name, a.part)
            for art in arts:
                px = [(q["start"], q["end"]) for q in sp.get(art["doc_id"], {}).get(x, [])]
                py = [(q["start"], q["end"]) for q in sp.get(art["doc_id"], {}).get(y, [])]
                agree.append(scoring.counts(px, py, "strict"))
        f = st.prf(sum(q[0] for q in agree), sum(q[1] for q in agree), sum(q[2] for q in agree))[2]
        inter, union = missed[x] & missed[y], missed[x] | missed[y]
        pair[f"{x}|{y}"] = {"span_f1": f, "error_overlap_jaccard": len(inter) / max(len(union), 1)}
    all_missed = set.intersection(*missed.values()) if missed else set()
    c_any, _ = pooled(lay, s, a.datasets, a.part, lambda name, arts: member_as_refs(arts, member_spans(lay, avail[:1], name, a.part), avail[0])) if avail else ([], set())
    gold_total = sum(x[0] + x[2] for x in c_any)
    oracle_recall = 1 - len(all_missed) / max(gold_total, 1) if avail else float("nan")

    f1 = lambda counts: st.prf(*map(sum, zip(*counts)))[2]

    def ensemble_counts(members):
        """Counts at the best k. Every voter weighs 1 (R4.4), so k = 1 … number of voters are
        all the rules there are: from "any voter" to "all agree"; equal F1: the smaller k."""
        return max((counts_at(members, k) for k in range(1, len(members) + 2)), key=f1)

    def counts_at(members, k):
        s2 = s.with_overrides({"vote.k": k, "adjudicator.enabled": False})
        counts = []
        for name in a.datasets:
            arts, decs, _ = run_ensemble(lay, s2, name, a.part, a.llm_model, members)
            refs = system_refs(decs)
            sc = ds.SCORING[name]
            for art in arts:
                g = [(q["start"], q["end"]) for q in gold_spans(art, sc)]
                pr = view(refs.get(art["doc_id"], []), sc.view, sc.usage, sc.adjectival,
                 sc.whole_categories, sc.whole_if_single, sc.outside_words)
                counts.append(scoring.counts(pr, g, "strict"))
        return counts

    # Every combination of members, each at its own best k (R4, amended D3).
    sets = [c for n in range(len(avail) + 1) for c in combinations(avail, n)]
    scored = {c: ensemble_counts(list(c)) for c in sets}
    best = max(sets, key=lambda c: (f1(scored[c]), -len(c)))            # equal F1: fewer members
    tests = {c: st.paired_bootstrap(scored[c], scored[()], n_boot, seed) for c in sets if c}
    holm = st.holm({c: t["p_bootstrap"] for c, t in tests.items()}, float(ev["alpha"]))
    chosen = list(best) if best and holm[best]["reject"] else []
    ranking = [{"members": list(c), "f1": f1(scored[c]), "delta": tests.get(c),
                "p_holm": holm[c]["p_holm"] if c else None}
               for c in sorted(sets, key=lambda c: (-f1(scored[c]), len(c)))]
    res = {"single": single, "pairwise": pair, "oracle_recall_all_members": oracle_recall,
           "speed": speed, "combinations": ranking, "selected": chosen,
           "provenance": s.provenance(), "datasets": a.datasets, "part": a.part}
    absent = [m for m in cands if m not in avail]
    if absent:
        print(f"not considered (no output on every dataset): {', '.join(absent)}")
    name = f"member_selection_{slug(a.llm_model)}_{a.part}"
    write_json(lay.root / "scores" / f"{name}.json", res)
    print("wrote", tuning.record(a.llm_model, "members", {"vote.members": chosen},
                                 {"rule": "D3", "considered": avail, "not_considered": absent}))
    L = [f"# NER member selection (D3) — {a.llm_model}, development parts", "",
         f"Datasets {', '.join(a.datasets)} ({a.part}), strict match, each under its own mapping.", "",
         "| member | P | R | F1 | s / 1,000 words | device |", "|---|---|---|---|---|---|"]
    for m, (pp, rr, ff) in single.items():
        L.append(f"| {m} | {fmt(pp)} | {fmt(rr)} | {fmt(ff)} | "
                 f"{speed[m]['seconds_per_1000_words']:.2f} | {', '.join(speed[m]['device'])} |")
    L += ["", f"Oracle recall of all members together: {fmt(oracle_recall)}", "",
          "| pair | span F1 between members | error overlap (Jaccard of misses) |", "|---|---|---|"]
    for k, v in pair.items():
        L.append(f"| {k} | {fmt(v['span_f1'])} | {v['error_overlap_jaccard']:.2f} |")
    L += ["", f"All {len(sets)} combinations (LLM + members, best k for each, rule voting), top 10 and "
          "the LLM alone:", "", "| members | F1 | ΔF1 vs LLM alone [95 %] | p (Holm) |", "|---|---|---|---|"]
    for r in ranking[:10] + [x for x in ranking[10:] if not x["members"]]:
        d = r["delta"]
        L.append(f"| {', '.join(r['members']) or 'LLM alone'} | {fmt(r['f1'])} | "
                 + (f"{100 * d['diff']:+.1f} [{100 * d['lo']:+.1f}, {100 * d['hi']:+.1f}] | {r['p_holm']:.4f} |"
                    if d else "– | – |"))
    L += ["", f"**Selected: {', '.join(chosen) or 'no member'}** ("
          + ("the best combination" if chosen else "the LLM alone scores best" if not best else
             f"the best combination, {', '.join(best)}, is not significantly better than the LLM alone") + ")."]
    out = config.OUTPUT_DIR / "locref" / f"{name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
