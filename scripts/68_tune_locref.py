#!/usr/bin/env python
"""Stage 68 — tune span matching, voting and escalation on development parts (D5–D7).

Subcommands
-----------
voting      grid over the D5/D6 settings with rule voting only (no adjudicator):
            cluster overlap, boundary rule, k, τ, the LLM's weight and its
            category weight. Writes every grid point with its pooled
            development P/R/F1 (toponyms and descriptions apart), and the
            precision-recall curve over k at the best other settings. The
            choice follows R4.2 (docs/LOCREF.md): the best development score.
escalation  at fixed voting settings, development F1 against % escalated for
            nested trigger sets and dispute margins, with the model as its own
            adjudicator; the best point, kept only if it beats no adjudicator (R4.3).
stack       D6: the rule vote against logistic-regression, TabPFN-3.5 and
            TabICLv2 stacking on fixed cluster features, by article-grouped
            cross-fitting; decision rule and features in locref/stacking.py.
            A chosen stacker is fitted on all development clusters and saved.
readout     D7/D8: generated answers against the option-probability readout
            of the same model, and the two decision models against the readout
            of their base models (locref/readout.py). Tasks: ``adjudicator``
            (disputed decisions) and ``roles`` (relation class and categorical
            attributes on gold descriptions).
decision-check
            phase-1 exit: a decision model reproduces its vendor's reference
            outputs on this hardware (split across both GPUs).

Every point is scored on the same development articles; nothing here reads a
test part. ``voting``, ``stack`` and ``escalation`` (in this order, after 64 calibrate and 67)
write their choice to ``resources/tuned/``, which the next stage and stage 69 read
(locref/tuning.py); commit these files with the release. Every model is tuned without and with the
few-shot examples (``<id>+k0``, ``<id>+k3``); ``fewshot`` then decides for all models together.

    python scripts/68_tune_locref.py voting --llm-model <id>+k0
    python scripts/68_tune_locref.py stack --llm-model <id>+k0
    python scripts/68_tune_locref.py escalation --llm-model <id>+k0
    python scripts/68_tune_locref.py fewshot
    python scripts/68_tune_locref.py readout --task adjudicator --llm-model <id>
    python scripts/68_tune_locref.py readout --task roles --llm-model <id> --decision-models pplx_decider sieve
    python scripts/68_tune_locref.py decision-check --decision-model sieve --reference vendor_examples.jsonl
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset import config                                                   # noqa: E402
from tornado_dataset.locref import datasets as ds, readout as ro, scoring, settings  # noqa: E402
from tornado_dataset.locref import stacking, stats as st, tuning                      # noqa: E402
from tornado_dataset.locref.adjudicate import Adjudicator                            # noqa: E402
from tornado_dataset.locref.experiments import (DESCRIPTION_SETS, TOPONYM_SETS,  # noqa: E402
                                                 Layout, development_sets, fmt, fmt_ci, gold_spans,
                                                 load_part, read_by_doc, run_ensemble, slug,
                                                 split_version, system_refs, write_json)
from tornado_dataset.locref.llm import from_settings                                 # noqa: E402
from tornado_dataset.locref.pipeline import adjudicate, view                         # noqa: E402


GRID = {
    "align.cluster_overlap": [0.3, 0.5, 0.7, 1.0],
    "align.boundary_rule": ["llm", "majority", "longest"],
    "vote.k": [1.0, 1.5, 2.0, 2.5, 3.0, 3.5],
    "vote.tau": [0.5, 0.7, 0.8, 0.9, 0.95],
    "vote.weights.llm": [1.0, 1.5, 2.0],
    "llm_alone": [False, True],      # R4.2: the LLM alone may accept addresses, postal codes, exits
}


def grid_settings(point: dict) -> dict:
    """The settings of a grid point (``llm_alone`` becomes the LLM's category weights)."""
    ov = {k: v for k, v in point.items() if k != "llm_alone"}
    return {**ov, **tuning.category_weights(point["vote.k"], point["vote.weights.llm"],
                                            point["llm_alone"])}


def evaluate(lay, s, sets, part, llm_model, members, adjudicator=None):
    out = {}
    for level, names in (("toponym", sets[0]), ("description", sets[1])):
        counts = []
        n_dec = n_disp = 0
        for name in names:
            arts, decs, _ = run_ensemble(lay, s, name, part, llm_model, members)
            n_dec += sum(len(v) for v in decs.values())
            n_disp += sum(d.disputed for v in decs.values() for d in v)
            if adjudicator is not None:
                adjudicate(decs, {x["doc_id"]: x for x in arts}, adjudicator, s)
            refs = system_refs(decs)
            sc = ds.SCORING[name]
            for a in arts:
                g = [(q["start"], q["end"]) for q in gold_spans(a, sc)]
                p = view(refs.get(a["doc_id"], []), sc.view, sc.usage, sc.adjectival,
                 sc.whole_categories, sc.whole_if_single, sc.outside_words)
                counts.append(scoring.counts(p, g, "strict"))
        tp, fp, fn = (sum(c[i] for c in counts) for i in range(3))
        pr, rc, f1 = st.prf(tp, fp, fn)
        out[level] = {"precision": pr, "recall": rc, "f1": f1, "f2": st.fbeta(tp, fp, fn, 2.0),
                      "escalated": n_disp / max(n_dec, 1), "_counts": counts}
    return out


def without_counts(rows: list[dict]) -> list[dict]:
    """Results for the JSON report, without the per-article counts."""
    return [{k: ({m: x for m, x in v.items() if m != "_counts"} if k in ("toponym", "description")
                 else v) for k, v in r.items()} for r in rows]


def cmd_voting(a, s) -> int:
    lay = Layout(s)
    members = list(s["vote"]["members"])
    metric = "f2" if s.get("vote.operating_point_metric") == "f2" else "f1"
    sets = (a.toponym_sets, a.description_sets)
    grid = {k: v[:2] for k, v in GRID.items()} if a.quick else GRID
    keys = list(grid)
    rows = []
    n = math.prod(len(v) for v in grid.values())
    for i, values in enumerate(itertools.product(*(grid[k] for k in keys))):
        point = dict(zip(keys, values))
        res = evaluate(lay, s.with_overrides({**grid_settings(point), "adjudicator.enabled": False}),
                       sets, a.part, a.llm_model, members)
        rows.append({"settings": point, **without_counts([res])[0]})
        if i % 100 == 99:
            print(f"{i + 1} of {n} grid points", flush=True)
    defaults = {k: False if k == "llm_alone" else s.get(k) for k in keys}
    best = rows[tuning.best_point(rows, defaults, metric)]
    rows.sort(key=lambda r: tuning.score(r, metric), reverse=True)
    if not a.quick:
        print("wrote", tuning.record(a.llm_model, "voting", grid_settings(best["settings"]),
                                     {"rule": "R4.2", "point": best["settings"], "points": n,
                                      "score": tuning.score(best, metric)}))
    curve = [r for r in rows if all(r["settings"][k] == best["settings"][k] for k in keys if k != "vote.k")]
    curve.sort(key=lambda r: r["settings"]["vote.k"])
    name = f"tune_voting_{slug(a.llm_model)}_{a.part}"
    write_json(lay.root / "scores" / f"{name}.json", {"rows": rows, "pr_curve_k": curve, "chosen": best,
                                                      "provenance": s.provenance()})
    L = [f"# Voting grid (D5, D6) — {a.llm_model}, development parts", "",
         f"Chosen (R4.2): `{json.dumps(best['settings'])}`", "",
         f"{len(rows)} grid points, rule voting only, strict match, operating point by {metric.upper()} "
         "(toponym + description). Top 15:", "",
         "| overlap | boundary | k | τ | w(LLM) | LLM alone | toponym P/R/F1 | description P/R/F1 |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows[:15]:
        x = r["settings"]
        t, d = r["toponym"], r["description"]
        L.append(f"| {x['align.cluster_overlap']} | {x['align.boundary_rule']} | {x['vote.k']} | "
                 f"{x['vote.tau']} | {x['vote.weights.llm']} | {'on' if x['llm_alone'] else 'off'} | {fmt(t['precision'])}/{fmt(t['recall'])}/"
                 f"{fmt(t['f1'])} | {fmt(d['precision'])}/{fmt(d['recall'])}/{fmt(d['f1'])} |")
    L += ["", "Precision-recall over k at the best other settings (toponyms):", "",
          "| k | P | R | F1 |", "|---|---|---|---|"]
    for r in curve:
        t = r["toponym"]
        L.append(f"| {r['settings']['vote.k']} | {fmt(t['precision'])} | {fmt(t['recall'])} | {fmt(t['f1'])} |")
    out = config.OUTPUT_DIR / "locref" / f"{name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {out}; best {json.dumps(best['settings'])}")
    return 0


def cmd_escalation(a, s) -> int:
    lay = Layout(s)
    members = list(s["vote"]["members"])
    model = a.llm_model
    served = s.require("llm.adjudicator_model")                  # R2: the extractor adjudicates
    client = from_settings(s, served, lay.llm_cache(served, "adjudicate"))
    client.check_model()
    sets = (a.toponym_sets, a.description_sets)
    metric = "f2" if s.get("vote.operating_point_metric") == "f2" else "f1"
    ev = s["evaluation"]
    trigger_sets = [[], ["near_threshold"], ["near_threshold", "boundary_conflict"],
                    ["near_threshold", "boundary_conflict", "llm_only_low_confidence"],
                    ["near_threshold", "boundary_conflict", "llm_only_low_confidence", "ner_only"]]
    rows = []
    points = [([], a.margins[0])] + [(t, m) for t in trigger_sets[1:] for m in a.margins]
    for trig, margin in points:
        ov = {"adjudicator.triggers": trig, "vote.dispute_margin": margin,
              "adjudicator.enabled": bool(trig)}
        s2 = s.with_overrides(ov)
        res = evaluate(lay, s2, sets, a.part, a.llm_model, members,
                       Adjudicator(s2, client) if trig else None)
        rows.append({"settings": ov, **res})
        print(f"triggers {', '.join(trig) or 'none'}, margin {margin}: toponym F1 {fmt(res['toponym']['f1'])}, "
              f"description F1 {fmt(res['description']['f1'])}", flush=True)
    defaults = {k: s.get(k) for k in rows[0]["settings"]}
    best = tuning.best_point(rows, defaults, metric)
    test = tuning.keep_component([{x: r[x]["_counts"] for x in ("toponym", "description")} for r in rows],
                                 best, float(ev["alpha"]), int(ev["bootstrap_resamples"]),
                                 int(ev["bootstrap_seed"]))
    chosen = rows[best]["settings"] if test["use"] else {"adjudicator.enabled": False}
    print("wrote", tuning.record(model, "escalation", chosen,
                                 {"rule": "R4.3", "best_point": rows[best]["settings"], **test}))
    name = f"tune_escalation_{slug(model)}_{a.part}"
    write_json(lay.root / "scores" / f"{name}.json", {"rows": without_counts(rows), "best": best,
                                                      "test": test, "provenance": s.provenance(),
                                                      "final": {x: rows[best if test["use"] else 0][x]["_counts"]
                                                                for x in ("toponym", "description")}})
    L = [f"# Escalation (D7) — {model}, development F1 against % escalated", "",
         f"Best point: `{json.dumps(rows[best]['settings'])}`; mean F1 of both levels against no "
         f"adjudicator {100 * test['diff']:+.1f} points, p (Holm) = {test['p_holm']:.4f} → "
         f"**{'adjudicator used' if test['use'] else 'no adjudicator'}** (R4.3).", "",
         "| triggers | margin | % escalated (toponyms) | toponym F1 | description F1 |", "|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: r["toponym"]["escalated"]):
        x = r["settings"]
        L.append(f"| {', '.join(x['adjudicator.triggers']) or 'none (rules only)'} | {x['vote.dispute_margin']} | "
                 f"{fmt(r['toponym']['escalated'])} | {fmt(r['toponym']['f1'])} | {fmt(r['description']['f1'])} |")
    out = config.OUTPUT_DIR / "locref" / f"{name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


# ── D6 stacking ────────────────────────────────────────────────────────────
def _recheck_descriptions(decs, tau: float) -> None:
    for d in decs:
        if d.kind == "description":
            d.accepted = (any(decs[i].accepted for i in d.nested)
                          or (d.calibrated is not None and d.calibrated >= tau))


def _counts(arts, decs, name, mode="strict"):
    sc = ds.SCORING[name]
    refs = system_refs(decs)
    out = []
    for x in arts:
        g = [(q["start"], q["end"]) for q in gold_spans(x, sc)]
        p = view(refs.get(x["doc_id"], []), sc.view, sc.usage, sc.adjectival,
                 sc.whole_categories, sc.whole_if_single, sc.outside_words)
        out.append(scoring.counts(p, g, mode))
    return out


def cmd_stack(a, s) -> int:
    lay = Layout(s)
    members = list(s["vote"]["members"])
    sources = members + ["llm"]
    cfg = s["stacking"]
    k_folds, seed = int(cfg["folds"]), int(cfg["seed"])
    ev = s["evaluation"]
    s0 = s.with_overrides({"adjudicator.enabled": False, "vote.method": "rule"})
    tau = float(s0["vote"]["tau"])
    data = {}                                   # name → (arts, decisions)
    rows, n_gold = [], {}
    for name in a.toponym_sets:
        arts, decs, _ = run_ensemble(lay, s0, name, a.part, a.llm_model, members)
        data[name] = (arts, decs)
        sc = ds.SCORING[name]
        for x in arts:
            key = f"{name}|{x['doc_id']}"
            gold = {(q["start"], q["end"]) for q in gold_spans(x, sc)}
            n_gold[key] = len(gold)
            for d in decs[x["doc_id"]]:
                if d.kind == "toponym":
                    rows.append((key, stacking.features(d, sources), int((d.start, d.end) in gold)))
    if not rows:
        print("no toponym clusters on the development parts")
        return 1
    base = {m: [c for name, (arts, decs) in data.items() for c in _counts(arts, decs, name, m)]
            for m in ("strict", "relaxed")}
    res = {"rule": {"counts": base}}
    for kind in cfg["models"]:
        acc = stacking.cross_fit(kind, rows, n_gold, k_folds, seed)
        if acc is None:
            res[kind] = {"unavailable": f"package for {kind} not installed"}
            continue
        cnt = {"strict": [], "relaxed": []}
        for name, (arts, decs) in data.items():
            new = {}
            for x in arts:
                thr, probs = acc.get(f"{name}|{x['doc_id']}", (0.5, []))
                probs = iter(probs)
                dd = [stacking_copy(d) for d in decs[x["doc_id"]]]
                for d in dd:
                    if d.kind == "toponym":
                        d.accepted = next(probs) >= thr
                _recheck_descriptions(dd, tau)
                new[x["doc_id"]] = dd
            for m in cnt:
                cnt[m] += _counts(arts, new, name, m)
        res[kind] = {"counts": cnt, "held_out": acc}
    n_boot, bseed = int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"])
    for kind, r in res.items():
        if "counts" not in r:
            continue
        for m in ("strict", "relaxed"):
            c = r["counts"][m]
            tp, fp, fn = (sum(x[i] for x in c) for i in range(3))
            r[m] = dict(zip(("precision", "recall", "f1"), st.prf(tp, fp, fn)))
            r[m]["f1_ci"] = st.bootstrap(c, n_boot, bseed, "f1")
            if kind != "rule":
                r[m]["vs_rule"] = st.paired_bootstrap(c, base[m], n_boot, bseed, "f1")
    wins = [k for k in ("logreg", "tabpfn", "tabicl")
            if "strict" in res.get(k, {}) and res[k]["strict"]["vs_rule"]["lo"] > 0]
    # Simplest winner first (logreg < TabICLv2 < TabPFN-3.5, whose licence also
    # restricts use); a more complex winner replaces it only if it beats it by the
    # same criterion (95% paired-bootstrap interval of ΔF1 above zero).
    choice = "rule"
    for kind in ("logreg", "tabicl", "tabpfn"):
        if kind not in wins:
            continue
        if choice == "rule":
            choice = kind
            continue
        d = st.paired_bootstrap(res[kind]["counts"]["strict"], res[choice]["counts"]["strict"],
                                n_boot, bseed, "f1")
        res[f"{kind}_vs_{choice}"] = d
        if d["lo"] > 0:
            choice = kind
    L = [f"# D6 — {a.llm_model}: rule vote against stacking (development parts, cross-fitted)", "",
         f"{len(rows)} toponym clusters from {len(n_gold)} articles ({', '.join(a.toponym_sets)}); "
         f"{k_folds} article-grouped folds, seed {seed}; features fixed in advance "
         "(locref/stacking.py). A stacker beats the rule vote when the 95% paired-bootstrap "
         "interval of ΔF1 (strict) lies above zero.", "",
         "| system | strict P/R/F1 | strict F1 95% CI | ΔF1 vs rule [95% CI] | relaxed F1 |",
         "|---|---|---|---|---|"]
    for kind, r in res.items():
        if "_vs_" in kind:
            continue
        if "strict" not in r:
            L.append(f"| {kind} | {r.get('unavailable')} | | | |")
            continue
        x = r["strict"]
        d = x.get("vs_rule")
        L.append(f"| {kind} | {fmt(x['precision'])}/{fmt(x['recall'])}/{fmt(x['f1'])} | "
                 f"{fmt_ci(x['f1_ci'])} | " + (f"{100 * d['diff']:+.1f} [{100 * d['lo']:+.1f}, "
                 f"{100 * d['hi']:+.1f}]" if d else "–") + f" | {fmt(r['relaxed']['f1'])} |")
    missing = [k for k in cfg["models"] if "unavailable" in res.get(k, {})]
    L += ["", (f"**Incomplete — not a D6 decision:** {', '.join(missing)} did not run (install the "
               "pinned packages, stacking.*_version). " if missing else "")
          + f"Decision by the pre-registered rule{' on the models that ran' if missing else ''}: **{choice}**"
          + (" (TabPFN-3.5: research use only — state its licence if it is used)" if choice == "tabpfn" else ""),
          ""]
    if not missing:
        chosen = {"vote.method": "rule", "vote.stacker": ""}
        if choice != "rule":
            state = stacking.fit_final(choice, rows, sum(n_gold.values()), seed, sources)
            path = lay.root / f"stacker_{slug(a.llm_model)}_{choice}.json"
            stacking.save(path, state)
            others = []
            for name in a.description_sets:
                _, decs, _ = run_ensemble(lay, s0, name, a.part, a.llm_model, members)
                others += [(f"{name}|{doc}", stacking.features(d, sources))
                           for doc, dd in decs.items() for d in dd if d.kind == "toponym"]
            stacking.save_dev(path, state, rows, res[choice]["held_out"], others)
            chosen = {"vote.method": "stack", "vote.stacker": path.name}
            L.append(f"Saved `{path.name}` (threshold {state['threshold']:.3f}).")
        L.append(f"Recorded in `{tuning.record(a.llm_model, 'stack', chosen, {'rule': 'D6', 'choice': choice}).name}`.")
    name = f"stack_{slug(a.llm_model)}_{a.part}"
    write_json(lay.root / "scores" / f"{name}.json",
               {k: {m: v for m, v in r.items() if m not in ("counts", "held_out")} for k, r in res.items()}
               | {"choice": choice, "complete": not missing, "provenance": s.provenance()})
    out = config.OUTPUT_DIR / "locref" / f"{name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


def stacking_copy(d):
    from tornado_dataset.locref.vote import Decision
    return Decision.from_dict(d.as_dict())


# ── D7/D8 readouts and decision models ─────────────────────────────────────
def _overlaps(span, gold):
    return any(span[0] < g[1] and g[0] < span[1] for g in gold)


def _adjudicator_items(lay, s, a):
    members = list(s["vote"]["members"])
    rows = []
    for name in list(a.toponym_sets) + list(a.description_sets):
        arts, decs, _ = run_ensemble(lay, s, name, a.part, a.llm_model, members)
        sc = ds.SCORING[name]
        for x in arts:
            gold = [(q["start"], q["end"]) for q in gold_spans(x, sc)]
            for d in decs[x["doc_id"]]:
                if d.disputed:
                    rows.append((x, d, _overlaps((d.start, d.end), gold)))
    return rows


def _role_rows(lay, s, a):
    rows, generative, self_flag = [], {}, {}
    model = a.llm_model
    for name in a.role_sets:
        arts, _ = load_part(lay, name, a.part)
        path = lay.roles(model, "gold", name, a.part)
        recs = {}
        if path.exists():
            for r in ds.read_jsonl(path):
                recs[(r["doc_id"], r["description_id"])] = r
        for x in arts:
            for g in x["gold"]:
                if g["level"] != "description":
                    continue
                if name == "gandr":
                    rel = g["attrs"]["relation"]
                    gold = {"class_expected": "BETWEEN" if rel == "between" else
                            "NEAR" if rel == "near" else "OFFSET_HEADING"}
                else:
                    gold = g.get("attrs", {}).get("roles")
                    if not gold:
                        continue
                rows.append((x, {"start": g["start"], "end": g["end"], "text": g["text"]}, gold))
                pred = recs.get((x["doc_id"], g["id"]))
                key = f"{x['doc_id']}|{g['start']}-{g['end']}"
                rels = (pred or {}).get("relations") or []
                generative[key + "|relation"] = rels[0]["class"] if rels else None
                self_flag[key + "|relation"] = rels[0].get("ambiguous") if rels else None
                els = {e["id"]: e for e in (pred or {}).get("elements", []) or []}
                for el in (gold.get("elements") or []):
                    pe = els.get(el["id"])          # ids are matched only when the spans agree
                    for attr in ro.ATTRIBUTES:
                        if attr in el and pe is not None and tuple(pe.get("span") or ()) == tuple(el.get("span") or ()):
                            generative[f"{key}|{el['id']}|{attr}"] = pe.get(attr)
    return rows, generative, self_flag


def cmd_readout(a, s) -> int:
    lay = Layout(s)
    bins = int(s["evaluation"]["ece_bins"])
    if a.task == "adjudicator":
        s = s.with_overrides({"adjudicator.enabled": True})
        rows = _adjudicator_items(lay, s, a)
        model = a.model or s.require("llm.adjudicator_model")
        gen_client = from_settings(s, model, lay.llm_cache(model, "adjudicate"))
        gen_client.check_model()
        Adjudicator(s, gen_client).run([(x, d) for x, d, _ in rows])
        items = ro.adjudicator_items(s, rows)
        generative = {it.id: ("accept" if d.accepted else "reject") if d.decided_by == "adjudicator"
                      else None for it, (_, d, _) in zip(items, rows)}
        self_flag = {}
    else:
        model = a.model or s.require("llm.extractor_model")
        rows, generative, self_flag = _role_rows(lay, s, a)
        schema = json.loads(s.resource(s["roles"]["schema"]).read_text())
        items = ro.role_items(s, rows, schema)
    if not items:
        print("no items: nothing disputed / no gold descriptions on these parts")
        return 1
    tasks = sorted({it.task for it in items})
    systems = {}
    systems[f"{model} — generated"] = {t: ro.generative_metrics([i for i in items if i.task == t], generative)
                                       for t in tasks}
    backends = [(f"{model} — readout", "llm", model)]
    for dm in a.decision_models or []:
        cfg = s[f"decision_models"][dm]
        backends.append((f"{cfg['name']} — decision model", "decision", dm))
        backends.append((f"{cfg['backbone']} (base of {cfg['name']}) — readout", "llm",
                         s.require(f"decision_models.{dm}.base_model")))
    readouts = {}
    for label, kind, ident in backends:
        if kind == "llm":
            c = from_settings(s, ident, lay.llm_cache(ident, f"readout_{a.task}"))
            c.check_model()
            fwd, rev = ro.ask_llm(c, items, False), ro.ask_llm(c, items, True)
        else:
            dm = ro.DecisionModel(ident, s.require(f"decision_models.{ident}.command"))
            fwd, rev = dm.ask(items, False), dm.ask(items, True)
        readouts[label] = fwd
        systems[label] = {t: ro.metrics([i for i in items if i.task == t], fwd, rev, bins)
                          for t in tasks}
    amb = ({lab: ro.ambiguity(items, fwd, self_flag) for lab, fwd in readouts.items()}
           if a.task == "roles" else {})
    write_json(lay.root / "scores" / f"readout_{a.task}_{a.part}.json",
               {"systems": systems, "ambiguity": amb, "provenance": s.provenance()})
    L = [f"# Readout comparison — {a.task} ({a.part})", "",
         "Same items for every system. Readout = next-token probabilities over option letters "
         "(no generation, no constraint); each item is asked with the options in schema order and "
         "reversed. ECE on the top option's probability. Robustness check, not a contribution "
         "(guide §8).", ""]
    for t in tasks:
        L += [f"## {t}", "", "| system | items | accuracy | macro-F1 | ECE | flips on reorder | "
              "mass on letters | s / item |", "|---|---:|---|---|---|---|---|---|"]
        for label, m in systems.items():
            x = m[t]
            e = x.get("ece")
            L.append(f"| {label} | {x['items']} | {fmt(x['accuracy'])} | {fmt(x['macro_f1'])} | "
                     f"{fmt(e['ece']) if e else '–'} | {fmt(x.get('reorder_flip_share'))} | "
                     f"{fmt(x.get('mean_mass'))} | "
                     + (f"{x['seconds_per_item']:.3g}" if x.get("seconds_per_item") else "–") + " |")
        L.append("")
    if amb:
        L += ["## Ambiguity (D8): does a small top-2 gap predict the annotated flag better than the "
              "model's own flag?", "", "| system | relations | ambiguous | AUROC small gap | "
              "AUROC own flag |", "|---|---:|---:|---|---|"]
        for label, x in amb.items():
            L.append(f"| {label} | {x['items']} | {x['ambiguous']} | {fmt(x['auroc_small_gap'], False)} | "
                     f"{fmt(x['auroc_self_flag'], False)} |")
    if any("gemma" in lab.lower() for lab in systems) and "gandr" in getattr(a, "role_sets", []):
        L += ["", "Gemma-family results on GANDR may be inflated (GANDR was written by Gemma 3 27B)."]
    out = config.OUTPUT_DIR / "locref" / f"readout_{a.task}_{a.part}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


def cmd_decision_check(a, s) -> int:
    dm = ro.DecisionModel(a.decision_model, s.require(f"decision_models.{a.decision_model}.command"))
    res = ro.check_reference(dm, Path(a.reference), float(s["readout"]["reference_tolerance"]))
    print(json.dumps(res, indent=1))
    if not res["ok"]:
        print("NOT reproduced on this hardware: run this model on one 80–96 GB GPU (guide §7) "
              "and report those runs separately")
    return 0 if res["ok"] else 1


def cmd_ready(a, s) -> int:
    """Can all stages run unattended? Everything that is missing, at once."""
    from importlib.metadata import PackageNotFoundError, version
    import numpy as np
    lay, gaps = Layout(s), []
    for m in a.models:
        for v, how in zip(tuning.versions(m), ("--part dev", "--fewshot")):
            gaps += [f"{m}: no answers for {d} (docker/locref/screen_all.sh {how} {m})"
                     for d in a.datasets if not lay.llm(v, d, "dev").exists()]
    for m in s.member_names():
        for d in a.datasets:
            if not lay.member(m, d, "dev").exists():
                gaps.append(f"{m}: no output for {d} (62 --members {m} --datasets {d} --part dev)")
    for kind in (k for k in s["stacking"]["models"] if k != "logreg"):
        want = s["stacking"][f"{kind}_version"]
        try:
            have = version(kind)
        except PackageNotFoundError:
            have = "not installed"
        if have != want:
            gaps.append(f"{kind}: {have}, needed {want} (.venv/bin/python -m pip install {kind}=={want})")
            continue
        try:                                             # also downloads the weights on first use
            X = np.random.default_rng(0).normal(size=(60, 4))
            stacking.make(kind, 0).fit(X, (X[:, 0] > 0).astype(int)).predict_proba(X[:2])
        except Exception as exc:
            gaps.append(f"{kind}: does not run: {type(exc).__name__}: {str(exc)[:300]}")
    print("\n".join(f"missing — {g}" for g in gaps) or "ready: every model can be tuned")
    return 2 if gaps else 0


def cmd_fewshot(a, s) -> int:
    """Decision 28: one choice for all models, with or without the few-shot examples."""
    lay, ev, models = Layout(s), s["evaluation"], list(s["llm"]["pipeline_models"])
    gaps = [f"{v}: {', '.join(tuning.missing(v))}" for m in models for v in tuning.versions(m) if tuning.missing(v)]
    if gaps:
        print("no joint few-shot decision yet; not finished:\n  " + "\n  ".join(gaps))
        return 2
    ks = (0, tuning.FEWSHOT_K)
    counts = {m: {} for m in models}
    unusable = dict.fromkeys(ks, 0)
    for m in models:
        for k, v in zip(ks, tuning.versions(m)):
            p = lay.root / "scores" / f"tune_escalation_{slug(v)}_dev.json"
            counts[m][k] = {x: [tuple(c) for c in cs] for x, cs in json.loads(p.read_text())["final"].items()}
            for d in a.datasets:
                recs = read_by_doc(lay.llm(v, d, "dev"))
                for art in load_part(lay, d, "dev", purpose="joint few-shot decision")[0]:
                    r = recs.get(art["doc_id"])
                    unusable[k] += r is None or r["status"] != "ok" or r.get("confidence_status") == "unavailable"
    level = 1 - float(ev["alpha"])
    res = tuning.joint_fewshot(counts, unusable, level, int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"]))
    write_json(tuning.fewshot_path(), {"rule": "decision 28", **res})
    L = ["# Few-shot examples: one decision for all models (decision 28)", "",
         "Tuned systems on the development parts; the score is the mean of strict toponym F1 and strict "
         "description F1. The decision is the higher average; intervals and p-values are only reported.", "",
         f"| model | without | with examples | difference [{100 * level:g} %] | p |", "|---|---|---|---|---|"]
    for m, x in res["test"].items():
        pt, b = res["scores"].get(m, res["mean"]), "**" if m == "mean" else ""
        L.append(f"| {b}{'average' if b else m}{b} | {fmt(pt[0])} | {fmt(pt[ks[1]])} | {100 * x['diff']:+.1f} "
                 f"[{100 * x['lo']:+.1f}, {100 * x['hi']:+.1f}] | {x['p']:.4f} |")
    L += ["", f"Unusable answers, all models: {unusable[0]} without, {unusable[ks[1]]} with examples.", "",
          f"**Decision: {'all models use the examples' if res['k'] else 'no model uses the examples'}.**"]
    out = config.OUTPUT_DIR / "locref" / "fewshot_decision.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"wrote {out} and {tuning.fewshot_path()}")
    return 0


def adjudicator_answers(s, model: str, point: dict) -> dict[str, int]:
    """The adjudicator's answers at an escalation point, replayed from the stored ones. An unusable
    answer (missing, cut off or invalid) leaves the vote's decision in place, so F1 does not show it."""
    s2 = tuning.apply(s, model, "escalation").with_overrides(point)
    lay, served = Layout(s2), s2.require("llm.adjudicator_model")
    client = from_settings(s2, served, lay.llm_cache(served, "adjudicate"))
    client.attempts = 0
    n = {"escalated": 0, "changed": 0, "fallback": 0}
    for name in development_sets(s, TOPONYM_SETS) + development_sets(s, DESCRIPTION_SETS):
        arts, decs, _ = run_ensemble(lay, s2, name, "dev", model, list(s2["vote"]["members"]))
        res = adjudicate(decs, {x["doc_id"]: x for x in arts}, Adjudicator(s2, client), s2)
        for r in res.values():
            n = {k: v + r.get(k, 0) for k, v in n.items()}
    return {**n, "missing": client.stats["failed"]}


def cmd_summary(a, s) -> int:
    """What every stage chose, one row per model and version, and how the adjudicator answered."""
    L = ["# Tuned settings per model (R4)", "",
         "| model | few-shot examples | NER members | voting | vote or stacker | adjudicator | "
         "decisions it was asked | changed | unusable answers (of these never received) |",
         "|---|---|---|---|---|---|---|---|---|"]
    for m in (v for x in a.models for v in tuning.versions(x)):
        done = tuning.stages(m)
        served, k = split_version(m)

        def cell(stage, f):
            return f(done[stage]["settings"], done[stage]["why"]) if stage in done else "not run"
        point = done["escalation"]["why"]["best_point"] if "escalation" in done else {}
        n = adjudicator_answers(s, m, point) if point.get("adjudicator.enabled") else None
        L.append(f"| {served} | {k} | " + " | ".join([
            cell("members", lambda c, w: ", ".join(c["vote.members"]) or "none (LLM alone)"),
            cell("voting", lambda c, w: ", ".join(f"{k.split('.')[-1]} {v}" for k, v in w["point"].items())),
            cell("stack", lambda c, w: "rule vote" if w["choice"] == "rule" else w["choice"]),
            cell("escalation", lambda c, w: f"{'yes' if w['use'] else 'no'} ({100 * w['diff']:+.1f}, "
                                            f"p = {w['p_holm']:.4f})"),
            *([str(n["escalated"]), str(n["changed"]), f"{n['fallback']} ({n['missing']})"] if n else ["–"] * 3)
            ]) + " |")
    L += ["", "The last three columns are at the adjudicator's best setting, also where it is not used."]
    out = config.OUTPUT_DIR / "locref" / "tuning_summary.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"wrote {out}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("voting", "escalation", "stack", "readout"):
        q = sub.add_parser(name)
        q.add_argument("--llm-model", required=True)
        q.add_argument("--part", default="dev")
        q.add_argument("--toponym-sets", nargs="+", default=None,
                       help="default: toponym datasets with a development part (Q8)")
        q.add_argument("--description-sets", nargs="+", default=None)
        if name == "voting":
            q.add_argument("--quick", action="store_true", help="two values per setting (smoke test)")
        if name == "escalation":
            q.add_argument("--margins", nargs="+", type=float, default=[0.5, 1.0, 1.5])
        if name == "readout":
            q.add_argument("--task", choices=("adjudicator", "roles"), required=True)
            q.add_argument("--model", default=None,
                           help="model read out (default: adjudicator or extractor model)")
            q.add_argument("--decision-models", nargs="+", default=None,
                           help="keys of [decision_models.*] to add, each with its base model")
            q.add_argument("--role-sets", nargs="+", default=["gandr"],
                           help="datasets with gold descriptions (GANDR, the role-annotated sample)")
    q = sub.add_parser("ready")
    q.add_argument("--models", nargs="+", required=True)
    q.add_argument("--datasets", nargs="+", default=["geowebnews", "harvey2017", "fgloctweet", "gandr"])
    q.set_defaults(part="dev")
    q = sub.add_parser("fewshot")
    q.add_argument("--datasets", nargs="+", default=["geowebnews", "harvey2017", "fgloctweet", "gandr"])
    q.set_defaults(part="dev")
    q = sub.add_parser("summary")
    q.add_argument("--models", nargs="+", required=True)
    q.set_defaults(part="dev")
    q = sub.add_parser("decision-check")
    q.add_argument("--decision-model", required=True)
    q.add_argument("--reference", required=True, help="vendor reference JSONL (locref/readout.py)")
    q.add_argument("--part", default="dev")
    a = p.parse_args()
    s = settings.load(a.config)
    if hasattr(a, "toponym_sets"):
        a.toponym_sets = a.toponym_sets or development_sets(s, TOPONYM_SETS)
        a.description_sets = a.description_sets or development_sets(s, DESCRIPTION_SETS)
    if a.part == "test":
        print("refusing: tuning never reads a test part")
        return 2
    if hasattr(a, "llm_model"):
        before = a.cmd if a.cmd in tuning.STAGES else None       # readout: after all stages
        gaps = tuning.missing(a.llm_model, before)
        if gaps:
            print(f"refusing: {a.llm_model} has not been through {', '.join(gaps)} "
                  f"(order: {' → '.join(tuning.STAGES)})")
            return 2
        a.llm_model = tuning.version(a.llm_model)
        s = tuning.apply(s, a.llm_model, before)
    return {"voting": cmd_voting, "escalation": cmd_escalation, "stack": cmd_stack,
            "readout": cmd_readout, "decision-check": cmd_decision_check,
            "ready": cmd_ready, "fewshot": cmd_fewshot, "summary": cmd_summary}[a.cmd](a, s)


if __name__ == "__main__":
    raise SystemExit(main())
