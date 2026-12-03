"""D6 — the rule vote compared with stacking on cluster features fixed in advance.

The stacker replaces only the accept/reject decision of a *toponym* cluster
(level 1 of the vote); descriptions keep their rule (step 4), because NER
members do not propose descriptions and the features below would be constant.

Features (fixed before any stacker is fitted; guide §3, D6)
    found_<source>   one per active member and the LLM: proposed a span in the cluster
    llm_conf         the LLM's calibrated span confidence (raw if uncalibrated), 0 if absent
    llm_conf_absent  1 when the LLM proposed nothing or gave no confidence
    length           characters of the cluster's chosen span
    cat_<category>   the LLM's category, one-hot (TOPONYM_CATEGORIES + none)
    overlap          mean character IoU of the cluster's candidate spans with its chosen span
    n_boundaries     number of distinct candidate boundaries

Label: the cluster's chosen span equals a gold span of the dataset's scoring
view (strict), so the stacker optimises the same quantity the strict score counts.

Models: logistic regression (L2, Newton's method, implemented here so it adds no
dependency), TabPFN-3.5 (``tabpfn``) and TabICLv2 (``tabicl``), both through
their scikit-learn interface; the two foundation models are optional imports and
are reported as unavailable when their package is missing. Licences (guide §8):
TabPFN-3.5 weights are for research and internal evaluation only and its outputs
may not be used commercially; TabICLv2 is BSD 3-Clause.

Evaluation: cross-fitting over articles (``folds`` article-grouped folds, seeded):
every development article is decided by a stacker fitted on the other folds.
The decision threshold is the F1-best probability on the training folds. The rule
vote and every stacker are scored on the same articles, and compared by paired
bootstrap over articles. Decision rule, fixed in advance:

* a stacker *beats* the rule vote when the 95% paired-bootstrap interval of its
  F1 minus the rule vote's F1 lies entirely above zero (strict match);
* among winning stackers the simplest is kept (logistic regression, then
  TabICLv2, then TabPFN-3.5, whose licence also restricts use); a more complex
  winner replaces it only if it beats it by the same criterion.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np

from .datasets import TOPONYM_CATEGORIES

MODELS = ("logreg", "tabpfn", "tabicl")


def feature_names(sources: Sequence[str]) -> list[str]:
    return ([f"found_{s}" for s in sources] + ["llm_conf", "llm_conf_absent", "length"]
            + [f"cat_{c}" for c in (*TOPONYM_CATEGORIES, "none")] + ["overlap", "n_boundaries"])


def _iou(a: tuple[int, int], b: tuple[int, int]) -> float:
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    union = max(a[1], b[1]) - min(a[0], b[0])
    return inter / union if union else 0.0


def features(d, sources: Sequence[str]) -> list[float]:
    found = {c["source"] for c in d.candidates}
    conf = d.calibrated if d.calibrated is not None else d.confidence
    cats = {c: 0.0 for c in (*TOPONYM_CATEGORIES, "none")}
    cats[d.category if d.category in cats else "none"] = 1.0
    spans = [(c["start"], c["end"]) for c in d.candidates]
    overlap = sum(_iou(s, (d.start, d.end)) for s in spans) / len(spans) if spans else 1.0
    return ([float(s in found) for s in sources]
            + [float(conf or 0.0), float(conf is None or "llm" not in found), float(d.end - d.start)]
            + list(cats.values()) + [overlap, float(len(set(spans)))])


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

    def state(self) -> dict[str, Any]:
        return {"w": self.w.tolist(), "mu": self.mu.tolist(), "sd": self.sd.tolist(), "l2": self.l2}

    @classmethod
    def from_state(cls, st: dict[str, Any]) -> "LogReg":
        m = cls(st["l2"])
        m.w, m.mu, m.sd = (np.array(st[k]) for k in ("w", "mu", "sd"))
        return m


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


def cross_fit(kind: str, rows: Sequence[tuple[str, list[float], int]], n_gold_by_doc: dict[str, int],
              k: int, seed: int) -> dict[str, tuple[float, list[float]]] | None:
    """Out-of-fold probabilities: {doc_id: (threshold, [probability per row in order])}, or None
    if the model is unavailable. A cluster is accepted from the threshold on. rows: (doc_id,
    features, label)."""
    fold = folds_of([r[0] for r in rows], k, seed)
    X = np.array([r[1] for r in rows], dtype=float)
    y = np.array([r[2] for r in rows], dtype=int)
    f = np.array([fold[r[0]] for r in rows])
    prob, thr = np.zeros(len(rows)), np.zeros(len(rows))
    for i in range(k):
        tr, te = f != i, f == i
        if not te.any():
            continue
        try:
            m = _fit(kind, X[tr], y[tr], seed)
        except ImportError:
            return None
        p_tr = m.predict_proba(X[tr])[:, 1]
        docs_tr = {r[0] for r, keep in zip(rows, tr) if keep}
        thr[te] = best_threshold(p_tr, y[tr], sum(n_gold_by_doc.get(d, 0) for d in docs_tr))
        prob[te] = m.predict_proba(X[te])[:, 1]
    out: dict[str, tuple[float, list[float]]] = {}
    for r, t, p in zip(rows, thr, prob):
        out.setdefault(r[0], (float(t), []))[1].append(float(p))
    return out


# ── a fitted stacker in the pipeline (vote.method = "stack") ───────────────
def fit_final(kind: str, rows: Sequence[tuple[str, list[float], int]], n_gold: int, seed: int,
              sources: Sequence[str]) -> dict[str, Any]:
    X = np.array([r[1] for r in rows], dtype=float)
    y = np.array([r[2] for r in rows], dtype=int)
    m = _fit(kind, X, y, seed)
    thr = best_threshold(m.predict_proba(X)[:, 1], y, n_gold)
    state: dict[str, Any] = {"kind": kind, "threshold": thr, "sources": list(sources),
                             "features": feature_names(sources), "seed": seed}
    if kind == "logreg":
        state["model"] = m.state()
    else:                                            # in-context models: keep the training set
        state["X"], state["y"] = X.tolist(), y.tolist()
    return state


def save(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding="utf-8")


def dev_path(path: Path) -> Path:
    return path.with_suffix(".dev.json")


def save_dev(path: Path, state: dict[str, Any], rows: Sequence[tuple[str, list[float], int]],
             held_out: dict[str, tuple[float, list[float]]], others: Sequence[tuple[str, list[float]]]) -> None:
    """The stacker's probability for every development cluster, next to the stacker ``path``: from
    :func:`cross_fit` for the articles it was fitted on (``rows``), from the stacker itself for the
    clusters of the other datasets (``others``: document, features)."""
    docs = {k: {"threshold": thr, "clusters": []} for k, (thr, _) in held_out.items()}
    probs = {k: iter(p) for k, (_, p) in held_out.items()}
    for doc, x, _ in rows:
        docs[doc]["clusters"].append([x, next(probs[doc])])
    if others:
        p = load_model(state).predict_proba(np.array([x for _, x in others]))[:, 1]
        for (doc, x), q in zip(others, p):
            docs.setdefault(doc, {"threshold": state["threshold"], "clusters": []})["clusters"].append([x, float(q)])
    save(dev_path(path), {"sources": state["sources"], "docs": docs})


_dev: dict[tuple[str, int], Any] = {}


def load_dev(path: Path) -> Callable[[str], Callable[[Any], tuple[bool, float]]]:
    """A function document → stacker for a development article (as :func:`load` returns), from the
    saved probabilities. No model is needed, so escalation can be tuned while vLLM has the GPUs."""
    path = dev_path(path)
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _dev:
        st = json.loads(path.read_text(encoding="utf-8"))
        _dev[key] = (st["sources"], {k: (float(v["threshold"]), {tuple(x): p for x, p in v["clusters"]})
                                     for k, v in st["docs"].items()})
    sources, docs = _dev[key]

    def for_document(doc: str):
        thr, known = docs.get(doc, (0.5, {}))

        def decide(d) -> tuple[bool, float]:
            x = tuple(features(d, sources))
            if x not in known:
                raise KeyError(f"{doc}: {d.text!r} is not among the clusters of {path.name}: these settings "
                               "form other clusters than the stacker was fitted on (run 68 stack again)")
            return known[x] >= thr, known[x]
        decide.threshold = thr                        # type: ignore[attr-defined]
        return decide
    return for_document


def load_model(state: dict[str, Any]):
    if state["kind"] == "logreg":
        return LogReg.from_state(state["model"])
    return _fit(state["kind"], np.array(state["X"]), np.array(state["y"]), int(state["seed"]))


def load(path: Path) -> Callable[[Any], tuple[bool, float]]:
    """A function Decision → (accepted, probability) from a saved stacker."""
    st = json.loads(path.read_text(encoding="utf-8"))
    m = load_model(st)
    thr, sources = float(st["threshold"]), st["sources"]

    def decide(d) -> tuple[bool, float]:
        p = float(m.predict_proba(np.array([features(d, sources)]))[0, 1])
        return p >= thr, p
    decide.threshold = thr                            # type: ignore[attr-defined]
    return decide
