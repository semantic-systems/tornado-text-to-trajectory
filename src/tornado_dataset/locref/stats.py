"""Statistics of the evaluation protocol (guide §5, D10).

* 95% intervals and paired differences by **bootstrap over articles**
  (mentions within an article are not independent);
* **McNemar's test** on mention-level decisions for paired system comparisons
  (Gritta et al. 2020): exact binomial when there are fewer than 25 discordant
  units, χ² with continuity correction otherwise;
* **Holm** correction across the planned comparisons, α = 0.01;
* **Cohen's kappa** for labels on matched spans.
"""

from __future__ import annotations

import math
from typing import Sequence

Counts = tuple[float, float, float]    # tp, fp, fn (fractional under the survey's half-credit rule)


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else float("nan")
    r = tp / (tp + fn) if tp + fn else float("nan")
    f = 2 * p * r / (p + r) if tp and (p + r) else (0.0 if (tp + fp + fn) else float("nan"))
    return p, r, f


def fbeta(tp: int, fp: int, fn: int, beta: float = 1.0) -> float:
    b2 = beta * beta
    denom = (1 + b2) * tp + b2 * fn + fp
    return (1 + b2) * tp / denom if denom else float("nan")


def _resampled_sums(counts: Sequence[Counts], n: int, seed: int) -> "np.ndarray":
    """(n, 3) array of tp, fp, fn summed over n article resamples (vectorised)."""
    import numpy as np
    arr = np.asarray(counts, dtype=np.float64).reshape(-1, 3)
    rng = np.random.default_rng(seed)
    out = np.empty((n, 3), dtype=np.float64)
    k = len(arr)
    step = max(1, 2_000_000 // max(k, 1))
    for a in range(0, n, step):
        b = min(n, a + step)
        idx = rng.integers(0, k, size=(b - a, k))
        out[a:b] = arr[idx].sum(axis=1)
    return out


def _stat_vec(sums, which: str):
    import numpy as np
    tp, fp, fn = (sums[:, 0].astype(float), sums[:, 1].astype(float), sums[:, 2].astype(float))
    with np.errstate(divide="ignore", invalid="ignore"):
        p = tp / (tp + fp)
        r = tp / (tp + fn)
        f = 2 * tp / (2 * tp + fp + fn)
    return {"precision": p, "recall": r, "f1": f}[which]


def bootstrap(counts: Sequence[Counts], n: int, seed: int, which: str = "f1",
              level: float = 0.95) -> tuple[float, float]:
    """Percentile interval (default 95 %) of a micro-averaged P, R or F1, resampling articles."""
    import numpy as np
    if not counts:
        return float("nan"), float("nan")
    v = _stat_vec(_resampled_sums(counts, n, seed), which)
    v = v[~np.isnan(v)]
    if not len(v):
        return float("nan"), float("nan")
    q = 50 * (1 - level)
    return float(np.percentile(v, q)), float(np.percentile(v, 100 - q))


def bootstrap_p(diffs: "np.ndarray") -> float:
    """Two-sided bootstrap p of "no difference". One is added to the count and to the number of
    resamples (Davison & Hinkley 1997, §4.2), so p is never 0."""
    k = min(int((diffs <= 0).sum()), int((diffs >= 0).sum()))
    return min(1.0, 2 * (k + 1) / (len(diffs) + 1))


def paired_bootstrap(a: Sequence[Counts], b: Sequence[Counts], n: int, seed: int,
                     which: str = "f1", level: float = 0.95) -> dict[str, float]:
    """Difference stat(a) − stat(b), the same article resamples for both systems."""
    import numpy as np
    if len(a) != len(b):
        raise ValueError("paired bootstrap needs the same articles for both systems")
    k = len(a)
    rng = np.random.default_rng(seed)
    A = np.asarray(a, dtype=np.float64).reshape(-1, 3)
    B = np.asarray(b, dtype=np.float64).reshape(-1, 3)
    diffs = np.empty(n)
    step = max(1, 2_000_000 // max(k, 1))
    for s0 in range(0, n, step):
        s1 = min(n, s0 + step)
        idx = rng.integers(0, k, size=(s1 - s0, k))
        diffs[s0:s1] = _stat_vec(A[idx].sum(axis=1), which) - _stat_vec(B[idx].sum(axis=1), which)
    point = float(_stat_vec(A.sum(axis=0, keepdims=True), which)[0]
                  - _stat_vec(B.sum(axis=0, keepdims=True), which)[0])
    diffs = diffs[~np.isnan(diffs)]
    p = bootstrap_p(diffs)
    q = 50 * (1 - level)
    return {"diff": point, "lo": float(np.percentile(diffs, q)),
            "hi": float(np.percentile(diffs, 100 - q)), "p_bootstrap": p,
            "level": level}


def macro_bootstrap(systems: dict[str, dict[str, Sequence[Counts]]], which: dict[str, str],
                    n: int, seed: int) -> dict[str, "np.ndarray"]:
    """Bootstrap distribution of a macro mean over datasets, for several systems at once.

    ``systems[system][dataset]`` holds one (tp, fp, fn) per article, in the same article order
    for every system; ``which[dataset]`` names the dataset's measure ("f1", or "recall" for
    partial gold). Articles are resampled within each dataset (stratified), and every
    system sees the same resamples, so differences between systems are paired. Returns, per
    system, the n resampled macro means (a resample in which a dataset's measure is
    undefined is dropped for all systems)."""
    import numpy as np
    names = list(systems)
    datasets = list(which)
    rng = np.random.default_rng(seed)
    per = {s: np.zeros(n) for s in names}
    valid = np.ones(n, dtype=bool)
    for d in datasets:
        k = len(systems[names[0]][d])
        if any(len(systems[s][d]) != k for s in names):
            raise ValueError(f"{d}: systems are not scored on the same articles")
        arrs = {s: np.asarray(systems[s][d], dtype=np.float64).reshape(-1, 3) for s in names}
        step = max(1, 2_000_000 // max(k, 1))
        for s0 in range(0, n, step):
            s1 = min(n, s0 + step)
            idx = rng.integers(0, k, size=(s1 - s0, k))
            for s in names:
                v = _stat_vec(arrs[s][idx].sum(axis=1), which[d])
                valid[s0:s1] &= ~np.isnan(v)
                per[s][s0:s1] += np.nan_to_num(v)
    return {s: per[s][valid] / len(datasets) for s in names}


def macro_compare(dist: dict[str, "np.ndarray"], best: str, alpha: float, level: float,
                  point: dict[str, float] | None = None) -> dict[str, dict[str, float]]:
    """Paired differences best − other from :func:`macro_bootstrap`, two-sided bootstrap p,
    Holm-corrected over the others at ``alpha``; an interval at ``level``."""
    import numpy as np
    q = 50 * (1 - level)
    out, pvals = {}, {}
    for s, v in dist.items():
        if s == best:
            continue
        d = dist[best] - v
        p = bootstrap_p(d)
        diff = point[best] - point[s] if point else float(d.mean())
        out[s] = {"diff": float(diff), "lo": float(np.percentile(d, q)),
                  "hi": float(np.percentile(d, 100 - q)), "p_bootstrap": p}
        pvals[s] = p
    for s, h in holm(pvals, alpha).items():
        out[s]["holm"] = h
    return out


def mcnemar(a_correct: Sequence[bool], b_correct: Sequence[bool]) -> dict[str, float]:
    b = sum(1 for x, y in zip(a_correct, b_correct) if x and not y)
    c = sum(1 for x, y in zip(a_correct, b_correct) if y and not x)
    n = b + c
    if n == 0:
        return {"b": b, "c": c, "p": 1.0, "method": "none"}
    if n < 25:
        k = min(b, c)
        p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
        return {"b": b, "c": c, "p": min(1.0, 2 * p), "method": "exact"}
    chi2 = (abs(b - c) - 1) ** 2 / n
    p = math.erfc(math.sqrt(chi2 / 2))         # survival function of χ²(1)
    return {"b": b, "c": c, "chi2": chi2, "p": p, "method": "chi2_cc"}


def holm(pvalues: dict[str, float], alpha: float) -> dict[str, dict[str, float | bool]]:
    order = sorted(pvalues, key=lambda k: pvalues[k])
    m = len(order)
    out: dict[str, dict[str, float | bool]] = {}
    running = 0.0
    stop = False
    for i, k in enumerate(order):
        adj = min(1.0, (m - i) * pvalues[k])
        running = max(running, adj)
        reject = (not stop) and pvalues[k] <= alpha / (m - i)
        if not reject:
            stop = True
        out[k] = {"p": pvalues[k], "p_holm": running, "reject": reject}
    return out


def cohen_kappa(a: Sequence[str], b: Sequence[str]) -> float:
    n = len(a)
    if n == 0:
        return float("nan")
    labels = sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((sum(x == l for x in a) / n) * (sum(y == l for y in b) / n) for l in labels)
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def macro_f1(gold: Sequence[str], pred: Sequence[str], labels: Sequence[str]) -> float:
    fs = []
    for l in labels:
        tp = sum(g == l and p == l for g, p in zip(gold, pred))
        fp = sum(g != l and p == l for g, p in zip(gold, pred))
        fn = sum(g == l and p != l for g, p in zip(gold, pred))
        f = prf(tp, fp, fn)[2]
        if not math.isnan(f):
            fs.append(f)
    return sum(fs) / len(fs) if fs else float("nan")
