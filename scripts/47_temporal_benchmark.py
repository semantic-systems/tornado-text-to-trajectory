#!/usr/bin/env python
"""Stage 47 — HeidelTime vs regex vs LLM: which stated dates hit the tornado's day?

A reviewer will ask why we use a rule-based temporal tagger from 2010/2013 when
an LLM may do better. This answers it on our own task: for each article of the
silver validation slice (stage 45) the target's local start dates are known,
so every extractor can be scored on what the linker uses, the distance δ in
days from the closest stated day to the target's interval (v3 methods §2.6):

- **any day**: the article (or zone) names at least one calendar day;
- **δ = 0, δ ≤ 1, δ ≤ 7**: the closest named day lies in, within one day of,
  or within a week of the interval;
- **wrong only**: days were named, but none within one day (the feature then
  points away from the true episode);
- **day precision**: the share of distinct named days within one day of the
  interval. Articles name other days too (funerals, forecasts, anniversaries), so
  this is not a precision of the tagger, but it compares taggers on equal terms.

All extractors get the same text, with curly apostrophes and quotes made
straight (HeidelTime does not tag "Saturday’s" with a curly apostrophe; the
regex does not care). Only articles with a publication date take part: relative expressions need one.
Zones are the headline plus the lead (first two paragraphs) and the whole text.

The extractors are those of ``text/temporal.py``: the linker's regex as it is,
the regex with the same-weekday rule fixed and relative days added, HeidelTime
(news mode, with TreeTagger and without), and, with ``--llm``, the model on the vLLM server.

    python scripts/47_temporal_benchmark.py
    python scripts/47_temporal_benchmark.py --llm                 # server must be up
    python scripts/47_temporal_benchmark.py --llm --api-base http://127.0.0.1:8000/v1

Writes ``outputs/temporal_benchmark_report.md`` (counts only, no text) and
caches HeidelTime and LLM answers under ``data/interim/``.
"""

from __future__ import annotations

import argparse
import datetime as dt

import pandas as pd

import _bootstrap  # noqa: F401

from tornado_dataset import config
from tornado_dataset.text import silver_slice, temporal

REPORT = config.OUTPUT_DIR / "temporal_benchmark_report.md"
LLM_CACHE = config.DATA_DIR / "interim" / "llm_cache_temporal.jsonl"
STRAIGHT = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})
LAG_BANDS = [(-10**6, 1, "0–1 d"), (2, 7, "2–7 d"), (8, 30, "8–30 d"),
             (31, 365, "31–365 d"), (366, 10**6, "> 1 y")]


def delta(day: dt.date, first: dt.date, last: dt.date) -> int:
    if first <= day <= last:
        return 0
    return min(abs((day - first).days), abs((day - last).days))


def score(found: list, first: dt.date, last: dt.date) -> dict:
    days = sorted({d for d, _, _ in found})
    if not days:
        return {"any": False, "d0": False, "d1": False, "d7": False, "wrong_only": False,
                "n_days": 0, "n_close": 0}
    best = min(delta(d, first, last) for d in days)
    return {"any": True, "d0": best == 0, "d1": best <= 1, "d7": best <= 7, "wrong_only": best > 1,
            "n_days": len(days), "n_close": sum(delta(d, first, last) <= 1 for d in days)}


def mcnemar(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value from the discordant counts."""
    from math import comb
    n, k = b + c, min(b, c)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def lag_band(published: dt.date, first: dt.date) -> str:
    days = (published - first).days
    return next(label for low, high, label in LAG_BANDS if low <= days <= high)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--llm", action="store_true", help="also run the LLM arm")
    parser.add_argument("--api-base", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--workers", type=int, default=4, help="parallel HeidelTime JVMs")
    args = parser.parse_args()

    rows = silver_slice.load("validation")
    n_all = len(rows)
    rows = rows[rows.published.notna() & rows.first_date.notna()].reset_index(drop=True)
    texts, head_end = [], []
    for r in rows.itertuples():
        head = f"{r.title}\n\n{r.lead}"
        # Curly apostrophes and quotes become straight ones (same length, so offsets
        # hold): HeidelTime's TreeTagger tokenisation misses "Saturday’s" otherwise.
        texts.append(f"{head}\n\n{r.rest}".translate(STRAIGHT))
        head_end.append(len(head))
    items = list(zip(texts, rows.published))

    systems: dict[str, list] = {
        "regex (linker now)": [temporal.regex_v1(t, p) for t, p in items],
        "regex, fixed": [temporal.regex_v2(t, p) for t, p in items],
    }
    if temporal.heideltime_available():
        ht = temporal.heideltime(items, pos="treetagger", workers=args.workers)
        systems["HeidelTime + TreeTagger"] = ht
        systems["HeidelTime, no POS"] = temporal.heideltime(items, pos="no", workers=args.workers)
    else:
        print("HeidelTime not installed under local/tools — skipped")
    llm_note = "LLM arm not run (needs the vLLM server: `--llm`)."
    if args.llm:
        from tornado_dataset.llm import LLMClient
        kw = {"api_base": args.api_base} if args.api_base else {}
        client = LLMClient(model=args.model, cache_path=LLM_CACHE, **kw)
        thinker = LLMClient(model=client.model, cache_path=LLM_CACHE, thinking=True, concurrency=8, **kw)
        short = client.model.split("/")[-1]
        notes = []
        for c, variant, label, max_tokens in ((client, "plain", "", 1500),
                                              (client, "calendar", ", calendar", 3000),
                                              (thinker, "plain", ", thinking", 6000)):
            answers = temporal.llm_dates(c, items, prompt=variant, max_tokens=max_tokens)
            failed = sum(a is None for a in answers)
            name = f"LLM ({short}{label})"
            systems[name] = [a or [] for a in answers]
            notes.append(f"{failed} failed calls for {name}")
        llm_note = (f"LLM: `{client.model}`, temperature 0; " + ", ".join(notes)
                    + " (failed calls count as no dates). *calendar* lists the week up to the publication "
                    "date with weekdays, says to anchor on the publication date, and asks for each distinct "
                    "expression once (`temporal.LLM_PROMPT_CAL`); *thinking* is the plain prompt with Qwen3's "
                    "reasoning on.")

    lags = [lag_band(p, f) for p, f in zip(rows.published, rows.first_date)]
    results = []
    for name, per_article in systems.items():
        for i, found in enumerate(per_article):
            first, last = rows.true_dates[i][0], rows.true_dates[i][-1]
            for zone, keep in (("headline + lead", lambda f, i=i: f[1] < head_end[i]),
                               ("whole text", lambda f: True)):
                s = score([f for f in found if keep(f)], first, last)
                results.append({"system": name, "zone": zone, "lag": lags[i],
                                "level": rows.link_level[i], **s})
    res = pd.DataFrame(results)

    def pct(s: pd.Series) -> str:
        return f"{100 * s.mean():.0f}%"

    n = len(rows)
    lines = ["# Temporal tagging benchmark: regex, HeidelTime, LLM (stage 47)", "",
             f"Silver validation slice (stage 45): {n} of {n_all} articles have a publication "
             f"date and take part ({(rows.link_level == 'hazard').sum()} tornado-level, "
             f"{(rows.link_level == 'episode').sum()} episode-level). Truth: the local start dates "
             "of the target's tornadoes; δ is the distance from the closest named day to that "
             "interval. " + llm_note, ""]
    for zone in ("headline + lead", "whole text"):
        z = res[res.zone == zone]
        lines += [f"## {zone}", "",
                  "| system | any day | δ = 0 | δ ≤ 1 | δ ≤ 7 | wrong only | days per article | day precision |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for name in systems:
            g = z[z.system == name]
            prec = g.n_close.sum() / max(1, g.n_days.sum())
            lines.append(f"| {name} | {pct(g['any'])} | {pct(g.d0)} | {pct(g.d1)} | {pct(g.d7)} "
                         f"| {pct(g.wrong_only)} | {g.n_days.mean():.1f} | {100 * prec:.0f}% |")
        lines.append("")
    lines += ["## δ = 0 by publication lag (whole text)", "",
              "| system | " + " | ".join(f"{b} (n={lags.count(b)})" for _, _, b in LAG_BANDS
                                      if lags.count(b)) + " |",
              "|---|" + "---:|" * sum(1 for _, _, b in LAG_BANDS if lags.count(b))]
    z = res[res.zone == "whole text"]
    for name in systems:
        cells = [pct(z[(z.system == name) & (z.lag == b)].d0) for _, _, b in LAG_BANDS if lags.count(b)]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "## Paired comparison (whole text, δ = 0)", ""]
    for base_name in ("regex, fixed", "HeidelTime + TreeTagger"):
        if base_name not in systems:
            continue
        base = z[z.system == base_name].d0.to_numpy()
        for name in systems:
            if name == base_name or (base_name != "regex, fixed" and not name.startswith("LLM")):
                continue
            other = z[z.system == name].d0.to_numpy()
            win, loss = int((other & ~base).sum()), int((base & ~other).sum())
            lines.append(f"- {name} vs {base_name}: δ = 0 only for {name} in {win} articles, "
                         f"only for {base_name} in {loss} (exact McNemar p = {mcnemar(win, loss):.2f}).")
    lines.append("")
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
