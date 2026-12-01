"""Article-level splits (D2, open question Q8).

Every dataset has a *split mode* in ``[splits.mode]`` of the configuration:

``whole_test``
    The whole dataset is held out: ``test`` holds every article, ``train`` and
    ``dev`` are empty. This is how the survey (Hu et al. 2023), EUPEG (Wang &
    Hu 2019) and GANDR evaluate LGL, GeoVirus and TR-News, so scores are
    comparable with theirs. Development never sees these datasets.
``folds``
    GeoWebNews: the five folds of Gritta et al. (2020). Their code
    (``ner.py``: ``sorted(annotations.keys())[80:120]``) defines a fold as a
    slice of 40 article ids in *string* order — the same order as the articles
    in ``GWN.xml``, which was written from ``sorted(annotations.keys())``. Fold
    ``i`` (1–5) is positions ``40(i−1)…40i−1`` of that order; their test fold
    is fold 3. ``test`` is the configured test fold, ``dev`` the other four.
``split``
    A published split file ``<raw>/splits/<dataset>.json`` if one exists
    (``{"source": …, "parts": {"train": […], "dev": […], "test": […]}}``),
    otherwise one seeded article-level draw with the configured ratios, flagged
    ``"provisional": true`` in every score computed on it.

The split actually used is written to ``<interim>/splits/<dataset>.json`` by
stage 61 and checked again on every later read, so a changed mode, seed or
ratio cannot silently produce a different split.

GANDR is grouped by landmark when drawn: the same landmark appears in several
reports, and they are kept in one part so that few-shot examples and
evaluation reports never share a landmark.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Iterable

PARTS = ("train", "dev", "test")
MODES = ("whole_test", "folds", "split")
GWN_FOLD_SIZE = 40


def _bare(doc_id: str) -> str:
    return doc_id.split(":", 1)[1] if ":" in doc_id else doc_id


def draw(ids: Iterable[str], ratios: dict[str, float], seed: int,
         groups: dict[str, str] | None = None) -> dict[str, list[str]]:
    """Seeded article-level split; ``groups`` keeps grouped ids in one part."""
    ids = sorted(set(ids))
    if abs(sum(ratios.values()) - 1.0) > 1e-9:
        raise ValueError(f"split ratios must sum to 1, got {ratios}")
    units: dict[str, list[str]] = {}
    for i in ids:
        units.setdefault(groups.get(i, i) if groups else i, []).append(i)
    keys = sorted(units)
    random.Random(seed).shuffle(keys)
    n = len(ids)
    parts: dict[str, list[str]] = {p: [] for p in PARTS}
    targets = {p: ratios.get(p, 0.0) * n for p in PARTS}
    order = [p for p in PARTS if ratios.get(p, 0) > 0]
    k = 0
    for p in order[:-1]:
        while k < len(keys) and len(parts[p]) < targets[p] - 1e-9:
            parts[p].extend(units[keys[k]])
            k += 1
    for key in keys[k:]:
        parts[order[-1]].extend(units[key])
    return {p: sorted(v) for p, v in parts.items()}


def gwn_folds(ids: Iterable[str], n_folds: int = 5) -> dict[int, list[str]]:
    """Gritta et al.'s folds: consecutive slices of 40 ids in string order (fold 1–5)."""
    order = sorted(set(ids))                       # string order, exactly as their code
    if len(order) != n_folds * GWN_FOLD_SIZE:
        raise ValueError(f"GeoWebNews has {len(order)} articles, the fold code expects "
                         f"{n_folds * GWN_FOLD_SIZE}")
    return {i + 1: order[i * GWN_FOLD_SIZE:(i + 1) * GWN_FOLD_SIZE] for i in range(n_folds)}


def mode_of(cfg: dict[str, Any], dataset: str) -> str:
    mode = dict(cfg.get("mode", {})).get(dataset, "split")
    if mode not in MODES:
        raise ValueError(f"splits.mode.{dataset} = {mode!r}; expected one of {MODES}")
    return mode


def build(dataset: str, records: list[dict[str, Any]], raw_dir: Path,
          cfg: dict[str, Any]) -> dict[str, Any]:
    """The split the configuration asks for (without reading or writing interim files)."""
    ids = [_bare(r["doc_id"]) for r in records]
    mode = mode_of(cfg, dataset)
    seed, ratios = int(cfg["seed"]), dict(cfg["ratios"])
    if mode == "whole_test":
        split = {"provisional": False, "parts": {"train": [], "dev": [], "test": sorted(ids)},
                 "source": "whole dataset held out (as Hu et al. 2023; Wang & Hu 2019)"}
    elif mode == "folds":
        if dataset != "geowebnews":
            raise ValueError(f"folds are defined for geowebnews only, not {dataset}")
        test_fold = int(cfg["geowebnews_test_fold"])
        folds = gwn_folds(ids)
        split = {"provisional": False, "test_fold": test_fold,
                 "folds": {str(k): v for k, v in folds.items()},
                 "parts": {"train": [], "test": sorted(folds[test_fold]),
                           "dev": sorted(i for k, v in folds.items() if k != test_fold for i in v)},
                 "source": "Gritta et al. (2020) folds (ner.py: sorted ids, slices of 40)"}
    else:
        published = raw_dir / "splits" / f"{dataset}.json"
        if published.exists():
            split = json.loads(published.read_text(encoding="utf-8"))
            split.setdefault("provisional", False)
            split["published_file"] = str(published)
        else:
            groups = None
            if dataset == "gandr":
                groups = {_bare(r["doc_id"]): str(r["gold"][0]["attrs"]["landmark"]) if r["gold"]
                          else _bare(r["doc_id"]) for r in records}
            split = {"provisional": True, "seed": seed, "ratios": ratios,
                     "unit": "article" + (" (grouped by landmark)" if groups else ""),
                     "source": "drawn by this study (no published split found)",
                     "parts": draw(ids, ratios, seed, groups)}
    for p in PARTS:
        split["parts"].setdefault(p, [])
    split.update({"dataset": dataset, "mode": mode})
    _check(dataset, split, ids)
    return split


def load_or_create(dataset: str, records: list[dict[str, Any]], raw_dir: Path,
                   interim_dir: Path, cfg: dict[str, Any], write: bool = True) -> dict[str, Any]:
    """Build the configured split; compare it with the stored one; store it if asked."""
    split = build(dataset, records, raw_dir, cfg)
    path = interim_dir / "splits" / f"{dataset}.json"
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
        if stored.get("parts") != split["parts"]:
            raise ValueError(
                f"{path} holds a different split (mode {stored.get('mode')!r}) from the one the "
                f"configuration now gives (mode {split['mode']!r}). If the change is intended — "
                "for example a decision on Q8 — move the old file aside deliberately and rerun "
                "stage 61; outputs computed on the old parts must not be reused.")
    elif write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(split, indent=1), encoding="utf-8")
    split["path"] = str(path)
    return split


def _check(dataset: str, split: dict[str, Any], ids: list[str]) -> None:
    seen: dict[str, str] = {}
    for part, members in split["parts"].items():
        for m in members:
            if m in seen:
                raise ValueError(f"{dataset}: {m} is in both {seen[m]} and {part}")
            seen[m] = part
    missing = set(ids) - set(seen)
    unknown = set(seen) - set(ids)
    if missing or unknown:
        raise ValueError(f"{dataset}: split does not cover the articles "
                         f"({len(missing)} unassigned, {len(unknown)} unknown ids)")


def select(records: list[dict[str, Any]], split: dict[str, Any], part: str) -> list[dict[str, Any]]:
    if part == "all":
        return list(records)
    keep = set(split["parts"][part])
    return [r for r in records if _bare(r["doc_id"]) in keep]
