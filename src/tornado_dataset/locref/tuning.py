"""One set of design choices for all models of the comparison (decision 29, docs/LOCREF.md).

The few-shot examples, the NER members, the vote rule and the adjudicator are each chosen once, by
the average development score of all models (R4.2), and kept in ``config.toml``. Only the calibration
of the confidences is fitted per model (64 calibrate).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from . import datasets as ds, scoring, stats as st
from .experiments import (DESCRIPTION_SETS, TOPONYM_SETS, Layout, development_sets, gold_spans,
                          run_ensemble, slug, split_version, system_refs)
from .pipeline import adjudicate, scored_spans
from .settings import Settings

FEWSHOT_K = 3                          # R3.3 and R3.7: three examples; used by all models (decision 28)
LEVELS = {"toponym": TOPONYM_SETS, "description": DESCRIPTION_SETS}
Counts = dict[str, list[st.Counts]]    # level → (tp, fp, fn) per article


# The clean-up steps of decision 30, in the order the step table adds them.
CLEAN_UP = {"names trimmed": "align.trim_names", "no organisations": "align.drop_organisations",
            "repeated names": "align.repeat_names"}


def step_rows(s: Settings) -> list[tuple[str, int, dict[str, bool], list[str]]]:
    """The pipeline built up step by step, without the adjudicator (68 steps on the development parts,
    66 final on the held-out parts): label, number of examples, clean-up switches, NER members."""
    off = dict.fromkeys(CLEAN_UP.values(), False)
    rows = [("LLM alone, without examples", 0, dict(off), []), ("+ three examples", FEWSHOT_K, dict(off), [])]
    for name, key in CLEAN_UP.items():
        del off[key]
        rows.append((f"+ {name}", FEWSHOT_K, dict(off), []))
    rows.append(("+ NER members", FEWSHOT_K, {}, list(s["vote"]["members"])))
    return rows


def versions(model: str) -> list[str]:
    """Without and with the few-shot examples."""
    return [f"{model}+k{k}" for k in (0, FEWSHOT_K)]


def version(model: str) -> str:
    """The version ``model`` stands for: itself if it names one, else the one with the examples."""
    return f"{model}+k{FEWSHOT_K}" if split_version(model)[1] is None else model


def apply(s: Settings, model: str | None) -> Settings:
    """The settings for ``model``: it is its own adjudicator (R2) and has its own calibration."""
    if not model:
        return s
    model = version(model)
    served, k = split_version(model)
    return s.with_overrides({"vote.calibration": f"calibration_{slug(model)}.json",
                             "llm.extractor_model": served, "llm.adjudicator_model": served,
                             "extractor.n_fewshot": k})


def vote_rules(n_members: int) -> list[tuple[float, float]]:
    """Every rule "k votes are needed, the LLM has w votes, each NER member one". With w = k the
    LLM's names always count and k members together can add one it missed; with w < k the LLM needs
    k − w members to agree."""
    return [(float(k), float(w)) for k in range(1, n_members + 2) for w in range(1, k + 1)
            if n_members or k == 1]


def development_counts(s: Settings, model: str, members: list[str],
                       adjudicator=None) -> tuple[Counts, float]:
    """Strict counts per article on the development parts, and the share of decisions escalated."""
    lay, out, n, escalated = Layout(s), {}, 0, 0
    for level, names in LEVELS.items():
        out[level] = []
        for name in development_sets(s, names):
            arts, decs, _ = run_ensemble(lay, s, name, "dev", model, members)
            n += sum(len(v) for v in decs.values())
            escalated += sum(d.disputed for v in decs.values() for d in v)
            if adjudicator is not None:
                adjudicate(decs, {x["doc_id"]: x for x in arts}, adjudicator, s)
            refs, sc = system_refs(decs), ds.SCORING[name]
            out[level] += [scoring.counts(scored_spans(refs[x["doc_id"]], sc, x["text"]),
                                          [(g["start"], g["end"]) for g in gold_spans(x, sc)], "strict")
                           for x in arts]
    return out, escalated / max(n, 1)


def f1(counts: list[st.Counts]) -> float:
    v = st.prf(*(sum(c[i] for c in counts) for i in range(3)))[2]
    return 0.0 if v != v else v


def score(c: Counts) -> float:
    """R4.2: the mean of strict toponym F1 and strict description F1."""
    return sum(f1(c[x]) for x in LEVELS) / len(LEVELS)


def joint(options: dict[str, dict[str, Counts]], ev: dict[str, Any]) -> dict[str, Any]:
    """One choice for all models: the option with the highest average score, if it is significantly
    better than the first one, which is the pipeline without the component (R4.3). Every model sees
    the same resampled articles; Holm over the options, because the best of them is picked."""
    base, *rest = options
    mean = {o: float(np.mean([score(c) for c in v.values()])) for o, v in options.items()}
    best = max(options, key=mean.get)                                   # equal: the first
    dist = st.macro_bootstrap({f"{o}|{m}": c for o, v in options.items() for m, c in v.items()},
                              dict.fromkeys(LEVELS, "f1"), int(ev["bootstrap_resamples"]),
                              int(ev["bootstrap_seed"]))
    diff = {o: sum(dist[f"{o}|{m}"] - dist[f"{base}|{m}"] for m in options[o]) / len(options[o]) for o in rest}
    holm = st.holm({o: st.bootstrap_p(d) for o, d in diff.items()}, float(ev["alpha"]))
    q = 50 * float(ev["alpha"])
    test = {o: {"diff": mean[o] - mean[base], "lo": float(np.percentile(d, q)),
                "hi": float(np.percentile(d, 100 - q)), "p_holm": holm[o]["p_holm"]} for o, d in diff.items()}
    return {"mean": mean, "best": best, "test": test,
            "chosen": best if best != base and holm[best]["reject"] else base}
