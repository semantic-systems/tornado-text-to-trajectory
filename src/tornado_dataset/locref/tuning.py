"""Tuned settings per extractor model, and the selection rules of R4 (docs/LOCREF.md).

Every model of the comparison is tuned by the same stages, in this order::

    fewshot (66) → calibrate (64) → members (67) → voting (68) → stack (68) → escalation (68)

Each stage writes what it chose to ``resources/tuned/<model>.json``, and the next stage reads
it from there, so no value is copied by hand. A stage sees only the choices of the stages
before it, and running one again removes the choices of every later stage, which were made
on top of the old one. The file is part of the release: it is committed, and its checksum is
in every output's provenance (``Settings.provenance``).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Sequence

from . import settings as _settings, stats as st
from .experiments import slug, write_json

STAGES = ("fewshot", "calibrate", "members", "voting", "stack", "escalation")
FEWSHOT_K = 3                          # R3.3 and R3.7: three examples or none, nothing in between
# Categories the NER members cannot detect (guide D6): the one on/off option of R4.2.
LLM_ALONE_CATEGORIES = ("address", "postal_code", "highway_exit")


def path(model: str) -> Path:
    return _settings.RESOURCES / "tuned" / f"{slug(model)}.json"


def stages(model: str) -> dict[str, dict[str, Any]]:
    p = path(model)
    return json.loads(p.read_text(encoding="utf-8"))["stages"] if p.exists() else {}


def missing(model: str, before: str | None = None) -> list[str]:
    """The stages (all, or those before ``before``) that have not been run for this model."""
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
    over: dict[str, Any] = {"vote.calibration": f"calibration_{slug(model)}.json",
                            "llm.extractor_model": model, "llm.adjudicator_model": model}   # R2
    for x in use:
        over.update(done.get(x, {}).get("settings", {}))
    return s.with_overrides(over)


def record(model: str, stage: str, chosen: dict[str, Any], why: dict[str, Any]) -> Path:
    """Store a stage's choice; later stages were tuned on top of the old one and are removed."""
    done = stages(model)
    keep = {x: done[x] for x in STAGES[:STAGES.index(stage)] if x in done}
    keep[stage] = {"settings": chosen, "why": why}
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


def keep_fewshot(unusable: dict[int, int], diff: float, p: float, alpha: float) -> bool:
    """R3.6: use the examples only if F1 is significantly higher with them and they lead to no
    more unusable answers (invalid, cut off, or without confidences). ``unusable`` is per k."""
    return unusable[FEWSHOT_K] <= unusable[0] and diff > 0 and p < alpha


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
