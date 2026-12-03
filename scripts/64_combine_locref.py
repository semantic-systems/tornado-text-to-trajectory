#!/usr/bin/env python
"""Stage 64 — alignment, voting, agreement check and adjudication (steps 3–6, D4–D7).

Subcommands
-----------
calibrate  fit the isotonic confidence map (D4) on development parts: LLM
           toponyms against datasets that annotate toponyms, LLM descriptions
           against Harvey2017 (the only development set whose every
           description is annotated; GANDR annotates one per report, so its
           other descriptions cannot be labelled negative). Reports ECE before
           and after, out of sample by two-fold cross-fitting over articles.
run        combine stored LLM and member outputs into decisions; with
           ``--adjudicate`` send disputed decisions to the adjudicator model.
           ``--set key=value`` overrides any setting for an experiment (never
           for a frozen run); the overrides are recorded with the output.

    python scripts/64_combine_locref.py calibrate --llm-model <id> --part dev
    python scripts/64_combine_locref.py run --tag dev-rules --llm-model <id> --datasets lgl harvey2017
    python scripts/64_combine_locref.py run --tag dev-adj --llm-model <id> --adjudicate \\
        --adjudicator-model <id> --datasets lgl harvey2017
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset.locref import calibration, datasets as ds, settings, tuning  # noqa: E402
from tornado_dataset.locref.adjudicate import Adjudicator                         # noqa: E402
from tornado_dataset.locref.align import place_mentions                           # noqa: E402
from tornado_dataset.locref.llm import from_settings                              # noqa: E402
from tornado_dataset.locref.pipeline import adjudicate                            # noqa: E402
from tornado_dataset.locref.experiments import (DESCRIPTION_SETS, TOPONYM_SETS,  # noqa: E402
                                                 Layout, development_sets, load_part, read_by_doc,
                                                 run_ensemble, write_decisions, write_json)



def parse_overrides(items: list[str]) -> dict:
    out = {}
    for it in items or []:
        k, v = it.split("=", 1)
        try:
            out[k] = ast.literal_eval(v)
        except (ValueError, SyntaxError):
            out[k] = v
    return out


def labelled_candidates(lay, model, part):
    rows = {"toponym": [], "description": []}
    for level, sets in (("toponym", TOPONYM_SETS), ("description", DESCRIPTION_SETS)):
        for name in development_sets(lay.s, sets):
            if not lay.articles(name).exists():
                continue
            arts, _ = load_part(lay, name, part)
            llm = read_by_doc(lay.llm(model, name, part))
            for a in arts:
                rec = llm.get(a["doc_id"])
                if not rec or rec["status"] != "ok":
                    continue
                # "reference" gold (FGLOCTweet) does not say toponym or description: a
                # candidate of either level is correct when it matches such a span exactly.
                gold = {(g["start"], g["end"]) for g in a["gold"]
                        if g["level"] in (level, "reference")}
                sc = ds.SCORING[name]
                for c in place_mentions(a["text"], rec["mentions"], rec.get("confidence"),
                                        rec.get("nested_confidence")):
                    # Under view "units" (FGLOCTweet) a description outside the dataset's
                    # unit is scored through its toponyms, so it has no label of its own.
                    if (sc.view == "units" and c.level == "description"
                            and c.category not in sc.whole_categories + sc.whole_if_single):
                        continue
                    if c.level == level and c.confidence is not None:
                        rows[level].append((a["doc_id"], c.confidence, int((c.start, c.end) in gold)))
    return rows


def cmd_calibrate(a, s) -> int:
    lay = Layout(s)
    rows = labelled_candidates(lay, a.llm_model, a.part)
    bins = int(s["evaluation"]["ece_bins"])
    maps, report = {}, {}
    for level, data in rows.items():
        if len(data) < 50:
            print(f"{level}: {len(data)} labelled candidates — too few to calibrate, left uncalibrated")
            continue
        x = [d[1] for d in data]
        y = [d[2] for d in data]
        maps[level] = calibration.fit_isotonic(x, y)
        docs = sorted({d[0] for d in data})
        random.Random(int(s["splits"]["seed"])).shuffle(docs)
        fold = {d: i % 2 for i, d in enumerate(docs)}
        cross = []
        for k in (0, 1):
            fit = calibration.fit_isotonic([d[1] for d in data if fold[d[0]] != k],
                                           [d[2] for d in data if fold[d[0]] != k])
            cross += [(calibration.apply(fit, d[1]), d[2]) for d in data if fold[d[0]] == k]
        report[level] = {"candidates": len(data), "base_rate": sum(y) / len(y),
                         "ece_raw": calibration.ece(x, y, bins),
                         "ece_calibrated_crossfit": calibration.ece([c for c, _ in cross],
                                                                    [t for _, t in cross], bins)}
        print(level, json.dumps(report[level]))
    calibration.save(lay.calibration(), maps, {"model": a.llm_model, "part": a.part,
                                               "provenance": s.provenance(), "report": report})
    print(f"wrote {lay.calibration()}")
    print("wrote", tuning.record(a.llm_model, "calibrate", {}, {"file": lay.calibration().name, **report}))
    return 0


def cmd_run(a, s) -> int:
    lay = Layout(s)
    overrides = parse_overrides(a.set)
    s2 = s.with_overrides(overrides) if overrides else s
    if a.part == "test":
        print("refusing: the test part is combined only by scripts/69_run_locref.py")
        return 2
    members = a.members if a.members is not None else list(s2["vote"]["members"])
    adjudicator = None
    if a.adjudicate:
        model = a.adjudicator_model or s2.require("llm.adjudicator_model")
        a.adjudicator_model = model
        client = from_settings(s2, model, lay.llm_cache(model, "adjudicate"))
        client.check_model()
        adjudicator = Adjudicator(s2, client)
    for name in a.datasets:
        arts, split = load_part(lay, name, a.part)
        _, decisions, astats = run_ensemble(lay, s2, name, a.part, a.llm_model, members,
                                            use_llm=not a.no_llm)
        by_id = {x["doc_id"]: x for x in arts}
        disputed = [(by_id[k], d) for k, v in decisions.items() for d in v if d.disputed]
        n_dec = sum(len(v) for v in decisions.values())
        adj_stats = None
        if adjudicator and disputed:
            adj_stats = adjudicate(decisions, by_id, adjudicator, s2)
        meta = {"dataset": name, "part": a.part, "split_provisional": split.get("provisional"),
                "llm_model": a.llm_model, "members": ds.members_for(name, members),
                "members_excluded": [m for m in members if m not in ds.members_for(name, members)],
                "use_llm": not a.no_llm,
                "adjudicated": bool(adjudicator), "adjudicator_model": a.adjudicator_model,
                "overrides": overrides, "provenance": s2.provenance(),
                "decisions": n_dec, "disputed": len(disputed),
                "escalation_rate": len(disputed) / max(n_dec, 1),
                "align": astats.__dict__, "adjudication": adj_stats}
        write_decisions(lay.combined(a.tag, name, a.part), decisions, meta)
        print(name, json.dumps({k: meta[k] for k in ("decisions", "disputed", "escalation_rate")}),
              adj_stats or "")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("--llm-model", required=True)
    c.add_argument("--part", default="dev")
    r = sub.add_parser("run")
    r.add_argument("--tag", required=True)
    r.add_argument("--llm-model", default=None)
    r.add_argument("--no-llm", action="store_true", help="NER members only")
    r.add_argument("--members", nargs="*", default=None)
    r.add_argument("--datasets", nargs="+", required=True)
    r.add_argument("--part", default="dev")
    r.add_argument("--adjudicate", action="store_true")
    r.add_argument("--adjudicator-model", default=None)
    r.add_argument("--set", nargs="*", default=[], help="dotted overrides, e.g. vote.k=2.5")
    a = p.parse_args()
    gaps = tuning.missing(a.llm_model, "calibrate") if a.cmd == "calibrate" else []
    if gaps:
        print(f"refusing: {a.llm_model} has not been through {', '.join(gaps)}")
        return 2
    a.llm_model = tuning.version(a.llm_model) if a.llm_model else None
    s = tuning.apply(settings.load(a.config), a.llm_model, "calibrate" if a.cmd == "calibrate" else None)
    return {"calibrate": cmd_calibrate, "run": cmd_run}[a.cmd](a, s)


if __name__ == "__main__":
    raise SystemExit(main())
