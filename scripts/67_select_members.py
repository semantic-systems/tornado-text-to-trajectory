#!/usr/bin/env python
"""Stage 67 — choose the NER members and the vote rule (D3, D6) on development parts.

For every member, on the development parts of the toponym datasets: single-member P/R/F1;
pairwise agreement (span F1 of one member against another); error overlap (Jaccard of the gold
toponyms each misses); oracle recall of the union. Then every combination of members is scored
together with the LLM, with every vote rule (``tuning.vote_rules``), for all models of the
comparison. The combination and rule with the best average score are chosen for all models alike,
if they beat the LLM alone (decision 29 in docs/LOCREF.md). The result is kept in ``config.toml``
(``vote.members``, ``vote.k``, ``vote.weights.llm``).

Speed is read from each member's sidecar and reported, never used (Q5).

    python scripts/67_select_members.py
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
                                                 member_as_refs, member_spans, write_json)
from tornado_dataset.locref.pipeline import scored_spans  # noqa: E402


def pooled(lay, s, sets, part, refs_fn):
    """Per-article counts pooled over datasets (each under its own mapping), strict."""
    counts, misses = [], {}
    for name in sets:
        arts, _ = load_part(lay, name, part)
        sc = ds.SCORING[name]
        refs = refs_fn(name, arts)
        for a in arts:
            g = [(x["start"], x["end"]) for x in gold_spans(a, sc)]
            p = scored_spans(refs.get(a["doc_id"], []), sc, a["text"])
            counts.append(scoring.counts(p, g, "strict"))
            matched = {j for _, j in scoring.match(p, g, "strict")}
            misses.update({(a["doc_id"], g[j]): True for j in range(len(g)) if j not in matched})
    return counts, set(misses)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--models", nargs="+", default=None, help="default: llm.pipeline_models")
    p.add_argument("--candidates", nargs="+", default=None)
    p.add_argument("--datasets", nargs="+", default=None,
                   help="default: the toponym datasets with a development part (Q8)")
    p.add_argument("--part", default="dev")
    a = p.parse_args()
    s = settings.load(a.config)
    lay = Layout(s)
    a.datasets = a.datasets or development_sets(s, TOPONYM_SETS)
    ev = s["evaluation"]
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

    # Every combination of members with every vote rule, for all models.
    models = [tuning.version(m) for m in a.models or s["llm"]["pipeline_models"]]
    options, rule = {}, {}
    for c in (c for n in range(len(avail) + 1) for c in combinations(avail, n)):
        found = {}
        for k, w in tuning.vote_rules(len(c)):
            s2 = s.with_overrides({"vote.k": k, "vote.weights.llm": w, "adjudicator.enabled": False})
            found[k, w] = {m: tuning.development_counts(tuning.apply(s2, m), m, list(c))[0] for m in models}
        key = ", ".join(c) or "LLM alone"
        rule[key] = max(found, key=lambda r: sum(tuning.score(x) for x in found[r].values()))
        options[key] = found[rule[key]]
    res = tuning.joint(options, ev)
    need, votes = rule[res["chosen"]]
    chosen = {"vote.members": res["chosen"].split(", ") if res["chosen"] != "LLM alone" else [],
              "vote.k": need, "vote.weights.llm": votes}
    absent = [m for m in cands if m not in avail]
    if absent:
        print(f"not considered (no output on every dataset): {', '.join(absent)}")
    name = f"member_selection_{a.part}"
    write_json(lay.root / "scores" / f"{name}.json",
               {"single": single, "pairwise": pair, "oracle_recall_all_members": oracle_recall, "speed": speed,
                "combinations": res, "rules": rule, "chosen": chosen, "models": models,
                "provenance": s.provenance(), "datasets": a.datasets, "part": a.part})
    L = ["# NER members and vote rule (D3, D6), one choice for all models — development parts", "",
         f"Datasets {', '.join(a.datasets)} ({a.part}), strict match, each under its own mapping.", "",
         "| member | P | R | F1 | s / 1,000 words | device |", "|---|---|---|---|---|---|"]
    for m, (pp, rr, ff) in single.items():
        L.append(f"| {m} | {fmt(pp)} | {fmt(rr)} | {fmt(ff)} | "
                 f"{speed[m]['seconds_per_1000_words']:.2f} | {', '.join(speed[m]['device'])} |")
    L += ["", f"Oracle recall of all members together: {fmt(oracle_recall)}", "",
          "| pair | span F1 between members | error overlap (Jaccard of misses) |", "|---|---|---|"]
    for k, v in pair.items():
        L.append(f"| {k} | {fmt(v['span_f1'])} | {v['error_overlap_jaccard']:.2f} |")
    short = [m.removeprefix("locref-") for m in models]
    L += ["", f"LLM + members, each combination with its best vote rule, {len(options)} combinations: the best 8 and the "
          "LLM alone. Score = mean of strict toponym F1 and strict description F1 (R4.2).", "",
          "| members | votes needed | LLM votes | " + " | ".join(short) + " | average | vs LLM alone [99 %] | p (Holm) |",
          "|---|---|---|" + "---|" * (len(short) + 3)]
    ranked = sorted(options, key=lambda o: -res["mean"][o])
    for o in ranked[:8] + [o for o in ranked[8:] if o == "LLM alone"]:
        t = res["test"].get(o)
        L.append(f"| {o} | {rule[o][0]:g} | {rule[o][1]:g} | "
                 + " | ".join(fmt(tuning.score(options[o][m])) for m in models) + f" | {fmt(res['mean'][o])} | "
                 + (f"{100 * t['diff']:+.1f} [{100 * t['lo']:+.1f}, {100 * t['hi']:+.1f}] | {t['p_holm']:.4f} |"
                    if t else "– | – |"))
    same = all(s.get(x) == v for x, v in chosen.items())
    L += ["", f"**Chosen for all models: {res['chosen']}; {need:g} votes needed, the LLM has {votes:g}.** "
          + ("config.toml has these values." if same else f"config.toml differs: set {json.dumps(chosen)}.")]
    out = config.OUTPUT_DIR / "locref" / f"{name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(L[-1])
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
