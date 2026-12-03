"""Tuned settings per extractor model, and the selection rules of R4 (docs/LOCREF.md).

Every model of the comparison is tuned twice, without and with the few-shot examples: as
``<model>+k0`` and ``<model>+k3``. Both go through the same stages, in this order::

    calibrate (64) → members (67) → voting (68) → stack (68) → escalation (68)

Each stage writes what it chose to ``resources/tuned/<model>_k0.json`` (or ``_k3``), and the next
stage reads it from there, so no value is copied by hand. A stage sees only the choices of the
stages before it, and running one again removes the choices of every later stage, which were made
on top of the old one. ``68 fewshot`` then decides for all models together which version is used
(decision 28, ``resources/tuned/fewshot.json``); from there on, ``<model>`` alone means that version.
The files are part of the release: they are committed.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from . import settings as _settings, stats as st
from .experiments import slug, split_version, write_json

STAGES = ("calibrate", "members", "voting", "stack", "escalation")
FEWSHOT_K = 3                          # R3.3 and R3.7: three examples or none, nothing in between
# Categories the NER members cannot detect (guide D6): the one on/off option of R4.2.
LLM_ALONE_CATEGORIES = ("address", "postal_code", "highway_exit")


def path(model: str) -> Path:
    return _settings.RESOURCES / "tuned" / f"{slug(model)}.json"


def fewshot_path() -> Path:
    return _settings.RESOURCES / "tuned" / "fewshot.json"


def versions(model: str) -> list[str]:
    return [f"{model}+k{k}" for k in (0, FEWSHOT_K)]


def version(model: str) -> str:
    """The version ``model`` stands for: itself if it names one, else the one the joint decision
    chose; unchanged before that decision."""
    if split_version(model)[1] is None and fewshot_path().exists():
        return f"{model}+k{json.loads(fewshot_path().read_text(encoding='utf-8'))['k']}"
    return model


def stages(model: str) -> dict[str, dict[str, Any]]:
    p = path(version(model))
    return json.loads(p.read_text(encoding="utf-8"))["stages"] if p.exists() else {}


def missing(model: str, before: str | None = None) -> list[str]:
    """The stages (all, or those before ``before``) that have not been run for this model."""
    if split_version(version(model))[1] is None:
        return [f"the joint few-shot decision (68 fewshot; or name a version: {' or '.join(versions(model))})"]
    need = STAGES[:STAGES.index(before)] if before else STAGES
    done = stages(model)
    return [x for x in need if x not in done]


def apply(s: "_settings.Settings", model: str | None, before: str | None = None
          ) -> "_settings.Settings":
    """The settings tuned for ``model``: all stages, or only those before ``before``."""
    if not model:
        return s
    use = STAGES[:STAGES.index(before)] if before else STAGES
    done = stages(model)
    model = version(model)
    served, k = split_version(model)
    over: dict[str, Any] = {"vote.calibration": f"calibration_{slug(model)}.json",
                            "llm.extractor_model": served, "llm.adjudicator_model": served}   # R2
    if k is not None:
        over["extractor.n_fewshot"] = k
    for x in use:
        over.update(done.get(x, {}).get("settings", {}))
    return s.with_overrides(over)


def record(model: str, stage: str, chosen: dict[str, Any], why: dict[str, Any]) -> Path:
    """Store a stage's choice; later stages were tuned on top of the old one and are removed, and
    so is the joint few-shot decision."""
    done = stages(model)
    keep = {x: done[x] for x in STAGES[:STAGES.index(stage)] if x in done}
    keep[stage] = {"settings": chosen, "why": why}
    fewshot_path().unlink(missing_ok=True)
    p = path(model)
    write_json(p, {"model": model, "stages": keep})
    return p


# ── selection rules ────────────────────────────────────────────────────────
def score(res: dict[str, Any], metric: str = "f1") -> float:
    """R4.2: strict toponym F1 + strict description F1 (an undefined F1 counts as 0)."""
    v = [res[level][metric] for level in ("toponym", "description")]
    return sum(0.0 if x is None or math.isnan(x) else x for x in v)


def best_point(points: Sequence[dict[str, Any]], defaults: dict[str, Any],
               metric: str = "f1") -> int:
    """R4.2: the index of the best score; equal scores go to the point that changes the fewest
    defaults, then to the first. ``points`` hold ``settings`` and the results per level."""
    def key(i: int):
        x = points[i]["settings"]
        return (-score(points[i], metric), sum(x[k] != defaults[k] for k in x), i)
    return min(range(len(points)), key=key)


def joint_fewshot(counts: dict[str, dict[int, dict[str, list[st.Counts]]]], unusable: dict[int, int],
                  level: float, n_boot: int, seed: int) -> dict[str, Any]:
    """Decision 28: are the few-shot examples used, for all models alike?

    ``counts[model][k]`` holds the tuned system's per-article counts per level. The examples are
    used if the average score of the models is higher with them and all models together give no
    more unusable answers (``unusable`` per k). The interval and p-value are only reported; every
    model sees the same resampled articles."""
    ks, levels = (0, FEWSHOT_K), ("toponym", "description")
    f1 = lambda c: st.prf(*(sum(x[i] for x in c) for i in range(3)))[2]
    point = {m: {k: score({x: {"f1": f1(v[k][x])} for x in levels}) / 2 for k in ks} for m, v in counts.items()}
    mean = {k: sum(p[k] for p in point.values()) / len(point) for k in ks}
    dist = st.macro_bootstrap({f"{m}+k{k}": v[k] for m, v in counts.items() for k in ks},
                              {x: "f1" for x in levels}, n_boot, seed)
    diffs = {m: dist[f"{m}+k{FEWSHOT_K}"] - dist[f"{m}+k0"] for m in counts}
    diffs["mean"] = sum(diffs.values()) / len(counts)
    q = 50 * (1 - level)
    test = {m: {"diff": (point[m] if m in point else mean)[FEWSHOT_K] - (point[m] if m in point else mean)[0],
                "lo": float(np.percentile(d, q)), "hi": float(np.percentile(d, 100 - q)),
                "p": st.bootstrap_p(d)} for m, d in diffs.items()}
    use = mean[FEWSHOT_K] > mean[0] and unusable[FEWSHOT_K] <= unusable[0]
    return {"k": FEWSHOT_K if use else 0, "scores": point, "mean": mean, "unusable": unusable, "test": test}


def category_weights(k: float, w_llm: float, alone: bool) -> dict[str, float]:
    """The LLM's category weights: 1, or just enough for the LLM alone to reach ``k``."""
    w = max(1.0, k / w_llm) if alone else 1.0
    return {f"vote.category_weights.{c}": w for c in LLM_ALONE_CATEGORIES}


def keep_component(counts: Sequence[dict[str, list[st.Counts]]], best: int, alpha: float,
                   n_boot: int, seed: int) -> dict[str, Any]:
    """R4.3: is point ``best`` significantly better than point 0 (without the component)?

    ``counts[i]`` holds the per-article counts per level. Paired bootstrap over articles,
    Holm-corrected over every point with the component, so that picking the best of them
    and testing it on the same articles is accounted for."""
    if best == 0:
        return {"use": False, "diff": 0.0, "p_holm": 1.0}
    levels = [x for x in ("toponym", "description") if counts[0][x]]
    systems = {str(i): {x: c[x] for x in levels} for i, c in enumerate(counts)}
    dist = st.macro_bootstrap(systems, {x: "f1" for x in levels}, n_boot, seed)
    c = st.macro_compare(dist, "0", alpha, 1 - alpha)[str(best)]      # point 0 minus the best
    return {"use": bool(c["holm"]["reject"] and c["diff"] < 0), "diff": 0.0 - c["diff"],
            "p_holm": float(c["holm"]["p_holm"])}
