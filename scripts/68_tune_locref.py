#!/usr/bin/env python
"""Stage 68 — the adjudicator, and the comparisons with stackers and readouts (D6–D8), on
development parts.

Subcommands
-----------
escalation  one served model as its own adjudicator (R2) for names only the NER members found,
            names only the LLM found, or both, and without it. Stores the counts.
adjudicator one decision for all models from the stored counts: the best of these, if it is
            significantly better than no adjudicator (R4.3, decision 29); kept in config.toml.
steps       what each step of the pipeline adds, for every model (the paper's table).
stack       D6: the vote against logistic-regression, TabPFN-3.5 and TabICLv2 stacking, by
            article-grouped cross-fitting (locref/stacking.py). A report; the pipeline votes.
readout     D7/D8: generated answers against the option-probability readout
            of the same model, and the two decision models against the readout
            of their base models (locref/readout.py). Tasks: ``adjudicator``
            (disputed decisions) and ``roles`` (relation class and categorical
            attributes on gold descriptions).
decision-check
            phase-1 exit: a decision model reproduces its vendor's reference
            outputs on this hardware (split across both GPUs).

Everything is scored on the same development articles; nothing here reads a test part.

    python scripts/68_tune_locref.py escalation --llm-model <id>
    python scripts/68_tune_locref.py adjudicator
    python scripts/68_tune_locref.py steps
    python scripts/68_tune_locref.py stack --llm-model <id>
    python scripts/68_tune_locref.py readout --task adjudicator --llm-model <id>
    python scripts/68_tune_locref.py decision-check --decision-model sieve --reference vendor_examples.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset import config                                                   # noqa: E402
from tornado_dataset.locref import datasets as ds, readout as ro, scoring, settings  # noqa: E402
from tornado_dataset.locref import stacking, stats as st, tuning                      # noqa: E402
from tornado_dataset.locref.adjudicate import Adjudicator                            # noqa: E402
from tornado_dataset.locref.experiments import (DESCRIPTION_SETS, TOPONYM_SETS,  # noqa: E402
                                                 Layout, development_sets, fmt, fmt_ci, gold_spans,
                                                 load_part, run_ensemble, slug,
                                                 system_refs, write_json)
from tornado_dataset.locref.llm import from_settings                                 # noqa: E402
from tornado_dataset.locref.pipeline import scored_spans  # noqa: E402


# Who found the name: checks what the LLM missed, what only the LLM found, or both.
TRIGGERS = {"no adjudicator": [], "only NER members": ["ner_only"], "only the LLM": ["llm_only_low_confidence"],
            "either": ["ner_only", "llm_only_low_confidence"]}


def escalation_path(lay: Layout, model: str) -> Path:
    return lay.root / "scores" / f"escalation_{slug(tuning.version(model))}_dev.json"


def cmd_escalation(a, s) -> int:
    lay, served = Layout(s), s.require("llm.adjudicator_model")          # R2: the extractor adjudicates
    client = from_settings(s, served, lay.llm_cache(served, "adjudicate"))
    client.check_model()
    out = {}
    for name, trig in TRIGGERS.items():
        s2 = s.with_overrides({"adjudicator.triggers": trig, "adjudicator.enabled": bool(trig)})
        counts, share = tuning.development_counts(s2, a.llm_model, list(s["vote"]["members"]),
                                                  Adjudicator(s2, client) if trig else None)
        out[name] = {"counts": counts, "escalated": share}
        print(f"{name}: score {fmt(tuning.score(counts))}, {fmt(share)} % escalated", flush=True)
    write_json(escalation_path(lay, a.llm_model), {"options": out, "failed_requests": client.stats["failed"],
                                                   "provenance": s.provenance()})
    print(f"wrote {escalation_path(lay, a.llm_model)}")
    return 0


def cmd_adjudicator(a, s) -> int:
    """One decision for all models (decision 29)."""
    lay, models = Layout(s), list(s["llm"]["pipeline_models"])
    gaps = [m for m in models if not escalation_path(lay, m).exists()]
    if gaps:
        print(f"no decision yet; 68 escalation has not run for {', '.join(gaps)}")
        return 2
    stored = {m: json.loads(escalation_path(lay, m).read_text()) for m in models}
    res = tuning.joint({o: {m: stored[m]["options"][o]["counts"] for m in models} for o in TRIGGERS}, s["evaluation"])
    L = ["# Adjudicator, one decision for all models (D7, R4.3) — development parts", "",
         "Each model checks its own disputed names again. Score = mean of strict toponym F1 and strict description F1.",
         "", "| checked by the adjudicator | " + " | ".join(m.removeprefix("locref-") for m in models)
         + " | average | difference [99 %] | p (Holm) | share checked |", "|---|" + "---|" * (len(models) + 4)]
    for o in TRIGGERS:
        t, x = res["test"].get(o), [stored[m]["options"][o] for m in models]
        L.append(f"| {o} | " + " | ".join(fmt(tuning.score(y["counts"])) for y in x) + f" | {fmt(res['mean'][o])} | "
                 + (f"{100 * t['diff']:+.1f} [{100 * t['lo']:+.1f}, {100 * t['hi']:+.1f}] | {t['p_holm']:.4f}" if t else "– | –")
                 + f" | {fmt(sum(y['escalated'] for y in x) / len(x))} % |")
    use = TRIGGERS[res["chosen"]]
    L += ["", f"Requests that never got an answer: {sum(v['failed_requests'] for v in stored.values())}.", "",
          f"**Decision: {res['chosen']}.** In config.toml, [adjudicator]: enabled = {str(bool(use)).lower()}"
          + (f", triggers = {json.dumps(use)}" if use else "")]
    out = config.OUTPUT_DIR / "locref" / "adjudicator_decision.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


# ── what each step adds ────────────────────────────────────────────────────
CLEAN_UP = {"names trimmed": "align.trim_names", "no organisations": "align.drop_organisations",
            "repeated names": "align.repeat_names"}


def cmd_steps(a, s) -> int:
    """The pipeline built up step by step: every row has everything above it."""
    models, off = list(s["llm"]["pipeline_models"]), dict.fromkeys(CLEAN_UP.values(), False)
    rows = [("LLM alone", 0, dict(off), []), ("+ three examples", tuning.FEWSHOT_K, dict(off), [])]
    for name, key in CLEAN_UP.items():
        del off[key]
        rows.append((f"+ {name}", tuning.FEWSHOT_K, dict(off), []))
    rows.append(("+ NER members", tuning.FEWSHOT_K, {}, list(s["vote"]["members"])))
    counts = {n: {m: tuning.development_counts(tuning.apply(s.with_overrides(o), f"{m}+k{k}"), f"{m}+k{k}", ner)[0]
                  for m in models} for n, k, o, ner in rows}
    ev, names = s["evaluation"], [r[0] for r in rows]
    dist = st.macro_bootstrap({f"{n}|{m}": c for n in names for m, c in counts[n].items()},
                              dict.fromkeys(tuning.LEVELS, "f1"), int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"]))
    diff = {y: sum(dist[f"{y}|{m}"] - dist[f"{x}|{m}"] for m in models) / len(models) for x, y in zip(names, names[1:])}
    holm, q = st.holm({n: st.bootstrap_p(d) for n, d in diff.items()}, float(ev["alpha"])), 50 * float(ev["alpha"])
    short, mean = [m.removeprefix("locref-") for m in models], lambda n: sum(map(tuning.score, counts[n].values())) / len(models)
    L = ["# What each step of the pipeline adds — development parts", "",
         f"Strict F1. Score = mean of toponym F1 and description F1. {short[0]}: toponym F1 and description F1 as well.", "",
         f"| step | {short[0]}, toponyms | {short[0]}, descriptions | score: " + " | ".join(short)
         + " | average | difference [99 %] | p (Holm) |", "|---|" + "---|" * (len(models) + 5)]
    for i, n in enumerate(names):
        c = counts[n][models[0]]
        L.append(f"| {n} | " + " | ".join(fmt(x) for x in [*(tuning.f1(c[v]) for v in tuning.LEVELS),
                                                         *map(tuning.score, counts[n].values()), mean(n)])
                 + (f" | {100 * (mean(n) - mean(names[i - 1])):+.1f} [{100 * np.percentile(diff[n], q):+.1f}, "
                    f"{100 * np.percentile(diff[n], 100 - q):+.1f}] | {holm[n]['p_holm']:.4f} |" if i else " | – | – |"))
    out = config.OUTPUT_DIR / "locref" / "pipeline_steps_dev.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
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
        p = scored_spans(refs.get(x["doc_id"], []), sc, x["text"])
        out.append(scoring.counts(p, g, mode))
    return out


def cmd_stack(a, s) -> int:
    lay = Layout(s)
    members = list(s["vote"]["members"])
    sources = members + ["llm"]
    cfg = s["stacking"]
    k_folds, seed = int(cfg["folds"]), int(cfg["seed"])
    ev = s["evaluation"]
    s0 = s.with_overrides({"adjudicator.enabled": False})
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
                        d.score = next(probs)
                        d.accepted = d.score >= thr
                _recheck_descriptions(dd, tau)
                new[x["doc_id"]] = dd
            for m in cnt:
                cnt[m] += _counts(arts, new, name, m)
        res[kind] = {"counts": cnt}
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
    L = [f"# D6 — {a.llm_model}: rule vote against stacking (development parts, cross-fitted)", "",
         f"{len(rows)} toponym clusters from {len(n_gold)} articles ({', '.join(a.toponym_sets)}); "
         f"{k_folds} article-grouped folds, seed {seed}; features fixed in advance "
         "(locref/stacking.py). A stacker beats the rule vote when the 95% paired-bootstrap "
         "interval of ΔF1 (strict) lies above zero. A report: the pipeline votes (decision 29).", "",
         "| system | strict P/R/F1 | strict F1 95% CI | ΔF1 vs rule [95% CI] | relaxed F1 |",
         "|---|---|---|---|---|"]
    for kind, r in res.items():
        if "strict" not in r:
            L.append(f"| {kind} | {r.get('unavailable')} | | | |")
            continue
        x = r["strict"]
        d = x.get("vs_rule")
        L.append(f"| {kind} | {fmt(x['precision'])}/{fmt(x['recall'])}/{fmt(x['f1'])} | "
                 f"{fmt_ci(x['f1_ci'])} | " + (f"{100 * d['diff']:+.1f} [{100 * d['lo']:+.1f}, "
                 f"{100 * d['hi']:+.1f}]" if d else "–") + f" | {fmt(r['relaxed']['f1'])} |")
    L += ["", f"Better than the vote: {', '.join(wins) or 'none'}."]
    name = f"stack_{slug(a.llm_model)}_{a.part}"
    write_json(lay.root / "scores" / f"{name}.json",
               {k: {m: v for m, v in r.items() if m != "counts"} for k, r in res.items()}
               | {"better_than_vote": wins, "provenance": s.provenance()})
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
    """Is everything there that the tuning needs? Lists all gaps at once."""
    lay = Layout(s)
    sets = [d for x in tuning.LEVELS.values() for d in development_sets(s, x)]
    gaps = [f"{m}: no answers for {d} (docker/locref/screen_all.sh --fewshot {m})"
            for m in s["llm"]["pipeline_models"] for d in sets if not lay.llm(tuning.version(m), d, "dev").exists()]
    gaps += [f"{m}: no output for {d} (62 --members {m} --datasets {d} --part dev)"
             for m in s.member_names() for d in sets if not lay.member(m, d, "dev").exists()]
    print("\n".join(f"missing — {g}" for g in gaps) or "ready: every model can be tuned")
    return 2 if gaps else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("escalation", "stack", "readout"):
        q = sub.add_parser(name)
        q.add_argument("--llm-model", required=True)
        q.add_argument("--part", default="dev")
        q.add_argument("--toponym-sets", nargs="+", default=None,
                       help="default: toponym datasets with a development part (Q8)")
        q.add_argument("--description-sets", nargs="+", default=None)
        if name == "readout":
            q.add_argument("--task", choices=("adjudicator", "roles"), required=True)
            q.add_argument("--model", default=None,
                           help="model read out (default: adjudicator or extractor model)")
            q.add_argument("--decision-models", nargs="+", default=None,
                           help="keys of [decision_models.*] to add, each with its base model")
            q.add_argument("--role-sets", nargs="+", default=["gandr"],
                           help="datasets with gold descriptions (GANDR, the role-annotated sample)")
    for name in ("ready", "adjudicator", "steps"):
        sub.add_parser(name).set_defaults(part="dev")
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
        a.llm_model = tuning.version(a.llm_model)
        s = tuning.apply(s, a.llm_model)
    return {"escalation": cmd_escalation, "adjudicator": cmd_adjudicator, "stack": cmd_stack,
            "readout": cmd_readout, "decision-check": cmd_decision_check, "ready": cmd_ready,
            "steps": cmd_steps}[a.cmd](a, s)


if __name__ == "__main__":
    raise SystemExit(main())
