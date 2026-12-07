"""D6 — the rule vote compared with stacking on cluster features fixed in advance.

The stacker replaces only the accept/reject decision of a *toponym* cluster
(level 1 of the vote); descriptions keep their rule (step 4), because NER
members do not propose descriptions and the features below would be constant.

Features (fixed before any stacker is fitted; guide §3, D6)
    found_<source>   one per active member and the LLM: proposed the span
    llm_conf         the LLM's calibrated span confidence (raw if uncalibrated), 0 if absent
    llm_conf_absent  1 when the LLM proposed nothing or gave no confidence
    length           characters of the span
    cat_<category>   the LLM's category, one-hot (TOPONYM_CATEGORIES + none)

A cluster is one exact span and the voters that proposed it (decision 29).

Label: the span equals a gold span of the dataset's scoring view (strict), so the stacker optimises
the same quantity the strict score counts. A name inside a longer gold span has no label: the dataset
does not say whether it is right.

Models: logistic regression (L2, Newton's method, implemented here so it adds no
dependency), TabPFN-3.5 (``tabpfn``) and TabICLv2 (``tabicl``), both through
their scikit-learn interface; the two foundation models are optional imports and
are reported as unavailable when their package is missing. Licences (guide §8):
TabPFN-3.5 weights are for research and internal evaluation only and its outputs
may not be used commercially; TabICLv2 is BSD 3-Clause.

Evaluation: ``cross_fit``, with article-grouped folds; ``scripts/68_tune_locref.py stack`` makes one
decision for all models (decision 33).
"""

from __future__ import annotations

import random
from typing import Sequence

import numpy as np

from .datasets import TOPONYM_CATEGORIES

MODELS = ("logreg", "tabpfn", "tabicl")


def features(d, sources: Sequence[str]) -> list[float]:
    found = {c["source"] for c in d.candidates}
    conf = d.calibrated if d.calibrated is not None else d.confidence
    cats = {c: 0.0 for c in (*TOPONYM_CATEGORIES, "none")}
    cats[d.category if d.category in cats else "none"] = 1.0
    return ([float(s in found) for s in sources]
            + [float(conf or 0.0), float(conf is None or "llm" not in found), float(d.end - d.start)]
            + list(cats.values()))


# ── models ─────────────────────────────────────────────────────────────────
class LogReg:
    """L2-regularised logistic regression, Newton–Raphson on standardised features."""

    def __init__(self, l2: float = 1.0, iters: int = 50):
        self.l2, self.iters = l2, iters

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LogReg":
        self.mu = X.mean(0)
        self.sd = X.std(0)
        self.sd[self.sd == 0] = 1.0
        Z = np.hstack([np.ones((len(X), 1)), (X - self.mu) / self.sd])
        w = np.zeros(Z.shape[1])
        R = self.l2 * np.eye(Z.shape[1])
        R[0, 0] = 0.0
        for _ in range(self.iters):
            p = 1.0 / (1.0 + np.exp(-Z @ w))
            g = Z.T @ (p - y) + R @ w
            H = (Z * (p * (1 - p))[:, None]).T @ Z + R
            step = np.linalg.solve(H, g)
            w -= step
            if np.abs(step).max() < 1e-8:
                break
        self.w = w
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        Z = np.hstack([np.ones((len(X), 1)), (X - self.mu) / self.sd])
        p = 1.0 / (1.0 + np.exp(-Z @ self.w))
        return np.column_stack([1 - p, p])

def make(kind: str, seed: int):
    """A fresh classifier, or ImportError for an optional model that is not installed."""
    if kind == "logreg":
        return LogReg()
    if kind == "tabpfn":
        from tabpfn import TabPFNClassifier          # optional; licence: research use only
        return TabPFNClassifier(random_state=seed)
    if kind == "tabicl":
        from tabicl import TabICLClassifier          # optional; BSD 3-Clause
        return TabICLClassifier(random_state=seed)
    raise ValueError(kind)


def _fit(kind: str, X: np.ndarray, y: np.ndarray, seed: int):
    m = make(kind, seed)
    if len(set(y.tolist())) < 2:                     # one class only: constant predictor
        return _Const(float(y.mean()) if len(y) else 0.0)
    return m.fit(X, y)


class _Const:
    def __init__(self, p: float):
        self.p = p

    def predict_proba(self, X):
        return np.column_stack([np.full(len(X), 1 - self.p), np.full(len(X), self.p)])


def best_threshold(p: np.ndarray, y: np.ndarray, n_gold: int) -> float:
    """F1-best acceptance threshold, counting gold spans no cluster can reach as misses."""
    best_t, best_f = 0.5, -1.0
    for t in np.unique(np.concatenate([p, [0.5]])):
        acc = p >= t
        tp = int((acc & (y == 1)).sum())
        fp = int((acc & (y == 0)).sum())
        fn = n_gold - tp
        f = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
        if f > best_f:
            best_t, best_f = float(t), f
    return best_t


def folds_of(doc_ids: Sequence[str], k: int, seed: int) -> dict[str, int]:
    docs = sorted(set(doc_ids))
    random.Random(seed).shuffle(docs)
    return {d: i % k for i, d in enumerate(docs)}


def cross_fit(kind: str, rows: Sequence[tuple[str, list[float], int]], n_gold: dict[str, int],
              k: int, seed: int) -> list[tuple[float, bool]] | None:
    """Probability and decision per row, or None if the model's package is missing.

    ``rows``: (article, features, label); ``n_gold``: gold spans per article, of all articles. A row
    with label -1 is decided but not learned from. Every row is decided by a model that never saw
    its article, with the threshold that is best for F1 on the articles the model did see; their
    probabilities are cross-fitted as well, because a model is too sure about its own examples."""
    try:
        make(kind, seed)
    except ImportError:
        return None
    fold = folds_of(list(n_gold), k, seed)
    X, y = np.array([r[1] for r in rows], dtype=float), np.array([r[2] for r in rows], dtype=int)
    f = np.array([fold[r[0]] for r in rows])

    def prob(seen: np.ndarray, new: np.ndarray) -> np.ndarray:
        seen = seen & (y >= 0)
        return _fit(kind, X[seen], y[seen], seed).predict_proba(X[new])[:, 1] if new.any() else np.zeros(0)

    out: list[tuple[float, bool]] = [(0.0, False)] * len(rows)
    for i in range(k):
        inner = np.zeros(len(rows))
        for j in set(range(k)) - {i}:
            inner[f == j] = prob((f != i) & (f != j), f == j)
        seen = (f != i) & (y >= 0)
        thr = best_threshold(inner[seen], y[seen], sum(n for d, n in n_gold.items() if fold[d] != i))
        for row, p in zip(np.flatnonzero(f == i), prob(f != i, f == i)):
            out[row] = (float(p), bool(p >= thr))
    return out
