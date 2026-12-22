#!/usr/bin/env python
"""Run time and tokens of the final test: a cost table, descriptive, after the test (decision 39).

    python scripts/66c_cost_locref.py

Reads only what the frozen runs stored (no article text, no score): per run ``manifest.json`` (words, wall-clock
seconds of extraction and adjudication, cached and called answers), the LLM caches ``cache_*.jsonl`` (tokens per
answer) and the NER members' ``member_*.jsonl.meta.json`` (wall seconds, device). Writes
``outputs/locref/final_test_cost.md``.

Hardware: vLLM on two NVIDIA L40S (BF16), 16 requests at a time; the NER members run once per dataset, on one GPU
(GazPNE2 on the CPU), and are shared by all four pipelines. Times are wall clock on a shared server, so they are
an upper bound. A run continued after an interruption got part of its answers from the cache in the timed pass;
its time is then scaled from the answers actually asked (marked †).
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset import config                                                  # noqa: E402
from tornado_dataset.locref import settings                                         # noqa: E402
from tornado_dataset.locref.experiments import run_name                             # noqa: E402

OUT = config.OUTPUT_DIR / "locref"
GPUS = 2                                        # vLLM on both L40S (LOCREF.md, top)


def tokens(folder: Path, kind: str) -> tuple[int, int, int]:
    """(answers, prompt tokens, completion tokens) of the cache files of one step."""
    seen: dict[str, dict] = {}
    for f in sorted(folder.glob(f"cache_{kind}_*.jsonl")):
        with f.open(encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    seen[r["key"]] = r.get("usage") or {}
                except (ValueError, KeyError):
                    continue
    return (len(seen), sum(u.get("prompt_tokens", 0) for u in seen.values()),
            sum(u.get("completion_tokens", 0) for u in seen.values()))


def timed(man: dict) -> tuple[float, float, bool]:
    """(extraction seconds, adjudication seconds, scaled?) of one run."""
    sec = man.get("seconds") or {}
    ext, adj = float(sec.get("extraction", 0.0)), float(sec.get("adjudication", 0.0))
    st = man.get("llm_client") or {}
    called, cached = st.get("called", 0), st.get("cached", 0)
    if cached and called:
        return ext * (called + cached) / called, adj, True
    return ext, adj, False


def fmt(x: float, nd: int = 1) -> str:
    return f"{x:,.{nd}f}"


def md_table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(x) for x in r) + " |" for r in rows), ""]


def main() -> int:
    s = settings.load()
    root = s.dir("processed") / "final_test"
    models, sets = list(s["llm"]["pipeline_models"]), list(s["evaluation"]["held_out"])
    rows, per_ds, notes = [], defaultdict(dict), []
    for m in models:
        for label, name in ((m.removeprefix("locref-"), run_name(m)),
                            (m.removeprefix("locref-") + ", no examples", run_name(f"{m}+k0"))):
            w = ext = adj = 0.0
            ans = pt = ct = aans = apt = act = 0
            scaled, missing = False, []
            for d in sets:
                f = root / name / d / "manifest.json"
                if not f.exists():
                    missing.append(d)
                    continue
                man = json.loads(f.read_text(encoding="utf-8"))
                e, a, sc = timed(man)
                scaled |= sc
                w += man["words"]
                ext, adj = ext + e, adj + a
                n, p, c = tokens(f.parent, "extract")
                ans, pt, ct = ans + n, pt + p, ct + c
                n, p, c = tokens(f.parent, "adjudicate")
                aans, apt, act = aans + n, apt + p, act + c
                per_ds[label][d] = 1000 * (e + a) / max(man["words"], 1)
            if missing:
                notes.append(f"{label}: no manifest for {', '.join(missing)}")
            if not w:
                continue
            k = 1000 / w
            rows.append([label + ("†" if scaled else ""), fmt(w / 1e6, 2), fmt(ext / 3600, 2), fmt(adj / 3600, 2),
                         fmt((ext + adj) * k), fmt(GPUS * (ext + adj) / 3600, 1), fmt(pt * k, 0), fmt(ct * k, 0),
                         fmt(apt * k, 0), fmt(act * k, 0), f"{ans:,}", f"{aans:,}"])
    ner = []
    for mem in s.member_names():
        wall = words = 0.0
        dev = set()
        for d in sets:
            f = root / "ner" / d / f"member_{mem}.jsonl.meta.json"
            if f.exists():
                meta = json.loads(f.read_text(encoding="utf-8"))
                wall, words = wall + meta["wall_seconds"], words + meta["words"]
                dev.add(meta.get("device", "?"))
        if words:
            ner.append([mem, ", ".join(sorted(dev)), fmt(words / 1e6, 2), fmt(wall / 3600, 2),
                        fmt(1000 * wall / words)])
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    L = ["# Final test: run time and tokens", "",
         f"Descriptive, after the test (decision 39). Read from the stored runs under `{root.name}/`; written {when}.",
         f"Hardware: vLLM on {GPUS} NVIDIA L40S (BF16), 16 requests at a time; wall clock on a shared server.", "",
         "## LLM steps, all eight test parts", ""]
    L += md_table(["run", "million words", "extraction h", "adjudication h", "s per 1,000 words", "GPU hours",
                   "extraction input tokens per 1,000 words", "extraction output tokens per 1,000 words",
                   "adjudication input tokens per 1,000 words", "adjudication output tokens per 1,000 words",
                   "extraction answers", "adjudication answers"], rows)
    if any(r[0].endswith("†") for r in rows):
        L += ["† Continued after an interruption: extraction time scaled from the answers asked in the timed pass.", ""]
    L += ["## Seconds per 1,000 words by dataset (extraction and adjudication)", ""]
    L += md_table(["run", *sets], [[r, *(fmt(per_ds[r].get(d, float('nan'))) for d in sets)] for r in per_ds])
    L += ["## NER members (once per dataset, shared by all pipelines)", ""]
    L += md_table(["member", "device", "million words", "hours", "s per 1,000 words"], ner)
    if notes:
        L += ["Missing: " + "; ".join(notes), ""]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "final_test_cost.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
