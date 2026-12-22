#!/usr/bin/env python
"""Stage 69 — the frozen pipeline, end to end (guide phase 10).

**Final test** on the public parts that development never read (``evaluation.held_out`` in
config.toml). ``docker/locref/screen_all.sh --final`` runs all of it:

    python scripts/69_run_locref.py --check                 what is still missing
    python scripts/69_run_locref.py --ner                   the NER members (before the LLM server
                                                            starts: both need the GPU)
    python scripts/69_run_locref.py --model <id>            the pipeline with one served model

``--model <id>+k0`` runs the same model without the few-shot examples: the LLM's answers only, for the
first row of the step table (decision 35); it needs no NER member, vote or adjudicator.

``--part dev`` does the same on the development parts. That is a rehearsal: it needs no release
tag, and its outputs are marked ``"frozen": false``.

**One articles file**, the annotated disaster-news test set or the corpus, also with step 7 (roles):

    python scripts/69_run_locref.py --input interim/locref/articles/test.jsonl --test-set --out test [--ner]
    python scripts/69_run_locref.py --input interim/locref/corpus/lexisnexis.jsonl --out corpus_ln [--ner]

A test run needs a frozen release: no placeholder in the settings it uses, no uncommitted change,
a git tag at HEAD, and no development-time use of held-out data in the access log. Every part runs
once: a finished frozen run is never repeated. If the server fails to answer a request, nothing is
written for that part; run the same command again (the answers already there are kept).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import jsonschema                                                                  # noqa: E402

from tornado_dataset.locref import (calibration, datasets as ds, settings, splits,  # noqa: E402
                                    tuning)
from tornado_dataset.locref.adjudicate import Adjudicator                          # noqa: E402
from tornado_dataset.locref.experiments import (Layout, load_part,  # noqa: E402
                                                 read_access_log, run_name, slug,
                                                 write_decisions, write_json)
from tornado_dataset.locref.extract import Extractor                               # noqa: E402
from tornado_dataset.locref.llm import LLMError, from_settings                               # noqa: E402
from tornado_dataset.locref.pipeline import adjudicate, combine, records, references  # noqa: E402
from tornado_dataset.locref.roles import RoleParser, references_to_parse                                # noqa: E402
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


def missing(s, models: list[str], part: str) -> list[str]:
    """What a run still needs, found without reading any article."""
    versions = [v for m in models for v in ([m] if "+k" in m else tuning.versions(m))]
    out = [f"{v} is not calibrated (64 calibrate --llm-model {v})" for v in versions
           if not Layout(tuning.apply(s, v)).calibration().exists()]
    out += [f"{n} has no articles file (scripts/61)" for n in parts(s, part) if not Layout(s).articles(n).exists()]
    for m in s.member_names():
        image = s.get(f"members.{m}.image")
        if image and subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode:
            out.append(f"the Docker image {image} is missing ({m})")
    return out


def parts(s, part: str) -> list[str]:
    return [n for n in s["evaluation"]["held_out"]
            if part == "test" or splits.mode_of(s["splits"], n) != "whole_test"]


def run_ner(s, arts: list[dict], folder: Path, gpu: bool) -> dict:
    """Every member, once per articles file: the pipelines of all models use the same output."""
    folder.mkdir(parents=True, exist_ok=True)
    inp, meta = folder / "articles_input.jsonl", {}
    text = "".join(json.dumps({"doc_id": r["doc_id"], "text": r["text"]}, ensure_ascii=False) + "\n" for r in arts)
    if not inp.exists() or inp.read_text(encoding="utf-8") != text:
        for f in folder.glob("member_*.meta.json"):
            f.unlink()                                       # made from other articles
        inp.write_text(text, encoding="utf-8")
    for m in s.member_names():                               # those that do not vote are baselines
        path = folder / f"member_{m}.jsonl"
        done = Path(f"{path}.meta.json")
        meta[m] = json.loads(done.read_text()) if done.exists() else run_member(s, m, inp, path, gpu=gpu)
        if meta[m] and meta[m].get("spans") == 0 and len(arts) >= 20:
            done.unlink(missing_ok=True)
            raise Unfinished(f"{m} found no place at all in {len(arts)} articles: it is broken")
    return meta


class Unfinished(RuntimeError):
    """Nothing is written for this part; the same command continues from the stored answers."""


def answered(client, what: str, error: str | None = None) -> None:
    if client.stats["failed"]:
        raise Unfinished(f"{client.stats['failed']} {what} requests got no answer" + (f" ({error})" if error else ""))


def run_pipeline(s, arts: list[dict], ner_dir: Path, out_dir: Path, roles: bool, info: dict) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    spans: dict[str, dict] = {}
    for m in s.member_names():
        for doc, sp in read_spans(ner_dir / f"member_{m}.jsonl").items():
            spans.setdefault(doc, {})[m] = sp
    # step 2a
    model = s.require("llm.extractor_model")
    ext_client = from_settings(s, model, out_dir / f"cache_extract_{slug(model)}.jsonl")
    ext_client.check_model()
    words, t0 = sum(len(x["text"].split()) for x in arts), time.perf_counter()
    llm = {r["doc_id"]: r for r in Extractor(s, ext_client).run(arts)}
    seconds = {"extraction": round(time.perf_counter() - t0, 1)}     # wall clock, for the cost table
    answered(ext_client, "extraction", next((r["error"] for r in llm.values() if r["status"] == "failed"), None))
    ds.write_jsonl(out_dir / "llm_extract.jsonl", llm.values())
    if not s["extractor"]["n_fewshot"]:            # without examples: the LLM's answers only (decision 35)
        write_json(out_dir / "manifest.json", {
            "written": datetime.now(timezone.utc).isoformat(), **info, "articles": len(arts), "llm_only": True,
            "words": words, "seconds": seconds,
            "provenance": s.provenance(), "model": model, "n_fewshot": 0,
            "answers": Counter(r["status"] for r in llm.values()), "llm_client": ext_client.stats})
        print(f"{info['input']}: the LLM's answers without examples → {out_dir}"
              + ("" if info["frozen"] else " — NOT FROZEN, do not report"), flush=True)
        return 0
    # steps 3–6
    cal, by_id = calibration.load(Layout(s).calibration()), {x["doc_id"]: x for x in arts}
    decisions = {k: combine(x, llm[k], spans.get(k, {}), s, cal) for k, x in by_id.items()}
    write_decisions(out_dir / "decisions_vote.jsonl", decisions, {})       # without the adjudicator
    adj_stats = None
    if s["adjudicator"]["enabled"]:
        adj_client = from_settings(s, model, out_dir / f"cache_adjudicate_{slug(model)}.jsonl")
        t0 = time.perf_counter()
        adj_stats = adjudicate(decisions, by_id, Adjudicator(s, adj_client), s)
        seconds["adjudication"] = round(time.perf_counter() - t0, 1)
        answered(adj_client, "adjudicator")
    refs = {k: references(v) for k, v in decisions.items()}
    # step 7
    roles_by: dict[str, dict] = {}
    if roles:
        items = []
        for k, rs in refs.items():
            tops = [{"id": d.id, "start": d.start, "end": d.end, "usage": d.usage} for d in rs if d.kind == "toponym"]
            items += [(by_id[k], r, tops) for r in references_to_parse(
                [{"id": d.id, "start": d.start, "end": d.end, "text": d.text, "level": d.kind, "usage": d.usage}
                 for d in rs], bool(s["roles"]["toponyms"]))]
        role_client = from_settings(s, model, out_dir / f"cache_roles_{slug(model)}.jsonl")
        for r in RoleParser(s, role_client).run(items) if items else []:
            roles_by.setdefault(r["doc_id"], {})[r["description_id"]] = r
        answered(role_client, "role")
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
    write_decisions(out_dir / "decisions.jsonl", decisions, {})
    write_json(out_dir / "manifest.json", {
        "written": datetime.now(timezone.utc).isoformat(), **info, "articles": len(arts), "references": n,
        "words": words, "seconds": seconds,
        "schema_invalid": invalid, "provenance": s.provenance(), "model": model,
        "answers": Counter(r["status"] for r in llm.values()), "llm_client": ext_client.stats,
        "adjudication": adj_stats, "escalation_rate": sum(d.disputed for v in decisions.values() for d in v)
        / max(sum(map(len, decisions.values())), 1)})
    unusable = sum(r["status"] != "ok" for r in llm.values())
    print(f"{info['input']}: {n} references from {len(arts)} articles → {out_dir}"
          + (f"; {unusable} answers were cut off or invalid and count as empty" if unusable else "")
          + (f"; {invalid} records fail the output schema" if invalid else "")
          + ("" if info["frozen"] else " — NOT FROZEN, do not report"), flush=True)
    return invalid


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--check", action="store_true", help="only list what is missing")
    p.add_argument("--ner", action="store_true", help="only run the NER members")
    p.add_argument("--part", choices=("test", "dev"), default="test", help="dev: a rehearsal")
    p.add_argument("--model", default=None,
                   help="extractor and adjudicator (default: llm.extractor_model, the primary system); "
                        "with the few-shot examples unless the name ends in +k0")
    p.add_argument("--input", type=Path, default=None, help="articles JSONL (step 1 format) instead of the held-out parts")
    p.add_argument("--out", default=None, help="output name under processed/locref/ (with --input)")
    p.add_argument("--test-set", action="store_true",
                   help="the --input file is the annotated disaster-news test set")
    p.add_argument("--allow-unfrozen", action="store_true", help="a smoke run; never report its outputs")
    p.add_argument("--no-gpu", action="store_true")
    a = p.parse_args()
    if bool(a.input) != bool(a.out):
        p.error("--input and --out belong together")
    base = settings.load(a.config)
    model = tuning.version(a.model or base.require("llm.extractor_model"))
    s = tuning.apply(base, model)
    lay, state = Layout(s), frozen_state(s)
    state["problems"] += missing(s, list(s["llm"]["pipeline_models"]) if a.check or a.ner else [model], a.part)
    if not state["tag"] and (a.test_set or not a.input):
        state["problems"].append("the test needs a release tag at HEAD (guide phase 9)")
    rehearsal = a.part == "dev" and not a.input
    if a.check:
        print("ready" if not state["problems"] else "missing:\n  " + "\n  ".join(state["problems"]))
        return 2 if state["problems"] else 0
    if state["problems"] and not (a.allow_unfrozen or rehearsal):
        print("not frozen:\n  " + "\n  ".join(state["problems"]))
        return 2
    frozen = not state["problems"] and not rehearsal

    root = s.dir("processed")
    if a.input:
        jobs = [(a.input.stem, lambda: ds.read_jsonl(a.input), root / a.out, root / a.out)]
    else:
        final = root / f"final_{a.part}"
        jobs = [(n, lambda n=n: load_part(lay, n, a.part)[0], final / "ner" / n,
                 final / run_name(model) / n) for n in parts(s, a.part)]
    bad = 0
    for label, load, ner_dir, out_dir in jobs:
        done = out_dir / "manifest.json"
        if not a.ner and done.exists() and json.loads(done.read_text())["frozen"]:
            print(f"{label}: this test has run already, skipped")
            continue
        try:
            arts = load()
            members = run_ner(s, arts, ner_dir, not a.no_gpu)
            if not a.ner:
                bad += bool(run_pipeline(s, arts, ner_dir, out_dir, bool(a.input),
                                         {"input": label, "part": a.part, "frozen": frozen, "release": state,
                                          "members": members}))
        except (Unfinished, LLMError, subprocess.CalledProcessError) as exc:
            bad += 1
            print(f"{label}: NOT FINISHED — {exc}; run the same command again", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
