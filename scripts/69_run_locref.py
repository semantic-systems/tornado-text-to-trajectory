#!/usr/bin/env python
"""Stage 69 — the frozen pipeline, end to end (steps 1–8; guide phase 10).

Runs every step on one articles file — the annotated test set, a held-out
public part, or the whole corpus — with the configuration as committed, and
writes one JSONL record per location reference (D9), validated against
``schemas/output_v1.json``, plus a manifest with every checksum.

Before anything runs it checks that the release is frozen: no placeholder in
the settings the run needs, a clean working tree, and (for a test run) a git
tag at HEAD. ``--allow-unfrozen`` lifts these checks for a development smoke
run; its outputs are marked ``"frozen": false`` and must never be reported.

    python scripts/69_run_locref.py --dataset lgl --part test --out lgl_test
    python scripts/69_run_locref.py --input interim/locref/test_sample/test_articles.jsonl --test-set --out test
    python scripts/69_run_locref.py --input interim/locref/corpus/lexisnexis.jsonl --out corpus_ln
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import jsonschema                                                                  # noqa: E402

from tornado_dataset.locref import (calibration, datasets as ds, settings, splits,  # noqa: E402
                                    tuning)
from tornado_dataset.locref.adjudicate import Adjudicator                          # noqa: E402
from tornado_dataset.locref.experiments import (Layout, load_part, load_stacker,  # noqa: E402
                                                 read_access_log,
                                                 slug, write_json)
from tornado_dataset.locref.extract import Extractor                               # noqa: E402
from tornado_dataset.locref.llm import from_settings                               # noqa: E402
from tornado_dataset.locref.pipeline import adjudicate, combine, records, references  # noqa: E402
from tornado_dataset.locref.roles import RoleParser                                # noqa: E402
from tornado_dataset.locref.runner import read_spans, run_member                   # noqa: E402


def frozen_state(s) -> dict:
    repo = Path(__file__).resolve().parent.parent
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "scripts"], cwd=repo,
                           capture_output=True, text=True).stdout.strip()
    tag = subprocess.run(["git", "describe", "--tags", "--exact-match", "HEAD"], cwd=repo,
                         capture_output=True, text=True).stdout.strip()
    problems = []
    for key in ("llm.extractor_model", "llm.adjudicator_model"):
        try:
            s.require(key)
        except settings.ConfigError as exc:
            problems.append(str(exc))
    for m in s["vote"]["members"]:
        if s.get(f"members.{m}.runner") == "command":
            try:
                s.require(f"members.{m}.command")
            except settings.ConfigError as exc:
                problems.append(str(exc))
    if not s.get("splits.q8_decided"):
        problems.append("Q8 is open: set splits.mode for lgl/geovirus/trnews and "
                        "splits.q8_decided = true (guide §9)")
    problems += held_out_violations(s)
    if dirty:
        problems.append("working tree has uncommitted changes under src/ or scripts/")
    return {"problems": problems, "tag": tag or None, "dirty": bool(dirty)}


ALLOWED_ON_TEST = {"69_run_locref.py", "66_score_locref.py"}


def held_out_violations(s) -> list[str]:
    """Development-time uses of held-out data recorded in the access log."""
    out = []
    for e in read_access_log(Layout(s)):
        name = e["dataset"]
        try:
            mode = splits.mode_of(s["splits"], name)
        except ValueError:
            continue
        if mode == "whole_test" and e["part"] in ("train", "dev") and e["articles"]:
            out.append(f"{name} is held out whole but its {e['part']} part was used by "
                       f"{e['script']} on {e['time']} (split mode then: {e['mode']})")
        if (e["part"] in ("test", "all") and e["script"] not in ALLOWED_ON_TEST
                and e.get("purpose") != "reproduction"):
            out.append(f"{name}/{e['part']} was read by {e['script']} on {e['time']}")
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--dataset", default=None)
    p.add_argument("--part", default="test")
    p.add_argument("--input", type=Path, default=None, help="articles JSONL (step 1 format)")
    p.add_argument("--out", required=True, help="output name under processed/locref/")
    p.add_argument("--model", default=None,
                   help="extractor and adjudicator with its own tuned settings (R4; default: "
                        "llm.extractor_model, the primary system), in the version chosen for all "
                        "models (68 fewshot) unless the name ends in +k0 or +k3")
    p.add_argument("--test-set", action="store_true",
                   help="the --input file is the annotated disaster-news test set")
    p.add_argument("--allow-unfrozen", action="store_true")
    p.add_argument("--no-gpu", action="store_true")
    a = p.parse_args()
    s = settings.load(a.config)
    model = tuning.version(a.model or s.require("llm.extractor_model"))
    s = tuning.apply(s, model)
    lay = Layout(s)
    state = frozen_state(s)
    gaps = tuning.missing(model)
    if gaps:
        state["problems"].append(f"{model} has not been through {', '.join(gaps)} (R4)")
    is_test = a.test_set or (bool(a.dataset) and a.part in ("test", "all"))
    if is_test and not state["tag"]:
        state["problems"].append("a test run needs a release tag at HEAD (guide phase 9)")
    if state["problems"] and not a.allow_unfrozen:
        print("not frozen:\n  " + "\n  ".join(state["problems"]))
        return 2
    frozen = not state["problems"]

    if a.input:
        arts = ds.read_jsonl(a.input)
        label = a.input.stem
    elif a.dataset:
        arts, _ = load_part(lay, a.dataset, a.part)
        label = f"{a.dataset}_{a.part}"
    else:
        print("give --dataset/--part or --input")
        return 2
    out_dir = s.dir("processed") / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    inp = out_dir / "articles_input.jsonl"
    ds.write_jsonl(inp, ({"doc_id": r["doc_id"], "text": r["text"]} for r in arts))

    # step 2b
    members = list(s["vote"]["members"])
    spans: dict[str, dict] = {}
    member_meta = {}
    for m in members:
        path = out_dir / f"member_{m}.jsonl"
        member_meta[m] = run_member(s, m, inp, path, gpu=not a.no_gpu)
        for doc, sp in read_spans(path).items():
            spans.setdefault(doc, {})[m] = sp
    # step 2a
    ext_model = s.require("llm.extractor_model") if frozen else (s.get("llm.extractor_model"))
    ext_client = from_settings(s, ext_model, out_dir / f"cache_extract_{slug(ext_model)}.jsonl")
    ext_client.check_model()
    llm = {r["doc_id"]: r for r in Extractor(s, ext_client).run(arts)}
    ds.write_jsonl(out_dir / "llm_extract.jsonl", llm.values())
    # steps 3–6
    cal = calibration.load(lay.calibration())
    stk = load_stacker(lay, s)
    decisions = {x["doc_id"]: combine(x, llm.get(x["doc_id"]), spans.get(x["doc_id"], {}), s, cal,
                                      stacker=stk) for x in arts}
    by_id = {x["doc_id"]: x for x in arts}
    adj_model = s.get("llm.adjudicator_model")
    adj_stats = None
    if s["adjudicator"]["enabled"]:
        adj_client = from_settings(s, adj_model, out_dir / f"cache_adjudicate_{slug(adj_model)}.jsonl")
        adj_client.check_model()
        adj_stats = adjudicate(decisions, by_id, Adjudicator(s, adj_client), s)
    # step 7
    refs = {k: references(v) for k, v in decisions.items()}
    role_items = []
    for k, rs in refs.items():
        tops = [{"id": d.id, "start": d.start, "end": d.end, "usage": d.usage} for d in rs if d.kind == "toponym"]
        role_items += [(by_id[k], {"id": d.id, "start": d.start, "end": d.end, "text": d.text}, tops)
                       for d in rs if d.kind == "description"]
    role_client = from_settings(s, ext_model, out_dir / f"cache_roles_{slug(ext_model)}.jsonl")
    role_recs = RoleParser(s, role_client).run(role_items) if role_items else []
    roles_by = {}
    for r in role_recs:
        roles_by.setdefault(r["doc_id"], {})[r["description_id"]] = r
    # step 8
    schema = json.loads(s.resource(s["output"]["schema"]).read_text())
    n, invalid = 0, 0
    with (out_dir / "references.jsonl").open("w", encoding="utf-8") as fh:
        for x in arts:
            for rec in records(x, refs[x["doc_id"]], roles_by.get(x["doc_id"], {}), s):
                try:
                    jsonschema.validate(rec, schema)
                except jsonschema.ValidationError:
                    invalid += 1
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
    ds.write_jsonl(out_dir / "decisions.jsonl", ({"doc_id": k, "decisions": [d.as_dict() for d in v]}
                                                 for k, v in decisions.items()))
    n_dec = sum(len(v) for v in decisions.values())
    write_json(out_dir / "manifest.json", {
        "written": datetime.now(timezone.utc).isoformat(), "input": label, "articles": len(arts),
        "references": n, "schema_invalid": invalid, "frozen": frozen, "release": state,
        "provenance": s.provenance(), "members": member_meta, "extractor_model": ext_model,
        "adjudicator_model": adj_model, "llm_client": ext_client.stats, "adjudication": adj_stats,
        "escalation_rate": sum(d.disputed for v in decisions.values() for d in v) / max(n_dec, 1),
        "descriptions_parsed": len(role_recs)})
    print(f"{n} references from {len(arts)} articles → {out_dir}"
          + (f"; {invalid} records fail the output schema" if invalid else "")
          + ("" if frozen else " — NOT FROZEN, do not report"))
    return 1 if invalid else 0


if __name__ == "__main__":
    raise SystemExit(main())
