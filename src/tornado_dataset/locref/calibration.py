"""Confidence calibration (D4) and expected calibration error (guide §5).

The raw confidence of an LLM span is a geometric-mean token probability, which
is not a probability that the span is correct. An isotonic map (pool adjacent
violators) fitted on development data turns it into one; τ in step 4 and the
ECE in the results are read on the calibrated scale. The map is fitted per
level (toponym, description) because the two differ in base rate.
"""

from __future__ import annotations

import bisect
import json
from pathlib import Path
from typing import Sequence


def fit_isotonic(x: Sequence[float], y: Sequence[int]) -> dict[str, list[float]]:
    """Non-decreasing step function from scores to observed precision (PAV). Equal scores are
    pooled first: many confidences are exactly 1.0, and they must all get the same precision."""
    ties: dict[float, list[float]] = {}
    for xi, yi in zip(x, y):
        t = ties.setdefault(xi, [0.0, 0.0])
        t[0] += yi
        t[1] += 1
    blocks: list[list[float]] = []          # [sum_y, count, max_x]
    for xi in sorted(ties):
        blocks.append([*ties[xi], xi])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            s, n, mx = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += n
            blocks[-1][2] = mx
    return {"x": [b[2] for b in blocks], "y": [b[0] / b[1] for b in blocks],
            "n": [int(b[1]) for b in blocks]}


def apply(curve: dict[str, list[float]] | None, score: float | None) -> float | None:
    if score is None:
        return None
    if not curve or not curve.get("x"):
        return score
    i = bisect.bisect_left(curve["x"], score)
    return curve["y"][min(i, len(curve["y"]) - 1)]


def ece(conf: Sequence[float], correct: Sequence[int], bins: int = 10) -> dict[str, float]:
    """Expected calibration error with equal-width bins; also the maximum gap."""
    n = len(conf)
    if n == 0:
        return {"ece": float("nan"), "mce": float("nan"), "n": 0}
    total, worst = 0.0, 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, c in enumerate(conf) if (lo <= c < hi) or (b == bins - 1 and c == 1.0)]
        if not idx:
            continue
        acc = sum(correct[i] for i in idx) / len(idx)
        avg = sum(conf[i] for i in idx) / len(idx)
        total += len(idx) / n * abs(acc - avg)
        worst = max(worst, abs(acc - avg))
    return {"ece": total, "mce": worst, "n": n}


def save(path: Path, maps: dict[str, dict[str, list[float]]], meta: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"maps": maps, "meta": meta}, indent=1), encoding="utf-8")


def load(path: Path | None) -> dict[str, dict[str, list[float]]]:
    if path is None or not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))["maps"]
