#!/usr/bin/env python3
"""Why did a candidate's D4 screen fail? Reads only what stage 63 stored; calls no model.

    python scripts/63b_diagnose_screen.py                     # every model with a screen
    python scripts/63b_diagnose_screen.py locref-gemma-4-31b  # only these
    python scripts/63b_diagnose_screen.py --part dev locref-qwen3.8-27b   # the development runs

For each model:
  * the errors of failed requests (no answer came back), counted by message;
  * output length of the valid answers (how close they come to max_tokens);
  * for each answer cut off at max_tokens: how many mention texts it holds, how many are
    distinct, the most repeated ones, the share of whitespace, and its start and end, which
    tells a repetition loop (same mentions again and again), a whitespace loop (the schema
    allows any whitespace between JSON tokens) and a genuinely long answer apart;
  * which articles were cut off, and which of them were cut off for other models too.
"""
from __future__ import annotations

import json
import os
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

DATASETS = ("geowebnews", "harvey2017", "fgloctweet", "gandr")
TEXT = re.compile(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)"')


def jsonl(p: Path) -> list[dict]:
    return [json.loads(line) for line in p.open(encoding="utf-8")] if p.exists() else []


def main() -> int:
    root = Path(os.environ["TORNADO_DATA_DIR"]) / "interim/locref/llm"
    args = sys.argv[1:]
    part = "screen"
    if "--part" in args:
        i = args.index("--part")
        part = args[i + 1]
        del args[i:i + 2]
    models = args or sorted(p.parent.name for p in root.glob(f"*/summary_{part}.json"))
    truncated_by: dict[str, set[str]] = {}
    for m in models:
        d = root / m
        print(f"\n=== {m}")
        recs = {name: jsonl(d / f"{name}_{part}.jsonl") for name in DATASETS}
        errors = Counter(r.get("error") or "?" for rs in recs.values() for r in rs if r["status"] == "failed")
        for msg, n in errors.most_common():
            print(f"failed ×{n}: {msg[:400]}")
        for name, rs in recs.items():
            for r in rs:
                if r["status"] == "invalid":
                    print(f"invalid: {name}:{r['doc_id']}: {(r.get('error') or '')[:300]}")
        ok_tok = [(r.get("usage") or {}).get("completion_tokens", 0)
                  for rs in recs.values() for r in rs if r["status"] == "ok"]
        if ok_tok:
            ok_tok.sort()
            print(f"valid answers: {len(ok_tok)}; output tokens median {statistics.median(ok_tok):.0f}, "
                  f"95th pct {ok_tok[int(0.95 * (len(ok_tok) - 1))]}, max {ok_tok[-1]}")
        valid = [r for rs in recs.values() for r in rs if r["status"] == "ok"]
        if valid:
            n_m = [len(r.get("mentions") or []) for r in valid]
            print(f"mentions per valid answer: mean {statistics.mean(n_m):.1f}, "
                  f"empty {sum(n == 0 for n in n_m)} of {len(n_m)}; per dataset: " + ", ".join(
                      f"{name} {sum(len(r.get('mentions') or []) for r in rs if r['status'] == 'ok')}"
                      for name, rs in recs.items() if rs))
            vkeys = {r["cache_key"] for r in valid if r.get("cache_key")}
            last = [c for c in jsonl(d / "cache_extract.jsonl") if c.get("finish_reason") == "stop"
                    and (not vkeys or c.get("key") in vkeys)][-3:]
            for c in last:                      # the newest answers (the cache is appended to)
                print(f"  newest answer: {(c.get('text') or '')[:200]!r}")
        trunc = {f"{name}:{r['doc_id']}" for name, rs in recs.items() for r in rs if r["status"] == "truncated"}
        truncated_by[m] = trunc
        if trunc:
            print(f"cut off: {len(trunc)} articles: {', '.join(sorted(trunc))}")
        # the latest answer per key (an answer cut off under a smaller max_tokens is asked again
        # under the same key; the client keeps the last one too)
        cache = list({c.get("key"): c for c in jsonl(d / "cache_extract.jsonl")}.values())
        keys = {r["cache_key"] for rs in recs.values() for r in rs if r.get("cache_key")}
        if keys:                               # only this screen's answers
            cut = [c for c in cache if c.get("key") in keys and c.get("finish_reason") == "length"]
        else:                                  # records written before cache keys were kept
            cut = [c for c in cache if c.get("finish_reason") == "length"]
            if cut:
                print(f"  (these records carry no cache keys: the {len(cut)} cut-off answers below "
                      "are from every screen of this model, not only the latest)")
        for i, c in enumerate(cut, 1):
            t = c.get("text") or ""
            names = TEXT.findall(t)
            ws = sum(ch.isspace() for ch in t) / max(len(t), 1)
            top = ", ".join(f"{k!r}×{v}" for k, v in Counter(names).most_common(3))
            print(f"  cut-off answer {i}: {len(t)} chars, {ws:.0%} whitespace, {len(names)} mention "
                  f"texts ({len(set(names))} distinct); most repeated: {top or '-'}")
            print(f"    starts: {t[:160]!r}")
            print(f"    ends:   {t[-160:]!r}")
    if len(models) > 1:
        print("\n=== articles cut off for more than one model")
        seen = Counter(a for s in truncated_by.values() for a in s)
        for a, n in sorted(seen.items(), key=lambda x: -x[1]):
            if n > 1:
                print(f"{a}: {', '.join(m for m in models if a in truncated_by[m])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
