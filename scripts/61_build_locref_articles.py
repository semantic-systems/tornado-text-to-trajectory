#!/usr/bin/env python
"""Stage 61 — articles with exact offsets, splits, corpus statistics and the test sample (step 1, D2).

Subcommands
-----------
datasets     read every fetched public dataset, verify every gold span against
             its text, write ``interim/locref/articles/<dataset>.jsonl`` and the
             splits (published where present, else drawn and marked
             provisional), and ``outputs/locref_ingest_report.md``. Exit
             criterion of phase 1: every kept gold span maps to its exact text.
corpus       the disaster-news corpus (LexisNexis + Media Cloud full text) as
             articles, with statistics incl. the longest article in words,
             characters and (with ``--tokenizer``) model tokens.
sample-test  remove near-duplicates, then draw the test set (150 articles, 20%
             double-annotated) and the ~30 role-development articles kept apart
             from it. Writes id lists and annotation-ready JSONL; refuses to run
             while ``test_sample.min_pub_date`` is a placeholder unless
             ``--no-date-filter`` is given deliberately.

    python scripts/61_build_locref_articles.py datasets
    python scripts/61_build_locref_articles.py corpus --tokenizer Qwen/Qwen3-8B
    python scripts/61_build_locref_articles.py sample-test --exclude wiki_valset_ids.txt
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset import config                                       # noqa: E402
from tornado_dataset.locref import corpus as cp, datasets as ds, settings, splits  # noqa: E402
from tornado_dataset.locref.experiments import Layout, write_json         # noqa: E402

REPORT = config.OUTPUT_DIR / "locref_ingest_report.md"


def cmd_datasets(a, s) -> int:
    lay = Layout(s)
    raw = s.dir("raw")
    rows, problems = [], []
    for name in a.datasets or list(ds.READERS):
        try:
            recs, st = ds.read(name, raw)
        except FileNotFoundError as exc:
            print(f"{name:12s} skipped: {exc}")
            rows.append((name, None, None, None))
            continue
        except NotImplementedError as exc:
            print(f"{name:12s} skipped: {exc}")
            rows.append((name, None, None, None))
            continue
        bad = [p for r in recs for p in ds.verify(r)]
        problems += bad
        ds.write_jsonl(lay.articles(name), recs)
        split = splits.load_or_create(name, recs, raw, lay.root, dict(s["splits"]))
        levels = Counter(g["level"] for r in recs for g in r["gold"])
        rows.append((name, st, split, levels))
        print(f"{name:12s} {st.articles} articles, {st.gold - st.dropped} gold spans kept "
              f"({st.repaired} repaired, {st.dropped} dropped), split "
              f"{split_label(split)}")
        print(f"{'':12s} title {st.with_title}/{st.articles}, date {st.with_date}/{st.articles}"
              + (f"; {st.date_unparsed} dates not a calendar day, kept raw in meta.date_raw "
                 f"(e.g. {st.date_unparsed_examples[:3]})" if st.date_unparsed else ""))
        if not st.with_title and not st.with_date:
            print(f"{'':12s} no title or date under the known field names (datasets.TITLE_FIELDS, "
                  "DATE_FIELDS): check the raw file with scripts/61b_inspect_metadata.py")
    write_report(rows, problems, s)
    if problems:
        print(f"{len(problems)} gold spans do not map to their text — exit criterion NOT met")
        return 1
    print(f"report: {REPORT}")
    return 0


def split_label(split) -> str:
    mode = split.get("mode")
    if mode == "whole_test":
        return "held out whole (test)"
    if mode == "folds":
        return f"Gritta et al. folds (test = fold {split['test_fold']})"
    if split.get("provisional"):
        return f"provisional (seed {split['seed']}, {split.get('unit', 'article')})"
    return "published"


def write_report(rows, problems, s) -> None:
    L = ["# Location reference datasets — ingest report (stage 61)", "",
         f"Written {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · configuration "
         f"`{s.path.name}` sha256 `{s.sha256[:12]}` · {s.version}", "",
         "Every gold span is checked against the article text at its offsets. A span not found "
         f"at its offset is moved to the nearest exact occurrence within {ds.REPAIR_WINDOW} "
         "characters if that occurrence is unique, and dropped otherwise (`locref/datasets.py`).", "",
         "| dataset | articles | gold spans | exact | repaired | dropped | NFC changed | levels | split |",
         "|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for name, st, split, levels in rows:
        if st is None:
            L.append(f"| {name} | – | – | – | – | – | – | not available | – |")
            continue
        sp = split_label(split)
        parts = ", ".join(f"{k} {len(v)}" for k, v in split["parts"].items())
        L.append(f"| {name} | {st.articles} | {st.gold} | {st.exact} | {st.repaired} | {st.dropped} "
                 f"| {st.nfc_changed} | {', '.join(f'{k} {v}' for k, v in sorted(levels.items()))} "
                 f"| {sp}: {parts} |")
    L += ["", "## Repairs and drops", ""]
    for name, st, _, _ in rows:
        if st is None:
            continue
        if st.repair_shifts:
            L.append(f"- **{name}** shifts applied: " + ", ".join(
                f"{k:+d}: {v}" for k, v in sorted(st.repair_shifts.items())))
        if st.dropped_examples:
            L.append(f"- **{name}** dropped / notes: `{json.dumps(st.dropped_examples[:8], ensure_ascii=False)}`")
    L += ["", "## Scoring map (place definition per dataset)", "",
          "| dataset | predictions compared | usage kept | adjectival kept | gold levels | to verify |",
          "|---|---|---|---|---|---|"]
    for name, sc in ds.SCORING.items():
        L.append(f"| {name} | {sc.view} | {sc.usage} | {sc.adjectival} | {', '.join(sc.gold_levels)} "
                 f"| {sc.verify or '–'} |")
    L += ["", f"Gold spans failing the final check: **{len(problems)}**."]
    if problems:
        L += ["", "```", *problems[:50], "```"]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")


def cmd_corpus(a, s) -> int:
    lay = Layout(s)
    parts = {"lexisnexis": cp.load_lexisnexis, "mediacloud": cp.load_mediacloud}
    stats = {}
    tok = None
    if a.tokenizer:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(a.tokenizer)
    for name in a.corpora:
        recs = parts[name](config)
        ds.write_jsonl(lay.root / "corpus" / f"{name}.jsonl", recs)
        words = [len(r["text"].split()) for r in recs]
        longest = max(recs, key=lambda r: len(r["text"])) if recs else None
        st = {"articles": len(recs), "words": sum(words),
              "mean_words": sum(words) / max(len(words), 1),
              "longest_doc": longest["doc_id"] if longest else None,
              "longest_chars": len(longest["text"]) if longest else 0,
              "longest_words": len(longest["text"].split()) if longest else 0}
        if tok and longest:
            st["longest_tokens"] = len(tok(longest["text"])["input_ids"])
            st["tokenizer"] = a.tokenizer
        stats[name] = st
        print(name, json.dumps(st))
    write_json(lay.root / "corpus" / "stats.json", stats)
    return 0


def cmd_sample(a, s) -> int:
    lay = Layout(s)
    t = s["test_sample"]
    min_date = t["min_pub_date"]
    if min_date == settings.PLACEHOLDER and not a.no_date_filter:
        print("test_sample.min_pub_date is not set (guide §4: after the models' training cut-off). "
              "Set it, or pass --no-date-filter deliberately.")
        return 2
    pool = []
    for name in a.corpora:
        pool += ds.read_jsonl(lay.root / "corpus" / f"{name}.jsonl")
    n0 = len(pool)
    excluded = cp.read_exclusions(a.exclude)
    pool = [r for r in pool if r["doc_id"] not in excluded and r["meta"].get("url", r.get("url")) not in excluded]
    if a.relevant_only:
        pool = [r for r in pool if r["meta"].get("primary") == "EVENT"]
    if not a.no_date_filter:
        pool = [r for r in pool if (r.get("date") or "") >= min_date]
    reps, member_of = cp.representatives(pool, float(t["minhash_threshold"]),
                                         int(t["minhash_permutations"]), int(t["seed"]))
    for r in reps:
        r["corpus"] = r["meta"].get("corpus")
        r["other_hazard"] = r["meta"].get("other_hazard")
    test = cp.stratified_sample(reps, int(t["n_articles"]), list(t["stratify_by"]), int(t["seed"]),
                                a.max_per_outlet)
    test_ids = {r["doc_id"] for r in test}
    rng = random.Random(int(t["seed"]) + 1)
    double = sorted(rng.sample(sorted(test_ids), round(float(t["double_annotated_share"]) * len(test_ids))))
    rest = [r for r in reps if r["doc_id"] not in test_ids]
    role_dev = cp.stratified_sample(rest, a.role_dev, list(t["stratify_by"]), int(t["seed"]) + 2,
                                    a.max_per_outlet)
    out = lay.root / "test_sample"
    ds.write_jsonl(out / "test_articles.jsonl", test)
    ds.write_jsonl(out / "role_dev_articles.jsonl", role_dev)
    (out / "test_ids.txt").write_text("\n".join(sorted(test_ids)) + "\n")
    (out / "double_annotated_ids.txt").write_text("\n".join(double) + "\n")
    (out / "role_dev_ids.txt").write_text("\n".join(sorted(r["doc_id"] for r in role_dev)) + "\n")
    meta = {"written": datetime.now(timezone.utc).isoformat(), "config_sha256": s.sha256,
            "pool_before_filters": n0, "excluded_ids": len(excluded), "pool_after_filters": len(pool),
            "near_duplicate_groups": len(reps), "test": len(test), "double_annotated": len(double),
            "role_dev": len(role_dev), "min_pub_date": None if a.no_date_filter else min_date,
            "strata": list(t["stratify_by"]), "max_per_outlet": a.max_per_outlet,
            "test_by_stratum": Counter("|".join(str(r.get(k) or r["meta"].get(k)) for k in t["stratify_by"])
                                       for r in test)}
    write_json(out / "sample_meta.json", meta)
    print(json.dumps(meta, indent=1, default=str))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("datasets")
    d.add_argument("--datasets", nargs="*")
    c = sub.add_parser("corpus")
    c.add_argument("--corpora", nargs="+", default=["lexisnexis", "mediacloud"])
    c.add_argument("--tokenizer", default=None, help="HF tokenizer id for the longest-article token count")
    t = sub.add_parser("sample-test")
    t.add_argument("--corpora", nargs="+", default=["lexisnexis", "mediacloud"])
    t.add_argument("--exclude", nargs="*", default=[], type=Path,
                   help="files of doc ids or URLs never to sample (e.g. the Wikipedia validation set)")
    t.add_argument("--relevant-only", action="store_true", help="only articles labelled EVENT (stages 32/34)")
    t.add_argument("--no-date-filter", action="store_true")
    t.add_argument("--max-per-outlet", type=int, default=3)
    t.add_argument("--role-dev", type=int, default=30)
    a = p.parse_args()
    s = settings.load(a.config)
    return {"datasets": cmd_datasets, "corpus": cmd_corpus, "sample-test": cmd_sample}[a.cmd](a, s)


if __name__ == "__main__":
    raise SystemExit(main())
