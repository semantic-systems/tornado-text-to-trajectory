#!/usr/bin/env python
"""Stage 68 — the adjudicator, and the comparisons with stackers and readouts (D6–D8), on
development parts.

Subcommands
-----------
escalation  one served model as its own adjudicator (R2) for names only the NER members found,
            names only the LLM found, or both, with three prompts, and without it. Stores the counts.
adjudicator one decision for all models from the stored counts: the best of these, if it is
            significantly better than no adjudicator (R4.3, decision 29); kept in config.toml.
steps       what each step of the pipeline adds, for every model (the paper's table).
stack       D6: one decision for all models between the vote and a trained combiner (logistic
            regression, TabICLv2, TabPFN-3.5; locref/stacking.py). Needs the GPU, not the server.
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
    python scripts/68_tune_locref.py stack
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
                                                 Layout, development_sets, fmt, gold_spans, load_part,
                                                 run_ensemble, slug, system_refs, write_json)
from tornado_dataset.locref.llm import from_settings                                 # noqa: E402
from tornado_dataset.locref.pipeline import scored_spans  # noqa: E402


def _checks(triggers: list[str], prompt: int = 1) -> dict:
    return {"adjudicator.enabled": bool(triggers), "adjudicator.triggers": triggers,
            "adjudicator.prompt": f"prompts/adjudicator_v{prompt}.txt",
            "adjudicator.schema": f"schemas/adjudicator_v{min(prompt, 2)}.json"}      # v3 answers as v2


# What the adjudicator checks, by who found the name.
OPTIONS = {"no adjudicator": _checks([]), "only NER members": _checks(["ner_only"]),
           "only the LLM": _checks(["llm_only_low_confidence"]),
           "either": _checks(["ner_only", "llm_only_low_confidence"]),
           "only the LLM, prompt v2": _checks(["llm_only_low_confidence"], 2),
           "only the LLM, prompt v3 (with overlapping NER names)": _checks(["llm_only_low_confidence"], 3)}

SELECTION = ("The selection score only chooses settings and is no result: it is the mean of strict F1 on place names "
             "(GeoWebNews) and strict F1 on references in tweets (Harvey2017 and FGLOCTweet together).")


def per_dataset(lay: Layout, s, options: dict[str, dict[str, tuning.Counts]]) -> list[str]:
    """One table per dataset, because scores of different datasets are not comparable."""
    models, L = list(next(iter(options.values()))), []
    for level, names in tuning.LEVELS.items():
        i = 0
        for name in development_sets(s, names):          # a level's counts: one dataset after another
            part = slice(i, i := i + len(load_part(lay, name, "dev")[0]))
            L += [f"## {name}: strict F1", "", "| | " + " | ".join(m.removeprefix("locref-") for m in models)
                  + " | average of the models |", "|---|" + "---|" * (len(models) + 1)]
            for o, c in options.items():
                x = [tuning.f1(c[m][level][part]) for m in models]
                L.append(f"| {o} | " + " | ".join(map(fmt, [*x, sum(x) / len(x)])) + " |")
            L.append("")
    return L


def choice(res: dict) -> list[str]:
    """The table behind one decision for all models (tuning.joint)."""
    L = ["## Decision", "", SELECTION, "", "| | selection score, average | difference [99 %] | p (Holm) |", "|---|---|---|---|"]
    for o, v in res["mean"].items():
        x = res["test"].get(o)
        L.append(f"| {o} | {fmt(v)} | " + (f"{100 * x['diff']:+.1f} [{100 * x['lo']:+.1f}, {100 * x['hi']:+.1f}] | "
                                           f"{x['p_holm']:.4f} |" if x else "– | – |"))
    return [*L, ""]


def report(name: str, L: list[str]) -> int:
    out = config.OUTPUT_DIR / "locref" / f"{name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


def escalation_path(lay: Layout, model: str) -> Path:
    return lay.root / "scores" / f"escalation_{slug(tuning.version(model))}_dev.json"


def cmd_escalation(a, s) -> int:
    lay, served = Layout(s), s.require("llm.adjudicator_model")          # R2: the extractor adjudicates
    client = from_settings(s, served, lay.llm_cache(served, "adjudicate"))
    client.check_model()
    out = {}
    for name, o in OPTIONS.items():
        s2 = s.with_overrides(o)
        counts, share = tuning.development_counts(s2, a.llm_model, list(s["vote"]["members"]),
                                                  Adjudicator(s2, client) if s2["adjudicator"]["enabled"] else None)
        out[name] = {"counts": counts, "escalated": share}
        print(f"{name}: selection score {fmt(tuning.score(counts))}, {fmt(share)} % checked", flush=True)
    write_json(escalation_path(lay, a.llm_model), {"options": out, "failed_requests": client.stats["failed"],
                                                   "provenance": s.provenance()})
    print(f"wrote {escalation_path(lay, a.llm_model)}")
    return 0


def cmd_adjudicator(a, s) -> int:
    """One decision for all models (decision 29)."""
    lay, models = Layout(s), list(s["llm"]["pipeline_models"])
    stored = {m: json.loads(p.read_text()) if (p := escalation_path(lay, m)).exists() else {"options": {}}
              for m in models}
    gaps = [m for m in models if set(OPTIONS) - set(stored[m]["options"])]
    if gaps:
        print(f"no decision yet; run 68 escalation (again) for {', '.join(gaps)}")
        return 2
    counts = {o: {m: stored[m]["options"][o]["counts"] for m in models} for o in OPTIONS}
    res = tuning.joint(counts, s["evaluation"])
    share = {o: sum(stored[m]["options"][o]["escalated"] for m in models) / len(models) for o in OPTIONS}
    use = OPTIONS[res["chosen"]]
    return report("adjudicator_decision", [
        "# Adjudicator, one decision for all models (D7, R4.3) — development parts", "",
        "Each model checks its own disputed names again.", "", *per_dataset(lay, s, counts), *choice(res),
        "Share of the names checked: " + ", ".join(f"{o} {fmt(x)} %" for o, x in share.items() if x) + ". "
        f"Requests that never got an answer: {sum(v['failed_requests'] for v in stored.values())}.", "",
        f"**Decision: {res['chosen']}.** In config.toml, [adjudicator]: "
        + ", ".join(f"{k.partition('.')[2]} = {json.dumps(v)}" for k, v in use.items())])


# ── what each step adds ────────────────────────────────────────────────────
CLEAN_UP = {"names trimmed": "align.trim_names", "no organisations": "align.drop_organisations",
            "repeated names": "align.repeat_names"}


def adjudicated(lay: Layout, s, voted: dict[str, tuning.Counts]) -> dict[str, dict[str, tuning.Counts]]:
    """The last step, from the counts 68 escalation stored; they must belong to the same vote."""
    if not s["adjudicator"]["enabled"]:
        return {}
    option = next(o for o, x in OPTIONS.items() if all(s[k.partition(".")[0]][k.partition(".")[2]] == v for k, v in x.items()))
    stored = {m: json.loads(p.read_text())["options"] for m in voted if (p := escalation_path(lay, m)).exists()}
    plain = lambda c: {v: [list(x) for x in c[v]] for v in tuning.LEVELS}
    old = [m for m in voted if m not in stored or plain(stored[m]["no adjudicator"]["counts"]) != plain(voted[m])]
    if old:
        print(f"without the adjudicator's row: run 68 escalation (again) for {', '.join(old)}\n")
        return {}
    return {"+ adjudicator": {m: stored[m][option]["counts"] for m in voted}}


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
    counts |= adjudicated(Layout(s), s, counts["+ NER members"])
    ev, names = s["evaluation"], list(counts)
    dist = st.macro_bootstrap({f"{n}|{m}": c for n in names for m, c in counts[n].items()},
                              dict.fromkeys(tuning.LEVELS, "f1"), int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"]))
    diff = {y: sum(dist[f"{y}|{m}"] - dist[f"{x}|{m}"] for m in models) / len(models) for x, y in zip(names, names[1:])}
    holm, q = st.holm({n: st.bootstrap_p(d) for n, d in diff.items()}, float(ev["alpha"])), 50 * float(ev["alpha"])
    mean = lambda n: sum(map(tuning.score, counts[n].values())) / len(models)
    L = ["# What each step of the pipeline adds — development parts", "", "Every row has everything above it.", "",
         *per_dataset(Layout(s), s, counts), "## Is each step a gain?", "", SELECTION, "",
         "| step | selection score, average | difference [99 %] | p (Holm) |", "|---|---|---|---|"]
    for i, n in enumerate(names):
        L.append(f"| {n} | {fmt(mean(n))}"
                 + (f" | {100 * (mean(n) - mean(names[i - 1])):+.1f} [{100 * np.percentile(diff[n], q):+.1f}, "
                    f"{100 * np.percentile(diff[n], 100 - q):+.1f}] | {holm[n]['p_holm']:.4f} |" if i else " | – | – |"))
    return report("pipeline_steps_dev", L)


# ── D6 stacking ────────────────────────────────────────────────────────────
def stacked(s, model: str, kinds: list[str]) -> dict[str, tuning.Counts]:
    """Counts of the vote and of each trained combiner, which replaces only the decision on names."""
    lay, members, cfg, tau = Layout(s), list(s["vote"]["members"]), s["stacking"], float(s["vote"]["tau"])
    parts = [(level, name, *run_ensemble(lay, s, name, "dev", tuning.version(model), members)[:2])
             for level, names in tuning.LEVELS.items() for name in development_sets(s, names)]
    rows, tops, n_gold = [], [], {}
    for _, name, arts, decs in parts:
        for x in arts:
            key, sc = f"{name}|{x['doc_id']}", ds.SCORING[name]
            gold = {(g["start"], g["end"]) for g in gold_spans(x, sc)}
            n_gold[key] = len(gold)
            for d in decs[x["doc_id"]]:
                if d.kind == "toponym":
                    part_of_unit = sc.view == "units" and any(i <= d.start and d.end <= j for i, j in gold)
                    rows.append((key, stacking.features(d, [*members, "llm"]),
                                 1 if (d.start, d.end) in gold else -1 if part_of_unit else 0))
                    tops.append(d)

    def counts() -> tuning.Counts:
        out: tuning.Counts = {level: [] for level in tuning.LEVELS}
        for level, name, arts, decs in parts:
            refs, sc = system_refs(decs), ds.SCORING[name]
            out[level] += [scoring.counts(scored_spans(refs[x["doc_id"]], sc, x["text"]),
                                          [(g["start"], g["end"]) for g in gold_spans(x, sc)], "strict") for x in arts]
        return out

    out = {"vote": counts()}
    for kind in kinds:
        decided = stacking.cross_fit(kind, rows, n_gold, int(cfg["folds"]), int(cfg["seed"]))
        if decided is None:
            continue
        for d, (p, accepted) in zip(tops, decided):
            d.score, d.accepted = p, accepted
        for *_, decs in parts:
            for v in decs.values():
                for d in v:
                    if d.kind == "description":          # step 4, with the new names
                        d.accepted = (any(v[i].accepted for i in d.nested)
                                      or (d.calibrated is not None and d.calibrated >= tau))
        out[kind] = counts()
        print(f"{model}: {kind} done", flush=True)
    return out


def cmd_stack(a, s) -> int:
    """One decision for all models; of several combiners that beat the vote, the simplest stays."""
    models, kinds = list(s["llm"]["pipeline_models"]), list(s["stacking"]["models"])
    s = s.with_overrides({"adjudicator.enabled": False})
    res = {m: stacked(tuning.apply(s, m), m, kinds) for m in models}
    counts = {o: {m: res[m][o] for m in models} for o in ("vote", *kinds) if all(o in x for x in res.values())}
    test, ev, use = tuning.joint(counts, s["evaluation"]), s["evaluation"], "vote"
    for k in counts:
        x = test["test"].get(k)
        if x and x["diff"] > 0 and x["p_holm"] < float(ev["alpha"]):
            if use == "vote" or tuning.joint({o: counts[o] for o in (use, k)}, ev)["chosen"] == k:
                use = k
    gaps = [k for k in kinds if k not in counts]
    return report("stack_decision", [
        "# Vote or trained combiner, one decision for all models (D6) — development parts", "",
        "Without the adjudicator. Every article is decided by a combiner trained on other articles.", "",
        *per_dataset(Layout(s), s, counts), *choice(test),
        f"**No decision yet: not installed: {', '.join(gaps)}.**" if gaps else f"**Decision: {use}.**"])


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
    for name in ("escalation", "readout"):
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
    for name in ("ready", "adjudicator", "steps", "stack"):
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
