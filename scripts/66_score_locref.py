#!/usr/bin/env python
"""Stage 66 — score recognition, usage, roles and agreement (guide §5, D10).

Subcommands
-----------
recognition  every listed system on every listed dataset part: precision,
             recall, F1, strict and relaxed, with 95% intervals by bootstrap
             over articles; recall per gold category, precision per predicted
             category; usage accuracy and macro-F1 where gold usage exists.
             ``--compare A:B`` pairs get a paired bootstrap difference and
             McNemar's test on mention-level decisions, Holm-corrected across
             all listed pairs at the configured α.
roles        step-7 records against GANDR's generation parameters (relation
             class, bearing, distance, second landmark), or against
             hand-annotated role records (``--gold``).
agreement    two annotations of the same articles (article JSONL with gold
             spans): pairwise span F1 strict and relaxed, Cohen's kappa for
             level and usage on matched spans — the human ceiling (guide §4).
select       R1: the extractor, on the development parts.
final        the tables of the final test: every held-out part, systems and comparisons fixed. Three
             families of tests, each Holm-corrected on its own: the primary comparisons, the
             NER members left out one at a time, and the step table of all four models
             (decision 35; the last two are secondary).
fewshot      one model's answers with and without the few-shot examples, on the development
             parts. A report; whether they are used is decision 28.
gold         before the final test: what each held-out part's gold holds and what its scoring
             mapping keeps (counts only; no text, no prediction is read or printed).
reproduce    phase-3 exit: one member re-run on a whole dataset
             (62 --reproduction) against the survey's published F1
             (resources/published_scores.toml); passes within one F1 point.

Systems: ``member:<name>``, ``llm:<model>``, ``ensemble:<stage-64 tag>``, and the
outputs of a frozen stage-69 run: ``frozen:<out>`` (the pipeline),
``frozen-vote:<out>`` (the same without the adjudicator), ``frozen-member:<out>:<member>`` and ``frozen-llm:<out>`` (its members and its
LLM extractor alone, run in the same release — the re-run baselines), and
``frozen-vote-without:<out>:<members out>:<member>`` (the vote again from the stored outputs, without
one member and without the adjudicator).

``--published`` adds the published scores of resources/published_scores.toml
for the same datasets beside the re-run results (reported, not tested).

    python scripts/66_score_locref.py final                 # the final test on the public held-out parts

    python scripts/66_score_locref.py recognition --part dev --datasets lgl harvey2017 \\
        --systems member:stanza llm:<id> ensemble:dev-rules ensemble:dev-adj \\
        --compare ensemble:dev-adj:member:stanza ensemble:dev-adj:ensemble:dev-rules
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset import config                                                  # noqa: E402
from tornado_dataset.locref import (calibration, datasets as ds, scoring, settings,  # noqa: E402
                                    stats as st, tuning)
from tornado_dataset.locref.experiments import (Layout, development_sets, fmt, fmt_ci, gold_spans,  # noqa: E402
                                                 llm_as_refs, load_part, member_as_refs,
                                                 member_spans, read_by_doc, read_decisions, run_name,
                                                 score_system, slug, system_refs, write_json)
from tornado_dataset.locref.pipeline import combine, scored_spans  # noqa: E402
from tornado_dataset.locref.runner import read_spans                                # noqa: E402

OUT = config.OUTPUT_DIR / "locref"


# The tables of the overview, by what a dataset annotates (datasets.Scoring.view).
OVERVIEW = {"Place names in news articles: strict F1": (("toponyms",), False),                   # views, partial gold
            "Location descriptions in news articles: strict F1": (("descriptions",), False),
            "Location references in reports and tweets: strict F1": (("outermost", "units"), False),
            "Location descriptions, one annotated per article: share found exactly": (("descriptions",), True)}


def refs_for(lay, system: str, name: str, part: str, arts):
    kind, _, arg = system.partition(":")
    if kind == "member":
        return member_as_refs(arts, member_spans(lay, [arg], name, part), arg)
    if kind == "llm":
        if part == "dev":                                           # the answers the pipeline uses
            arg = tuning.version(arg)
        llm = read_by_doc(lay.llm(arg, name, part))
        if not llm:
            raise FileNotFoundError(f"no LLM output {lay.llm(arg, name, part)}")
        return llm_as_refs(arts, llm)
    if kind == "ensemble":
        return system_refs(read_decisions(lay.combined(arg, name, part)))
    if kind.startswith("frozen"):
        run = lay.s.dir("processed") / arg.split(":")[0].format(dataset=name)
        if kind in ("frozen", "frozen-vote"):
            return system_refs(read_decisions(run / ("decisions.jsonl" if kind == "frozen" else "decisions_vote.jsonl")))
        if kind == "frozen-llm":
            return llm_as_refs(arts, read_by_doc(run / "llm_extract.jsonl"))
        if kind == "frozen-vote-without":          # the frozen vote again, from its stored outputs
            run_, ner_, drop = arg.split(":")
            run, ner = (lay.s.dir("processed") / x.format(dataset=name) for x in (run_, ner_))
            s2 = tuning.apply(lay.s, json.loads((run / "manifest.json").read_text())["model"])
            members = [m for m in s2["vote"]["members"] if m != drop]
            s2 = s2.with_overrides({"vote.members": members, "adjudicator.enabled": False})
            llm, spans = read_by_doc(run / "llm_extract.jsonl"), {}
            for m in members:
                for doc, sp in read_spans(ner / f"member_{m}.jsonl").items():
                    spans.setdefault(doc, {})[m] = sp
            cal = calibration.load(Layout(s2).calibration())
            return system_refs({x["doc_id"]: combine(x, llm.get(x["doc_id"]), spans.get(x["doc_id"], {}), s2, cal)
                                for x in arts})
        if kind == "frozen-member":
            m = arg.split(":", 1)[1]
            spans = {k: {m: v} for k, v in read_spans(run / f"member_{m}.jsonl").items()}
            return member_as_refs(arts, spans, m)
    raise ValueError(f"unknown system {system!r}")


def published(s, dataset: str | None = None) -> list[dict]:
    """Filled rows of resources/published_scores.toml (PLACEHOLDER values are skipped)."""
    import tomllib
    rows = tomllib.loads(s.resource("published_scores.toml").read_text(encoding="utf-8"))["score"]
    return [r for r in rows if (dataset is None or r["dataset"] == dataset)
            and isinstance(r.get("value"), (int, float))]


def _trained_member(system: str, dataset: str) -> bool:
    """A single-member system whose member was trained on ``dataset`` (datasets.TRAINED_ON)."""
    kind, _, arg = system.split(" [")[0].partition(":")
    member = arg if kind == "member" else arg.split(":", 1)[-1] if kind == "frozen-member" else ""
    return member in ds.TRAINED_ON.get(dataset, ())


def split_pair(spec: str, systems: list[str]) -> tuple[str, str]:
    for s_ in systems:
        if spec.startswith(s_ + ":") and spec[len(s_) + 1:] in systems:
            return s_, spec[len(s_) + 1:]
    raise ValueError(f"--compare {spec!r}: both sides must be listed in --systems")


def cmd_recognition(a, s) -> int:
    lay = Layout(s)
    ev = s["evaluation"]
    results, lines = {}, []
    pairs = [split_pair(c, a.systems) for c in a.compare]

    def label(system: str) -> str:                 # final: what the tables call a system
        base, sep, rest = system.partition(" [")
        return getattr(a, "names", {}).get(base, base) + sep + rest
    pvals, comps = {}, {}
    kept = {}
    for name in (r for d in a.datasets for r in ds.results_of(d)):
        data = ds.SAME_ARTICLES.get(name, name)           # the new test set has two results on the same articles
        arts, split = load_part(lay, data, a.part)
        sc = ds.SCORING.get(name, ds.SCORING["test"])
        refs = {}
        for system in a.systems:
            if sc.view == "descriptions" and system.startswith(("member:", "frozen-member:")):
                continue                                                # they find names only
            try:
                refs[system] = refs_for(lay, system, data, a.part, arts)
            except FileNotFoundError as exc:
                print(f"{name}: {system} skipped — {exc}")
        kept[name] = (arts, refs)
        results[name] = {"split_provisional": split.get("provisional"), "split_mode": split.get("mode"),
                         "articles": len(arts),
                         "mapping": sc.__dict__, "systems": {}}
        for system, r in refs.items():
            results[name]["systems"][system] = {m: score_system(arts, r, name, s, m)
                                                for m in ("strict", "relaxed")}
        if sc.view == "units":                # the mapping's effect, shown beside it (FGLOCTweet)
            plain = dataclasses.replace(sc, view="outermost", whole_addresses=False)
            for system, r in refs.items():
                results[name]["systems"][f"{system} [unmapped: outermost]"] = {
                    m: score_system(arts, r, name, s, m, plain) for m in ("strict", "relaxed")}
        for x, y in pairs:
            if x not in refs or y not in refs:
                continue
            for mode in ("strict", "relaxed"):
                ca = results[name]["systems"][x][mode]["_counts"]
                cb = results[name]["systems"][y][mode]["_counts"]
                which = "recall" if sc.partial_gold else "f1"
                pb = st.paired_bootstrap(ca, cb, int(ev["bootstrap_resamples"]),
                                         int(ev["bootstrap_seed"]), which)
                da, db = [], []
                for art in arts:
                    g = [(q["start"], q["end"]) for q in gold_spans(art, sc)]
                    pa = scored_spans(refs[x].get(art["doc_id"], []), sc, art["text"])
                    pb_ = scored_spans(refs[y].get(art["doc_id"], []), sc, art["text"])
                    units = sorted(set(g) | set(pa) | set(pb_))
                    if sc.partial_gold:
                        units = sorted(set(g))
                    da += scoring.decisions(pa, g, units, mode)
                    db += scoring.decisions(pb_, g, units, mode)
                mc = st.mcnemar(da, db)
                key = f"{name}|{mode}|{label(x)} vs {label(y)}"
                comps[key] = {"metric": which, **pb, "mcnemar": mc}
                pvals[key] = mc["p"]
    holm = st.holm(pvals, float(ev["alpha"])) if pvals else {}
    for k in comps:
        comps[k]["holm"] = holm.get(k)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    lines += [f"# Location reference recognition — {a.part} scores", "",
              f"Written {stamp} UTC · configuration sha256 `{s.sha256[:12]}` · {s.version} · "
              f"git `{s.provenance()['git_sha'][:12]}`", "",
              "Micro-averaged over mentions; 95% intervals by bootstrap over articles "
              f"({ev['bootstrap_resamples']} resamples). Strict = identical span; relaxed = any "
              "overlap, one-to-one. Each dataset is scored under its own place definition "
              "(mapping below each table).", ""]
    if len(results) > 1:
        lines += ["## Overview", "", "Every dataset has its own definition of a place, so only systems are compared, never "
                  "datasets, and scores of different datasets are not averaged.", ""]
        for title, (views, partial) in OVERVIEW.items():
            cols = {n: r["systems"] for n, r in results.items()
                    if r["mapping"]["view"] in views and r["mapping"]["partial_gold"] == partial}
            rows = [x for x in a.systems if any(x in c for c in cols.values())]
            if rows:
                lines += [f"### {title}", "", "| system | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
                lines += [f"| {label(x)} | " + " | ".join(
                    fmt(c.get(x, {}).get("strict", {}).get("accuracy" if partial else "f1"))
                    for c in cols.values()) + " |" for x in rows]
                lines.append("")
    for name, res in results.items():
        flag = " — **provisional split**" if res["split_provisional"] else ""
        partial = res["mapping"]["partial_gold"]
        lines += [f"## {name} ({a.part}, {res['articles']} articles){flag}", "",
                  "| system | strict accuracy | relaxed accuracy |" if partial else
                  "| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |",
                  "|---|---|---|" if partial else "|---|---|---|---|---|---|---|"]
        for system, r in res["systems"].items():
            mark = " †" if name == "gandr" and "gemma" in system.lower() else ""
            if _trained_member(system, name):
                mark += " ‡"
            row = [label(system) + mark]
            for m in ("strict", "relaxed"):
                x = r[m]
                if partial:
                    row.append(fmt(x.get("accuracy")) + fmt_ci(x.get("accuracy_ci")))
                    continue
                row += [fmt(x.get("precision")) + fmt_ci(x.get("precision_ci")),
                        fmt(x.get("recall")) + fmt_ci(x.get("recall_ci")),
                        fmt(x.get("f1")) + fmt_ci(x.get("f1_ci"))]
            lines.append("| " + " | ".join(row) + " |")
        m = res["mapping"]
        lines += ["", f"Mapping: predictions `{m['view']}`, usage `{m['usage']}`, adjectival "
                      f"`{m['adjectival']}`, gold levels `{', '.join(m['gold_levels'])}`"
                      + (" — accuracy: share of the one annotated description per article recognised; "
                         "precision undefined" if m["partial_gold"] else "")
                      + (f". Source: {m['source']}" if m["source"] else ""), ""]
        if name == "gandr":
            lines += ["† GANDR was generated by Gemma 3 27B; Gemma-family results on it may be "
                      "inflated (guide §8).", ""]
        if any(_trained_member(sy, name) for sy in res["systems"]):
            lines += [f"‡ trained on {name} ({', '.join(ds.TRAINED_ON[name])}): reported, never used "
                      "for a decision; ensembles scored here exclude it.", ""]
        if m["view"] == "units":
            lines += ["Rows marked [unmapped: outermost] score the same output without the unit "
                      "mapping, to show its effect.", ""]
        for system, r in res["systems"].items():
            u = r["strict"].get("usage")
            if u:
                lines.append(f"- usage, {label(system)}: accuracy {fmt(u['accuracy'])}, macro-F1 "
                             f"{fmt(u['macro_f1'])}, κ {u['kappa']:.2f} on {u['matched']} matched toponyms")
        cats = {sy: r["strict"]["recall_by_gold_category"] for sy, r in res["systems"].items()
                if not sy.endswith("[unmapped: outermost]")}
        allc = sorted({c for v in cats.values() for c in v})
        if len(allc) > 1:
            lines += ["", "Strict recall by gold category:", "",
                      "| category | gold | " + " | ".join(label(c) for c in cats) + " |",
                      "|---|---:|" + "---|" * len(cats)]
            for c in allc:
                g = next((v[c]["gold"] for v in cats.values() if c in v), 0)
                lines.append(f"| {c} | {g} | " + " | ".join(fmt(v.get(c, {}).get("recall")) for v in cats.values()) + " |")
        if a.published:
            pub = published(s, name)
            if pub:
                lines += ["", "Published results on this dataset (reported alongside, not re-run, "
                          "not tested; guide §5):", "",
                          f"| paper | system | evaluated on | counting rule | F1 | {label(a.systems[0])}, same rule |",
                          "|---|---|---|---|---|---|"]
                arts_, refs_ = kept[name]
                for r in pub:
                    mm = r.get("match")
                    if mm not in ("strict", "relaxed", *scoring.PROTOCOLS):
                        mm = None
                    ours, x = None, res["systems"].get(a.systems[0])
                    if mm and x:
                        ours = (x[mm] if mm in x else score_system(arts_, refs_[a.systems[0]], name, s, mm)).get("f1")
                    same = r["evaluated_on"] == "whole dataset" and res.get("split_mode") == "whole_test"
                    lines.append(f"| {r['paper']} | {r['system']} | {r['evaluated_on']} | "
                                 f"{r.get('match')} | {100 * r['value']:.1f} | "
                                 + ("–" if ours is None else f"{fmt(ours)} ({100 * (ours - r['value']):+.1f})" if same
                                    else f"{fmt(ours)} (other test articles)") + " |")
        lines.append("")
    if comps:
        lines += ["## Planned comparisons", "",
                  f"Difference A − B in the metric with a paired bootstrap interval (same article "
                  f"resamples). Test: McNemar on mention-level decisions (guide §5, after Gritta et al. "
                  f"2020), Holm-corrected over the {len(comps)} comparisons of this run, α = {ev['alpha']}. "
                  "Units are the gold mentions and every mention either system predicted; a system is "
                  "correct on a gold unit it finds and on a non-gold unit it does not predict, so b counts "
                  "units only A gets right and c units only B gets right. McNemar weighs a missed and a "
                  "spurious mention equally, F1 does not: the two can point in different directions, and "
                  "both are reported.", "",
                  "| comparison (A vs B) | metric | A − B [95% CI] | McNemar b / c | favours | p | p (Holm) | significant |",
                  "|---|---|---|---|---|---|---|---|"]
        for k, c in comps.items():
            h = c["holm"] or {}
            lines.append(f"| {k.replace('|', ', ')} | {c['metric']} | {100 * c['diff']:+.1f} [{100 * c['lo']:+.1f}, "
                         f"{100 * c['hi']:+.1f}] | {c['mcnemar']['b']} / {c['mcnemar']['c']} | "
                         f"{'A' if c['mcnemar']['b'] > c['mcnemar']['c'] else 'B' if c['mcnemar']['c'] > c['mcnemar']['b'] else '–'} | "
                         f"{c['mcnemar']['p']:.2g} | {h.get('p_holm', float('nan')):.2g} | "
                         f"{'yes' if h.get('reject') else 'no'} |")
    tag = a.out or f"scores_{a.part}"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{tag}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(lay.root / "scores" / f"{tag}.json", {"results": results, "comparisons": comps,
                                                     "provenance": s.provenance()})
    print(f"wrote {OUT / f'{tag}.md'}")
    return 0


# Decision 33: what the fast variant loses, without the slowest member (GazPNE2 runs on the CPU).
FAST_WITHOUT = "gazpne2"


def cmd_final(a, s) -> int:
    """The tables of the final test. Systems and comparisons are fixed here, before the test runs:
    the primary pipeline against its parts and every NER member (R4.6), and, as a second family,
    against the pipelines of the other models."""
    models, sets = list(s["llm"]["pipeline_models"]), list(s["evaluation"]["held_out"])
    if a.part == "dev":
        sets = development_sets(s, sets)
    root, top = s.dir("processed"), f"final_{a.part}"
    models = [m for m in models if a.part == "test" or (root / top / slug(m)).exists()]       # a rehearsal may run one
    gaps = [f"{m} on {d}" for m in models for d in sets if not (root / top / slug(m) / d / "manifest.json").exists()]
    no_k0 = [f"{m}+k0 on {d}" for m in models for d in sets
             if not (root / top / run_name(f"{m}+k0") / d / "manifest.json").exists()]
    if a.part == "test":
        gaps += no_k0
    if gaps or not models:
        print("the final test is not complete:\n  " + "\n  ".join(gaps or ["nothing has run"]))
        return 2
    run = {m: f"{top}/{slug(m)}/{{dataset}}" for m in models}
    short = {m: m.removeprefix("locref-") for m in models}
    main, *others = models
    vote, fast = f"frozen-vote:{run[main]}", f"frozen-vote-without:{run[main]}:{top}/ner/{{dataset}}:{FAST_WITHOUT}"
    parts = {f"frozen:{run[main]}": f"pipeline ({short[main]})", vote: "without the adjudicator",
             fast: f"without the adjudicator and {FAST_WITHOUT}", f"frozen-llm:{run[main]}": "LLM alone (with examples)",
             **{f"frozen-member:{top}/ner/{{dataset}}:{m}": m for m in s.member_names()}}
    rivals = {f"frozen:{run[m]}": f"pipeline ({short[m]})" for m in models}
    for tag, systems in (("", parts), ("_models", rivals)):
        first, *rest = systems
        if rest:
            compare = [f"{vote}:{x}" if x == fast else f"{first}:{x}" for x in rest]     # one change at a time
            cmd_recognition(argparse.Namespace(part=a.part, datasets=sets, systems=list(systems), names=systems,
                                               compare=compare, out=top + tag,
                                               published=a.part == "test" and not tag), s)
            table = (OUT / f"{top + tag}.md").read_text(encoding="utf-8").partition("## Overview")[2]
            print("\n## Overview" + table.partition("\n## ")[0])
    # secondary (decision 35): each NER member left out of the vote, for the primary model
    ner = f"{top}/ner/{{dataset}}"
    without = {vote: "without the adjudicator",
               **{f"frozen-vote-without:{run[main]}:{ner}:{m}": f"without the adjudicator and {m}"
                  for m in s["vote"]["members"]}}
    cmd_recognition(argparse.Namespace(part=a.part, datasets=sets, systems=list(without), names=without,
                                       compare=[f"{vote}:{x}" for x in list(without)[1:]],
                                       out=f"{top}_members", published=False), s)
    print(f"\nNER members left out: {OUT / (top + '_members.md')}")
    # secondary (decision 35): the step table of every model with both runs
    stepped = [m for m in models if not any(x.startswith(f"{m}+k0 ") for x in no_k0)]
    if stepped:
        print("\n".join(final_steps(s, a.part, sets, stepped, top)))
    else:
        print("\nno step table: no model has run without the examples")
    return 0


def final_steps(s, part: str, sets: list[str], models: list[str], top: str) -> list[str]:
    """The step table of the development parts (68 steps, tuning.step_rows), computed again on the held-out
    parts from the stored outputs of stage 69: the LLM's answers with and without the examples and the NER
    members' spans. The row with the NER members must equal the stored vote, which is checked; the last
    row is the stored pipeline. One family of tests per dataset: each row against the row above it, the
    difference averaged over the models, paired bootstrap over articles, Holm over the rows."""
    lay, ev, root = Layout(s), s["evaluation"], s.dir("processed")
    rows, alpha = tuning.step_rows(s), float(s["evaluation"]["alpha"])
    names, q = [r[0] for r in rows] + ["+ adjudicator"], 50 * alpha
    L = [f"# What each step adds — {part} parts", "",
         "Every row has everything above it; strict F1 (GANDR: the share of annotated descriptions found "
         "exactly). The first row is the LLM without the few-shot examples and without any clean-up; the "
         "last is the frozen pipeline. Difference: to the row above, averaged over the models, with its "
         f"{100 * (1 - alpha):.0f} % interval (paired bootstrap over articles) and p, Holm-corrected over the "
         "rows of the same dataset. A secondary analysis (decision 35).", ""]
    out, problems = {}, []
    for name in sets:
        arts, _ = load_part(lay, name, part)
        sc = ds.SCORING.get(name, ds.SCORING["test"])
        gold = [[(g["start"], g["end"]) for g in gold_spans(x, sc)] for x in arts]
        which = "recall" if sc.partial_gold else "f1"
        count = lambda refs: [scoring.counts(scored_spans(refs[x["doc_id"]], sc, x["text"]), g, "strict")
                              for x, g in zip(arts, gold)]
        ner, counts = root / top / "ner" / name, {}
        for m in models:
            for label, k, off, members in rows:
                v = f"{m}+k{k}"
                s2 = tuning.apply(s.with_overrides(off), v).with_overrides(
                    {"vote.members": members, "vote.use_llm": True, "adjudicator.enabled": False})
                llm, spans = read_by_doc(root / top / run_name(v) / name / "llm_extract.jsonl"), {}
                for mem in members:
                    for doc, sp in read_spans(ner / f"member_{mem}.jsonl").items():
                        spans.setdefault(doc, {})[mem] = sp
                cal = calibration.load(Layout(s2).calibration())
                counts[f"{label}|{m}"] = count(system_refs(
                    {x["doc_id"]: combine(x, llm.get(x["doc_id"]), spans.get(x["doc_id"], {}), s2, cal) for x in arts}))
            run = root / top / run_name(tuning.version(m)) / name
            if count(system_refs(read_decisions(run / "decisions_vote.jsonl"))) != counts[f"+ NER members|{m}"]:
                problems.append(f"{m} on {name}: the row with the NER members differs from the stored vote")
            counts[f"+ adjudicator|{m}"] = count(system_refs(read_decisions(run / "decisions.jsonl")))
        dist = st.macro_bootstrap({key: {name: c} for key, c in counts.items()}, {name: which},
                                  int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"]))
        point = {key: st.prf(*(sum(x[i] for x in c) for i in range(3)))[1 if which == "recall" else 2]
                 for key, c in counts.items()}
        diff = {y: sum(dist[f"{y}|{m}"] - dist[f"{x}|{m}"] for m in models) / len(models)
                for x, y in zip(names, names[1:])}
        holm = st.holm({n: st.bootstrap_p(d) for n, d in diff.items()}, alpha)
        mean = {n: sum(point[f"{n}|{m}"] for m in models) / len(models) for n in names}
        short = [m.removeprefix("locref-") for m in models]
        L += [f"## {name} ({len(arts)} articles, {sum(map(len, gold))} gold spans)", "",
              "| step | " + " | ".join(short) + " | mean | difference [99 %] | p (Holm) |",
              "|---|" + "---|" * (len(models) + 3)]
        for i, n in enumerate(names):
            cells = " | ".join(fmt(point[f"{n}|{m}"]) for m in models)
            if i:
                d = diff[n]
                tail = (f"{100 * (mean[n] - mean[names[i - 1]]):+.1f} [{100 * float(np.percentile(d, q)):+.1f}, "
                        f"{100 * float(np.percentile(d, 100 - q)):+.1f}] | {holm[n]['p_holm']:.4f}")
            else:
                tail = "– | –"
            L.append(f"| {n} | {cells} | {fmt(mean[n])} | {tail} |")
        L.append("")
        out[name] = {"measure": which, "scores": point, "articles": len(arts),
                     "difference": {n: {"mean": float(np.mean(d)), "p_holm": holm[n]["p_holm"]} for n, d in diff.items()}}
    if problems:
        L += ["**Check failed:**", *[f"- {x}" for x in problems], ""]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{top}_steps.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(OUT / f"{top}_steps.json", {"models": models, "rows": names, "datasets": out, "problems": problems})
    return L


def cmd_roles(a, s) -> int:
    lay = Layout(s)
    lines = [f"# Step 7 role parsing — {a.part}", ""]
    out = {}
    for name in a.datasets:
        arts, _ = load_part(lay, name, a.part)
        roles = defaultdict(dict)
        for r in ds.read_jsonl(lay.roles(a.model, a.source, name, a.part)):
            roles[r["doc_id"]][r["description_id"]] = r
        if name == "gandr":
            rows = []
            for art in arts:
                for g in art["gold"]:
                    pred = roles.get(art["doc_id"], {}).get(g["id"]) if a.source == "gold" else next(
                        (r for r in roles.get(art["doc_id"], {}).values()
                         if r["span"][0] < g["end"] and g["start"] < r["span"][1]), None)
                    rows.append(scoring.roles_vs_gandr(pred, {**g["attrs"], "expression": g["text"]}))
            agg = {}
            for k in ("parsed", "class_ok", "direction_ok", "distance_ok", "landmarks_ok", "second_landmark_ok"):
                vals = [r[k] for r in rows if r.get(k) is not None]
                agg[k] = {"n": len(vals), "accuracy": sum(vals) / len(vals) if vals else float("nan")}
            by_class = Counter((r["class_expected"], bool(r.get("class_ok"))) for r in rows)
            out[name] = {"rows": len(rows), "accuracy": agg, "by_class": {f"{k[0]}|{k[1]}": v for k, v in by_class.items()}}
            lines += [f"## GANDR ({a.source} descriptions, {len(rows)} reports)", "",
                      "| measure | n | accuracy |", "|---|---:|---:|"]
            for k, v in agg.items():
                lines.append(f"| {k} | {v['n']} | {fmt(v['accuracy'])} |")
            lines += ["", "GANDR states no extent for the located area in its annotation, so extent "
                          "is not scored on GANDR.", ""]
        else:
            lines += [f"## {name}: hand-annotated role records are scored with "
                      "scoring.roles_vs_gold once the role-annotated sample exists.", ""]
    OUT.mkdir(parents=True, exist_ok=True)
    tag = a.out or f"roles_{a.part}_{a.source}"
    (OUT / f"{tag}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(lay.root / "scores" / f"{tag}.json", out)
    print("\n".join(lines))
    return 0


def cmd_gold(a, s) -> int:
    """Counts only: articles, gold spans by level, usage and category, the spans the dataset's
    mapping keeps (datasets.SCORING), and spans that no prediction could match exactly. Prints no
    article text and reads no system output, so it says nothing about how a system will score."""
    lay = Layout(s)
    sets = list(s["evaluation"]["held_out"])
    if a.part == "dev":
        sets = development_sets(s, sets)
    L = [f"# Gold check of the held-out parts ({a.part}), counts only", ""]
    bad = 0
    for name in sets:
        arts, split = load_part(lay, name, a.part, purpose="gold check, counts only")
        sc = ds.SCORING.get(name, ds.SCORING["test"])
        allg = [g for x in arts for g in x["gold"]]
        kept = [(x, gold_spans(x, sc)) for x in arts]
        n_kept = sum(len(g) for _, g in kept)
        off = sum(x["text"][g["start"]:g["end"]] != g["text"] for x in arts for g in x["gold"])
        empty = sum(g["end"] <= g["start"] for _, gs in kept for g in gs)
        edge = sum(x["text"][g["start"]:g["end"]] != x["text"][g["start"]:g["end"]].strip()
                   for x, gs in kept for g in gs)
        nested = sum(any(h is not g and h["start"] <= g["start"] and g["end"] <= h["end"]
                         and (h["start"], h["end"]) != (g["start"], g["end"]) for h in gs)
                     for _, gs in kept for g in gs)
        cross = sum(any(h["start"] < g["start"] < h["end"] < g["end"] for h in gs) for _, gs in kept for g in gs)
        dup = sum(len(gs) - len({(g["start"], g["end"]) for g in gs}) for _, gs in kept)
        level, usage = Counter(g["level"] for g in allg), Counter(g.get("usage") for g in allg)
        cat = Counter(g.get("category") or g.get("source_type") for g in allg)
        problems = []
        if not n_kept:
            problems.append("the mapping keeps no gold span")
        if off:
            problems.append(f"{off} spans whose offsets do not give their text")
        if empty:
            problems.append(f"{empty} empty spans")
        if sc.view in ("toponyms", "descriptions") and sc.gold_levels and not set(level) & set(sc.gold_levels):
            problems.append(f"no gold of the levels {sc.gold_levels}")
        bad += bool(problems)
        L += [f"## {name} ({a.part}: {len(arts)} articles, {sum(bool(x['gold']) for x in arts)} with gold; "
              f"split mode {split.get('mode')})", "",
              f"- gold spans: {len(allg)}; by level {dict(level)}; by usage {dict(usage)}",
              f"- by category or source type (10 most frequent): {dict(cat.most_common(10))}",
              f"- mapping: view `{sc.view}`, predictions usage `{sc.usage}`, adjectival `{sc.adjectival}`, "
              f"gold levels {sc.gold_levels}, gold usage `{sc.gold_usage}`, dropped categories "
              f"{sc.drop_categories or '-'}, partial gold `{sc.partial_gold}`",
              f"- kept by the mapping: {n_kept} of {len(allg)}",
              f"- kept spans inside another kept span: {nested}; crossing another: {cross}; duplicates: {dup}; "
              f"with white space at an edge: {edge}",
              f"- **{'; '.join(problems) if problems else 'no problem found'}**", ""]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"gold_check_{a.part}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 1 if bad else 0


def cmd_reproduce(a, s) -> int:
    lay = Layout(s)
    arts, split = load_part(lay, a.dataset, "test", purpose="reproduction")
    if split.get("mode") != "whole_test":
        print(f"note: {a.dataset} is not held out whole (mode {split.get('mode')}); the survey "
              "evaluates whole datasets, so the comparison is not like for like")
    targets = [r for r in published(s, a.dataset) if r.get("member") == a.member]
    if not targets:
        print(f"no filled survey row for member {a.member} on {a.dataset} in "
              "resources/published_scores.toml")
        return 2
    t = targets[0]
    mode = t.get("match")
    if mode not in ("strict", "relaxed", *scoring.PROTOCOLS):
        print(f"`match` of this row must be one of strict, relaxed, {', '.join(scoring.PROTOCOLS)}")
        return 2
    refs = member_as_refs(arts, member_spans(lay, [a.member], a.dataset, "test"), a.member)
    r = score_system(arts, refs, a.dataset, s, mode)
    diff = r["f1"] - float(t["value"])
    ok = abs(diff) <= 0.01 + 1e-12
    L = [f"# Reproduction check (phase 3): {a.member} on {a.dataset}", "",
         f"Re-run F1 ({mode}): {fmt(r['f1'])}{fmt_ci(r['f1_ci'])} on {r['articles']} articles · "
         f"published ({t['paper']}, {t['source']}): {100 * t['value']:.1f} · difference "
         f"{100 * diff:+.1f} points → **{'reproduced' if ok else 'NOT reproduced'}** (criterion: within "
         "one F1 point).", "",
         "This is the only planned development-time look at a held-out dataset: an off-the-shelf "
         "member, nothing tuned on it (access log, purpose = reproduction)."]
    if not ok:
        L.append("\nExplain the difference before going on (guide phase 3): labels counted as "
                 "toponyms, matching criterion, dataset version, tokenisation, model version.")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"reproduce_{a.member}_{a.dataset}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0 if ok else 1


def cmd_agreement(a, s) -> int:
    A = {r["doc_id"]: r for r in ds.read_jsonl(a.a)}
    B = {r["doc_id"]: r for r in ds.read_jsonl(a.b)}
    common = sorted(set(A) & set(B))
    ev = s["evaluation"]
    out = {"articles": len(common)}
    for level in ("toponym", "description"):
        per = [([(g["start"], g["end"]) for g in A[k]["gold"] if g["level"] == level],
                [(g["start"], g["end"]) for g in B[k]["gold"] if g["level"] == level]) for k in common]
        out[level] = {m: {k: v for k, v in scoring.score(per, m, int(ev["bootstrap_resamples"]),
                                                          int(ev["bootstrap_seed"])).items()
                          if not k.startswith("_")} for m in ("strict", "relaxed")}
    la, lb, ua, ub = [], [], [], []
    for k in common:
        ga, gb = A[k]["gold"], B[k]["gold"]
        for i, j in scoring.match([(g["start"], g["end"]) for g in ga],
                                  [(g["start"], g["end"]) for g in gb], "strict"):
            la.append(ga[i]["level"])
            lb.append(gb[j]["level"])
            if ga[i]["level"] == gb[j]["level"] == "toponym":
                ua.append(str(ga[i].get("usage")))
                ub.append(str(gb[j].get("usage")))
    out["kappa_level"] = st.cohen_kappa(la, lb)
    out["kappa_usage"] = st.cohen_kappa(ua, ub)
    print(json.dumps(out, indent=1, default=str))
    write_json(Layout(s).root / "scores" / f"{a.out or 'agreement'}.json", out)
    return 0


def _labelled_candidates(lay, model: str, part: str):
    """Stage 64's (doc, confidence, correct) rows, for the ECE in the R1 table."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("s64", Path(__file__).with_name("64_combine_locref.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.labelled_candidates(lay, model, part)


def _extractor_scores(lay, s, model: str, name: str, arts: list, part: str, entry: dict) -> tuple[dict, list]:
    """One model on one dataset part (R1.4): the table row and the strict counts per article.
    Adds the answers' statuses to ``entry``."""
    ev = s["evaluation"]
    n_boot, seed, level = int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"]), 1 - float(ev["alpha"])
    sc = ds.SCORING.get(name, ds.SCORING["test"])
    which, key = ("recall", "accuracy") if sc.partial_gold else ("f1", "f1")
    recs = read_by_doc(lay.llm(model, name, part))
    entry["articles"] += len(arts)
    for art in arts:
        r = recs.get(art["doc_id"])
        if r is None:
            entry["missing"] += 1
            continue
        entry[r["status"]] = entry.get(r["status"], 0) + 1
        entry["confidence_unavailable"] += r.get("confidence_status") == "unavailable"
    refs = llm_as_refs(arts, recs)
    strict = score_system(arts, refs, name, s, "strict")
    relaxed = score_system(arts, refs, name, s, "relaxed")
    row = {"measure": "accuracy" if sc.partial_gold else "F1",
           "strict": strict[key], "strict_ci": st.bootstrap(strict["_counts"], n_boot, seed, which, level),
           "relaxed": relaxed[key], "relaxed_ci": st.bootstrap(relaxed["_counts"], n_boot, seed, which, level)}
    return row, strict["_counts"]


def _entry() -> dict:
    return {"articles": 0, "missing": 0, "ok": 0, "invalid": 0, "truncated": 0, "failed": 0,
            "confidence_unavailable": 0}


def cmd_fewshot(a, s) -> int:
    """The extractor alone with and without the few-shot examples (a report, decision 28)."""
    ev = s["evaluation"]
    alpha, n_boot, seed = float(ev["alpha"]), int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"])
    ks = (0, tuning.FEWSHOT_K)
    lays = {k: Layout(s.with_overrides({"extractor.n_fewshot": k})) for k in ks}
    prompt = s["extractor"]["prompt"]
    now = settings.file_sha256(s.resource(prompt))
    for k in ks:                                  # both runs must have used the current prompt
        summ = lays[k].llm_summary(a.model, "dev")
        used = json.loads(summ.read_text())["provenance"]["resources_sha256"].get(prompt) if summ.exists() else None
        if used != now:
            print(f"refusing: the answers of {a.model} with k = {k} are missing or were made with another "
                  f"version of {prompt}: run 63" + (" --fewshot" if k else "") + " on the development parts first")
            return 2
    entry, rows, counts, measure = {k: _entry() for k in ks}, {k: {} for k in ks}, {k: {} for k in ks}, {}
    for name in a.datasets:
        arts, _ = load_part(lays[0], name, "dev", purpose="R3 few-shot comparison")
        measure[name] = "recall" if ds.SCORING[name].partial_gold else "f1"
        for k in ks:
            rows[k][name], counts[k][name] = _extractor_scores(lays[k], s, a.model, name, arts, "dev", entry[k])
    for k in ks:
        if entry[k]["missing"] or entry[k]["failed"]:
            print(f"refusing: k = {k}: {entry[k]['missing']} answers missing, {entry[k]['failed']} requests "
                  "failed: run 63 again (answers already there come from the cache)")
            return 2
    point = {k: sum(r["strict"] for r in rows[k].values()) / len(rows[k]) for k in ks}
    unusable = {k: entry[k]["articles"] - entry[k]["ok"] + entry[k]["confidence_unavailable"] for k in ks}
    k3, k0 = str(ks[1]), str(ks[0])
    dist = st.macro_bootstrap({str(k): counts[k] for k in ks}, measure, n_boot, seed)
    c = st.macro_compare(dist, k3, alpha, 1 - alpha, {str(k): point[k] for k in ks})[k0]     # k3 − k0
    L = [f"# Few-shot examples, extractor alone — {a.model}, dev parts", "",
         f"Strict F1 per dataset (GANDR: strict accuracy), {100 * (1 - alpha):g} % intervals. Unusable = "
         "invalid, cut off, or without confidences.", "",
         "| examples | " + " | ".join(a.datasets) + " | macro | unusable |", "|---|" + "---|" * (len(a.datasets) + 2)]
    for k in ks:
        L.append(f"| {k} | " + " | ".join(fmt(rows[k][d]["strict"]) + fmt_ci(rows[k][d]["strict_ci"])
                                          for d in a.datasets)
                 + f" | {fmt(point[k])} | {unusable[k]} of {entry[k]['articles']} |")
    L += ["", f"Difference (with − without): {fmt(c['diff'])} [{fmt(c['lo'])}, {fmt(c['hi'])}], "
              f"p = {c['p_bootstrap']:.4f}. Whether the examples are used is decision 28."]
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / (a.out or f"fewshot_{slug(a.model)}")
    Path(f"{out}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(Path(f"{out}.json"), {"scores": rows, "entry": entry, "comparison": c, "macro": point,
                                     "unusable": unusable, "provenance": s.provenance()})
    print("\n".join(L))
    print(f"wrote {out}.md")
    return 0


def cmd_select(a, s) -> int:
    """R1 of the pre-registered rules (docs/LOCREF.md): the extractor on the development parts."""
    from tornado_dataset.locref import calibration
    lay = Layout(s)
    ev = s["evaluation"]
    alpha, n_boot, seed = float(ev["alpha"]), int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"])
    level = 1 - alpha
    models, measure, counts, rows = a.models, {}, {m: {} for m in a.models}, {}
    entry = {m: _entry() for m in models}
    for name in a.datasets:
        arts, _ = load_part(lay, name, a.part, purpose="R1 extractor selection")
        sc = ds.SCORING.get(name, ds.SCORING["test"])
        measure[name] = "recall" if sc.partial_gold else "f1"
        for m in models:
            row, counts[m][name] = _extractor_scores(lay, s, m, name, arts, a.part, entry[m])
            rows.setdefault(m, {})[name] = row
    passed = [m for m in models if entry[m]["ok"] == entry[m]["articles"]
              and entry[m]["confidence_unavailable"] == 0]
    # --sensitivity: the same rules with the entry condition (R1.3) ignored; reported beside the
    # decision, never instead of it (written to its own file)
    eligible = list(models) if a.sensitivity else passed
    point = {m: sum(rows[m][d]["strict"] for d in a.datasets) / len(a.datasets) for m in models}
    no_gandr = [d for d in a.datasets if d != "gandr"]
    point_ng = {m: sum(rows[m][d]["strict"] for d in no_gandr) / max(len(no_gandr), 1) for m in models}
    tput = {}
    for m in models:
        summ = lay.llm_summary(m, a.part)
        if summ.exists():
            d = json.loads(summ.read_text())
            sel = [v for k, v in d["datasets"].items() if k in a.datasets]
            words = sum(v["words"] for v in sel)
            tput[m] = {"s_per_1000_words": 1000 * sum(v["wall_seconds"] for v in sel) / max(words, 1),
                       "cached": int(d.get("client", {}).get("cached", 0))}
    ece = {}
    for m in models:
        try:
            lab = _labelled_candidates(lay, m, a.part)
            ece[m] = {lv: calibration.ece([c for _, c, _ in v], [y for _, _, y in v],
                                          int(ev["ece_bins"]))["ece"] if v else None
                      for lv, v in lab.items()}
        except Exception as exc:                      # reported, never decisive (R1.8)
            ece[m] = {"error": str(exc)[:100]}
    decision: dict = {"rule": "R1 (docs/LOCREF.md, decided 2 Dec 2026, choice A)"
                      + ("; SENSITIVITY ANALYSIS: entry condition R1.3 ignored, not the decision"
                         if a.sensitivity else ""), "passed": passed, "eligible": eligible}
    if eligible:
        dist = st.macro_bootstrap({m: counts[m] for m in eligible}, measure, n_boot, seed)
        best = max(eligible, key=lambda m: point[m])
        comp = st.macro_compare(dist, best, alpha, level, point) if len(eligible) > 1 else {}
        tied = [best] + [m for m, c in comp.items() if not c["holm"]["reject"]]
        fast = [m for m in tied if m in tput]
        if len(tied) == 1:
            chosen, why = best, "highest macro score, every other model significantly lower"
        elif len(fast) == len(tied) and all(tput[m]["cached"] == 0 for m in tied):
            chosen = min(tied, key=lambda m: tput[m]["s_per_1000_words"])
            why = f"tied with {', '.join(x for x in tied if x != chosen)}: the fastest of the tied"
        else:
            chosen, why = None, ("tie: throughput needed from runs without cached answers for "
                                 + ", ".join(m for m in tied if m not in tput or tput[m]["cached"]))
        comp_ng = {}                                  # the same differences without GANDR: reported (R1.7)
        if len(eligible) > 1 and no_gandr and no_gandr != a.datasets:
            dist_ng = st.macro_bootstrap({m: {d: counts[m][d] for d in no_gandr} for m in eligible},
                                         {d: measure[d] for d in no_gandr}, n_boot, seed)
            comp_ng = st.macro_compare(dist_ng, best, alpha, level, point_ng)
        best_ng = max(eligible, key=lambda m: point_ng[m])
        decision.update(best=best, tied=tied, chosen=chosen, reason=why, comparisons=comp,
                        comparisons_without_gandr=comp_ng, best_without_gandr=best_ng,
                        note_without_gandr=("same" if best_ng == best else
                                            f"{best_ng} has the highest macro score; reported, the selection stands (R1.7)"))
    else:
        decision.update(chosen=None, reason="no model meets the entry condition (R1.3): diagnose first")
    L = [f"# Extractor selection (R1) — {a.part} parts"
         + (" — sensitivity analysis, NOT the decision" if a.sensitivity else ""), ""]
    if a.sensitivity:
        L += ["The entry condition (R1.3) is ignored: every model below is compared, including those "
              "that fail it. The R1 decision is the one in the file written without --sensitivity.", ""]
    L += [
         f"Datasets: {', '.join(a.datasets)}. Measure per dataset: strict F1, GANDR strict accuracy "
         f"(partial gold). Macro = unweighted mean. {int(100 * level)} % intervals by bootstrap over "
         f"articles; ties: stratified paired bootstrap, Holm at α = {alpha}.", "",
         "| model | entry | " + " | ".join(a.datasets) + " | macro | macro w/o GANDR | s / 1,000 words | ECE top. / desc. |",
         "|---|---|" + "---|" * len(a.datasets) + "---|---|---|---|"]
    for m in models:
        e = entry[m]
        ok = "pass" if m in passed else (f"fail: {e['ok']}/{e['articles']} valid, "
                                          f"{e['missing']} missing, {e['confidence_unavailable']} no conf.")
        cells = [fmt(rows[m][d]["strict"]) + fmt_ci(rows[m][d]["strict_ci"]) for d in a.datasets]
        tp_ = tput.get(m)
        tcell = "–" if not tp_ else f"{tp_['s_per_1000_words']:.1f}" + (" (cached)" if tp_["cached"] else "")
        ec = ece.get(m, {})
        ecell = " / ".join(fmt(ec.get(lv), pct=False) if not isinstance(ec.get(lv), float)
                           else f"{ec[lv]:.3f}" for lv in ("toponym", "description"))
        L.append(f"| {m} | {ok} | " + " | ".join(cells) + f" | {fmt(point[m])} | {fmt(point_ng[m])} | {tcell} | {ecell} |")
    L += ["", "Relaxed (any overlap), same measure:", "",
          "| model | " + " | ".join(a.datasets) + " | macro | macro w/o GANDR |",
          "|---|" + "---|" * (len(a.datasets) + 2)]
    relaxed = {m: {k: sum(rows[m][d]["relaxed"] for d in ds_) / max(len(ds_), 1)
                   for k, ds_ in (("macro", a.datasets), ("macro_without_gandr", no_gandr))} for m in models}
    for m in models:
        L.append(f"| {m} | " + " | ".join(fmt(rows[m][d]["relaxed"]) + fmt_ci(rows[m][d]["relaxed_ci"])
                                          for d in a.datasets)
                 + f" | {fmt(relaxed[m]['macro'])} | {fmt(relaxed[m]['macro_without_gandr'])} |")
    for key, what in (("comparisons", "strict macro, paired"),
                      ("comparisons_without_gandr", "strict macro without GANDR, paired; reported, decides nothing")):
        if not decision.get(key):
            continue
        L += ["", f"Difference to {decision['best']} ({what}):", "",
              "| model | difference | interval | p | p (Holm) | significant |", "|---|---|---|---|---|---|"]
        for m, c in decision[key].items():
            L.append(f"| {m} | {fmt(c['diff'])} | [{fmt(c['lo'])}, {fmt(c['hi'])}] | "
                     f"{c['p_bootstrap']:.4f} | {c['holm']['p_holm']:.4f} | "
                     f"{'yes' if c['holm']['reject'] else 'no'} |")
    label = "Would be chosen without the entry condition" if a.sensitivity else "Chosen"
    L += ["", f"**{label}: {decision.get('chosen') or 'none yet'}** — {decision['reason']}."]
    if "note_without_gandr" in decision:
        L.append(f"Without GANDR: {decision['note_without_gandr']}.")
    out = a.out or (f"select_{a.part}_sensitivity" if a.sensitivity else f"select_{a.part}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{out}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(OUT / f"{out}.json", {"decision": decision, "entry": entry, "scores": rows,
                                     "macro": point, "macro_without_gandr": point_ng, "relaxed": relaxed,
                                     "throughput": tput, "ece": ece, "provenance": s.provenance()})
    print("\n".join(L[-2:]))
    print(f"wrote {OUT / (out + '.md')}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("recognition")
    r.add_argument("--datasets", nargs="+", required=True)
    r.add_argument("--part", default="dev")
    r.add_argument("--systems", nargs="+", required=True)
    r.add_argument("--compare", nargs="*", default=[])
    r.add_argument("--out", default=None)
    r.add_argument("--published", action="store_true", help="add published scores (not re-run)")
    fi = sub.add_parser("final", help="the tables of the final test (stage 69)")
    fi.add_argument("--part", choices=("test", "dev"), default="test", help="dev: the rehearsal")
    go = sub.add_parser("gold", help="counts of the held-out gold and of what each mapping keeps")
    go.add_argument("--part", choices=("test", "dev"), default="test")
    rp = sub.add_parser("reproduce")
    rp.add_argument("--member", required=True)
    rp.add_argument("--dataset", required=True)
    ro = sub.add_parser("roles")
    ro.add_argument("--model", required=True)
    ro.add_argument("--source", default="gold", help="'gold' or 'pipeline-<tag>'")
    ro.add_argument("--datasets", nargs="+", default=["gandr"])
    ro.add_argument("--part", default="dev")
    ro.add_argument("--out", default=None)
    se = sub.add_parser("select", help="R1: choose the extractor on the development parts")
    se.add_argument("--models", nargs="+", required=True, help="served ids")
    se.add_argument("--datasets", nargs="+", default=["geowebnews", "harvey2017", "fgloctweet", "gandr"])
    se.add_argument("--part", default="dev")
    se.add_argument("--out", default=None)
    se.add_argument("--sensitivity", action="store_true",
                    help="ignore the entry condition (R1.3); reported beside the decision, written "
                         "to select_<part>_sensitivity, never the decision")
    fs = sub.add_parser("fewshot", help="one model's answers with and without the few-shot examples")
    fs.add_argument("--model", required=True, help="served id")
    fs.add_argument("--datasets", nargs="+", default=["geowebnews", "harvey2017", "fgloctweet", "gandr"])
    fs.add_argument("--out", default=None)
    ag = sub.add_parser("agreement")
    ag.add_argument("a", type=Path)
    ag.add_argument("b", type=Path)
    ag.add_argument("--out", default=None)
    a = p.parse_args()
    s = settings.load(a.config)
    if getattr(a, "part", None) == "test" and a.cmd != "agreement":
        print("note: scoring a test part — only on the outputs of the single frozen run (stage 69)")
    return {"recognition": cmd_recognition, "final": cmd_final, "roles": cmd_roles, "agreement": cmd_agreement,
            "reproduce": cmd_reproduce, "gold": cmd_gold, "select": cmd_select, "fewshot": cmd_fewshot}[a.cmd](a, s)


if __name__ == "__main__":
    raise SystemExit(main())
