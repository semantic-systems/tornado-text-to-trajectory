"""Shared plumbing for the stage 6x scripts: where outputs live, and how a system is scored.

File layout under ``<data>/interim/locref/``::

    articles/<dataset>.jsonl              step 1 records (all parts)
    splits/<dataset>.json                 drawn splits (published ones stay in raw/)
    inputs/<dataset>_<part>.jsonl         what a member or the LLM is run on
    members/<member>/<dataset>_<part>.jsonl   step 2b spans (+ .meta.json)
    llm/<model>/<dataset>_<part>.jsonl    step 2a parsed answers
    llm/<model>/cache_*.jsonl             raw answers with token log-probabilities
    combined/<tag>/<dataset>_<part>.jsonl steps 3–6 decisions
    roles/<model>/<source>/<dataset>_<part>.jsonl  step 7 records

A *system* is a recipe for predictions from stored outputs: one member alone,
the LLM alone, or the ensemble with given settings, with or without the
adjudicator. Scores never require re-running a model.
"""

from __future__ import annotations

import json
import random
import re
import sys
from datetime import datetime, timezone
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from . import calibration, datasets as ds, scoring, splits
from .align import AlignStats
from .pipeline import combine, references, view
from .settings import Settings
from .vote import Decision


def slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", model.strip("/").split("/")[-1])


def split_version(model: str) -> tuple[str, int | None]:
    """``<served name>+k3`` (the version with three few-shot examples, locref/tuning.py) →
    the served name and 3; a plain served name → itself and None."""
    name, _, k = model.partition("+k")
    return name, int(k) if k else None


@dataclass
class Layout:
    s: Settings

    @property
    def root(self) -> Path:
        return self.s.dir("interim")

    def articles(self, dataset: str) -> Path:
        return self.root / "articles" / f"{dataset}.jsonl"

    def inputs(self, dataset: str, part: str) -> Path:
        return self.root / "inputs" / f"{dataset}_{part}.jsonl"

    def member(self, member: str, dataset: str, part: str) -> Path:
        return self.root / "members" / member / f"{dataset}_{part}.jsonl"

    def llm(self, model: str, dataset: str, part: str) -> Path:
        """Extractor answers. Those made with few-shot examples (R3) have their own files, so
        each setting reads the answers it describes."""
        return self._llm(model) / f"{dataset}_{part}{self._shots(model)}.jsonl"

    def llm_summary(self, model: str, part: str) -> Path:
        return self._llm(model) / f"summary_{part}{self._shots(model)}.json"

    def _llm(self, model: str) -> Path:
        return self.root / "llm" / slug(split_version(model)[0])

    def _shots(self, model: str) -> str:
        k = split_version(model)[1]
        k = int(self.s.get("extractor.n_fewshot") or 0) if k is None else k
        return f"_k{k}" if k else ""

    def llm_cache(self, model: str, role: str) -> Path:
        return self._llm(model) / f"cache_{role}.jsonl"

    def combined(self, tag: str, dataset: str, part: str) -> Path:
        return self.root / "combined" / tag / f"{dataset}_{part}.jsonl"

    def roles(self, model: str, source: str, dataset: str, part: str) -> Path:
        return self.root / "roles" / slug(split_version(model)[0]) / source / f"{dataset}_{part}.jsonl"

    def stacker(self) -> Path | None:
        name = self.s.get("vote.stacker") or ""
        return self.root / name if name else None

    def calibration(self) -> Path:
        name = self.s.get("vote.calibration") or ""
        return self.root / name if name else self.root / "calibration_none.json"


TOPONYM_SETS = ("lgl", "geovirus", "trnews", "geowebnews")
DESCRIPTION_SETS = ("harvey2017", "fgloctweet")      # FGLOCTweet: one "reference" level (datasets.py)


def development_sets(settings: Settings, names: Iterable[str]) -> list[str]:
    """The datasets among ``names`` that have a development part (not held out whole, Q8)."""
    return [n for n in names if splits.mode_of(settings["splits"], n) != "whole_test"]


def screen_ids_path(lay: Layout, dataset: str) -> Path:
    return lay.root / "llm" / f"screen_ids_{dataset}.json"


def screen_subset(lay: Layout, dataset: str, n: int) -> list[dict[str, Any]]:
    """The D4 screen subset: ``n`` development articles drawn with the split seed. The ids are
    written once (stage 63) and every later screen must use the same ones, so all candidates
    are screened, and scored, on identical articles."""
    arts, _ = load_part(lay, dataset, "dev", purpose="D4 screen")
    arts = sorted(arts, key=lambda r: r["doc_id"])
    random.Random(int(lay.s["splits"]["seed"])).shuffle(arts)
    arts = arts[:n]
    ids = [a["doc_id"] for a in arts]
    path = screen_ids_path(lay, dataset)
    if path.exists():
        fixed = json.loads(path.read_text(encoding="utf-8"))["doc_ids"]
        if fixed != ids:
            raise ValueError(f"{dataset}: this screen would use other articles than the one before "
                             f"({path}); screen every candidate with the same --per-dataset")
    else:
        write_json(path, {"dataset": dataset, "per_dataset": n, "doc_ids": ids})
    return arts


def load_part(lay: Layout, dataset: str, part: str, purpose: str = ""
              ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if part == "screen":                       # the D4 screen subset of the development part
        path = screen_ids_path(lay, dataset)
        if not path.exists():
            raise FileNotFoundError(f"no D4 screen for {dataset} ({path}): run 63 ... screen first")
        ids = json.loads(path.read_text(encoding="utf-8"))["doc_ids"]
        dev, split = load_part(lay, dataset, "dev", purpose or "D4 screen")
        by_id = {r["doc_id"]: r for r in dev}
        return [by_id[i] for i in ids], {**split, "part": "screen"}
    recs = _cached_jsonl(lay.articles(dataset))
    if part == "all":
        split = {"provisional": False, "mode": "all", "source": "whole dataset"}
        out = list(recs)
    else:
        split = splits.load_or_create(dataset, recs, lay.s.dir("raw"), lay.root,
                                      dict(lay.s["splits"]), write=False)
        if part in ("train", "dev") and split["mode"] == "whole_test":
            raise ValueError(f"{dataset} is held out whole (splits.mode.{dataset} = whole_test, "
                             f"Q8): it has no {part} part and is never used in development")
        out = splits.select(recs, split, part)
    log_access(lay, dataset, part, len(out), split.get("mode", ""), purpose)
    return out, split


_LOGGED: set[tuple[str, str, str]] = set()


def log_access(lay: Layout, dataset: str, part: str, n: int, mode: str, purpose: str = "") -> None:
    """Append one line per (script, dataset, part) to ``access_log.jsonl``.

    Stage 69 reads this log to prove that no dataset held out whole was used in
    development, and the paper can state every development-time look at a test
    part (the phase-3 reproduction check is the only planned one).
    """
    script = Path(sys.argv[0]).name if sys.argv and sys.argv[0] else "?"
    key = (script, dataset, part)
    if key in _LOGGED or n == 0:
        return
    _LOGGED.add(key)
    path = lay.root / "access_log.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "script": script,
           "dataset": dataset, "part": part, "articles": n, "mode": mode, "purpose": purpose}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def read_access_log(lay: Layout) -> list[dict[str, Any]]:
    path = lay.root / "access_log.jsonl"
    return ds.read_jsonl(path) if path.exists() else []


_CACHE: dict[tuple[str, float, str], Any] = {}


def _cached_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read-only JSONL, cached by path and modification time (the tuning grids reread often)."""
    key = (str(path), path.stat().st_mtime, "jsonl")
    if key not in _CACHE:
        _CACHE[key] = ds.read_jsonl(path)
    return _CACHE[key]


def read_by_doc(path: Path, key: str = "doc_id") -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    return {r[key]: r for r in _cached_jsonl(path)}


def member_spans(lay: Layout, members: Iterable[str], dataset: str, part: str
                 ) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """doc_id → member → spans, for members whose output exists; missing ones raise."""
    out: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for m in members:
        path = lay.member(m, dataset, part)
        if not path.exists():
            raise FileNotFoundError(f"no output of member {m!r} for {dataset}/{part}: {path} "
                                    "(run scripts/62_run_ner_members.py)")
        for doc_id, rec in read_by_doc(path).items():
            out.setdefault(doc_id, {})[m] = rec["spans"]
    return out


def run_ensemble(lay: Layout, settings: Settings, dataset: str, part: str, llm_model: str | None,
                 members: list[str], use_llm: bool = True
                 ) -> tuple[list[dict[str, Any]], dict[str, list[Decision]], AlignStats]:
    arts, _ = load_part(lay, dataset, part)
    llm = read_by_doc(lay.llm(llm_model, dataset, part)) if (use_llm and llm_model) else {}
    if use_llm and llm_model and not llm:
        raise FileNotFoundError(f"no LLM output for {dataset}/{part} from {llm_model} "
                                "(run scripts/63_run_llm_extractor.py)")
    members = ds.members_for(dataset, members)        # never a member trained on this dataset
    spans = member_spans(lay, members, dataset, part) if members else {}
    s = settings.with_overrides({"vote.members": members, "vote.use_llm": use_llm})
    cal = calibration.load(lay.calibration())
    # On the development part, where the stacker was fitted, every article gets the probabilities
    # of a stacker fitted without it: otherwise the stacker would be scored on its own training data.
    stk = load_stacker(lay, s, dev=part in ("dev", "screen"))
    stats = AlignStats()
    out = {}
    for a in arts:
        out[a["doc_id"]] = combine(a, llm.get(a["doc_id"]), spans.get(a["doc_id"], {}), s, cal,
                                   stats, stk(f"{dataset}|{a['doc_id']}") if stk and part in ("dev", "screen") else stk)
    return arts, out, stats


def load_stacker(lay: Layout, s: Settings, dev: bool = False):
    """The fitted stacker when ``vote.method = "stack"`` (D6), else None (rule vote). ``dev``: a
    function document → stacker for the development part (stacking.load_dev)."""
    if (s.get("vote.method") or "rule") != "stack":
        return None
    path = lay.stacker()
    if path is None or not path.exists():
        raise FileNotFoundError(f"vote.method = 'stack' but no stacker file {path} "
                                "(scripts/68_tune_locref.py stack)")
    from . import stacking
    return stacking.load_dev(path) if dev else stacking.load(path)


def system_refs(decisions: dict[str, list[Decision]]) -> dict[str, list[Decision]]:
    """References per article (accepted decisions, toponyms nested in descriptions)."""
    return {k: references(v) for k, v in decisions.items()}


def read_decisions(path: Path) -> dict[str, list[Decision]]:
    if not path.exists():
        raise FileNotFoundError(f"{path} (run scripts/64_combine_locref.py)")
    return {r["doc_id"]: [Decision.from_dict(d) for d in r["decisions"]] for r in ds.read_jsonl(path)}


def write_decisions(path: Path, decisions: dict[str, list[Decision]], meta: dict[str, Any]) -> None:
    ds.write_jsonl(path, ({"doc_id": k, "decisions": [d.as_dict() for d in v]}
                          for k, v in decisions.items()))
    write_json(Path(str(path) + ".meta.json"), meta)


def gold_spans(article: dict[str, Any], sc: ds.Scoring) -> list[dict[str, Any]]:
    out = []
    for g in article["gold"]:
        if g["level"] not in sc.gold_levels:
            continue
        if sc.gold_usage == "literal" and g.get("usage") == "associative":
            continue
        out.append(g)
    return out


def score_system(arts: list[dict[str, Any]], refs: dict[str, list[Decision]], dataset: str,
                 settings: Settings, mode: str, sc: ds.Scoring | None = None) -> dict[str, Any]:
    sc = sc or ds.SCORING.get(dataset, ds.SCORING["test"])
    ev = settings["evaluation"]
    per_doc, cats_g, cats_p, usage_rows = [], [], [], []
    for a in arts:
        g = gold_spans(a, sc)
        gs = [(x["start"], x["end"]) for x in g]
        ps = view(refs.get(a["doc_id"], []), sc.view, sc.usage, sc.adjectival,
                 sc.whole_categories, sc.whole_if_single, sc.outside_words)
        per_doc.append((ps, gs, a["text"]))
        cats_g.append((ps, gs, [x.get("category") or x.get("source_type") or "none" for x in g]))
        by_span = {(d.start, d.end): d for d in refs.get(a["doc_id"], [])}
        cats_p.append((ps, gs, [by_span[p].category or "none" if p in by_span else "none" for p in ps]))
        usage_rows.append((ps, [by_span[p].usage if p in by_span else None for p in ps],
                           gs, [x.get("usage") for x in g]))
    beta = 2.0 if settings.get("vote.operating_point_metric") == "f2" else 1.0
    res = scoring.score(per_doc, mode, int(ev["bootstrap_resamples"]), int(ev["bootstrap_seed"]),
                        partial_gold=sc.partial_gold, beta=beta)
    if mode in scoring.PROTOCOLS:                 # a published paper's rule: totals only
        res["mapping"] = sc.__dict__
        return res
    res["recall_by_gold_category"] = scoring.recall_by(cats_g, mode)
    if not sc.partial_gold:
        res["precision_by_pred_category"] = scoring.precision_by(cats_p, mode)
    if any(x.get("usage") in ("literal", "associative") for a in arts for x in gold_spans(a, sc)):
        res["usage"] = scoring.usage(usage_rows)
    res["mapping"] = sc.__dict__
    return res


def member_as_refs(arts: list[dict[str, Any]], spans: dict[str, dict[str, list[dict[str, Any]]]],
                   member: str) -> dict[str, list[Decision]]:
    """One NER member alone, as toponym references (usage defaults to literal, as in step 4)."""
    out = {}
    for a in arts:
        ds_ = [Decision("toponym", s["start"], s["end"], s["text"], True, voters={member: 1.0},
                        usage="literal", usage_source="default_literal")
               for s in spans.get(a["doc_id"], {}).get(member, [])]
        out[a["doc_id"]] = references(ds_)
    return out


def llm_as_refs(arts: list[dict[str, Any]], llm: dict[str, dict[str, Any]]) -> dict[str, list[Decision]]:
    """The LLM extractor alone: every placed mention accepted, no voting (a baseline, guide §5)."""
    from .align import place_mentions
    out = {}
    for a in arts:
        rec = llm.get(a["doc_id"])
        cands = place_mentions(a["text"], rec["mentions"], rec.get("confidence"),
                               rec.get("nested_confidence")) if rec and rec["status"] == "ok" else []
        decs = []
        for c in cands:
            decs.append(Decision(c.level, c.start, c.end, c.text, True, voters={"llm": 1.0},
                                 confidence=c.confidence, usage=c.usage,
                                 usage_source="llm" if c.level == "toponym" else None,
                                 category=c.category, adjectival=c.adjectival))
        for i, d in enumerate(decs):
            d.id = f"{'t' if d.kind == 'toponym' else 'd'}{i}"
        out[a["doc_id"]] = references(decs)
    return out


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    def clean(o):
        if isinstance(o, dict):
            return {str(k): clean(v) for k, v in o.items() if not str(k).startswith("_")}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, float) and o != o:
            return None
        return o

    path.write_text(json.dumps(clean(obj), indent=1, ensure_ascii=False, default=str), encoding="utf-8")


def fmt(x: Any, pct: bool = True) -> str:
    if x is None or (isinstance(x, float) and x != x):
        return "–"
    return f"{100 * x:.1f}" if pct else f"{x}"


def fmt_ci(ci: Any) -> str:
    if not ci or ci[0] is None or ci[0] != ci[0]:
        return ""
    return f" [{100 * ci[0]:.1f}, {100 * ci[1]:.1f}]"
