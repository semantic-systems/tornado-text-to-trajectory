"""Option-probability readouts and decision models — the D7/D8 comparisons (guide §3, §5).

Three ways of answering the same closed question are compared on the same
development items:

* **generative** — the pipeline's own answer: the adjudicator's decision with
  its reason (step 6), or the role parser's relation class and attributes
  (step 7);
* **readout** — the next-token distribution of a served model over option
  letters (:meth:`llm.Client.option_probs`): the same model as the generative
  answer, so only the answer format differs;
* **decision model** — a model trained to return a calibrated probability per
  option (Perplexity Decider v1.3 27B, Sieve-31B-v3), run through its vendor's
  own package by a wrapper command, each next to the readout of the base model
  it was trained from, so that decision training is separated from the backbone.

Items
-----
``adjudicator``  every disputed development decision; options accept/reject;
                 gold = whether a gold span of the dataset's scoring view
                 overlaps the cluster (relaxed — the readout cannot fix a
                 boundary, so only the accept/reject decision is compared).
``relation``     every gold description with exactly one gold relation; the
                 13 relation classes; gold = that relation's class.
``attr:<name>``  every gold element that carries the categorical attribute
                 (frame, mode, part, sense, effect, measure, kind,
                 dimensionality, geospatial); the schema's enum as options.

Each item is asked twice, with the options in schema order and reversed; the
share of items whose chosen option changes is reported (guide §8: decisions can
change with the order of the options). Metrics: accuracy, macro-F1, expected
calibration error of the top option's probability, the reorder flip share,
the mean probability mass on the option letters, and seconds per item.

Decision-model wrapper protocol (one command per model, ``{input}`` and
``{output}`` substituted): the input is JSONL, one item per line,
``{"id", "system", "prompt", "options", "labels"}`` — ``prompt`` already lists
the options with their letters; the output is JSONL ``{"id", "probs"}`` with
one probability per option in the given order. ``seconds`` may be added.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

from . import calibration, stats as st
from .extract import fill, load_prompt
from .settings import Settings

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
RELATION_CLASSES = ("CONTAINED_AT", "PART_OF", "NEAR", "ADJACENT", "OUTSIDE_DISTANCE",
                    "DIRECTION_FROM", "OFFSET_HEADING", "OFFSET_ORTHOGONAL", "ALONG_PATH_OFFSET",
                    "ON_PATH", "BETWEEN", "JUNCTION", "OTHER")
ATTRIBUTES = ("frame", "mode", "part", "sense", "effect", "measure", "kind", "dimensionality",
              "geospatial")


@dataclass
class Item:
    id: str
    task: str
    system: str
    template: str                       # prompt with an {options} placeholder
    options: list[str]
    hints: dict[str, str] = field(default_factory=dict)
    gold: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def order(self, reverse: bool) -> list[str]:
        return list(reversed(self.options)) if reverse else list(self.options)

    def prompt(self, reverse: bool) -> tuple[str, list[str], list[str]]:
        opts = self.order(reverse)
        labels = list(LETTERS[:len(opts)])
        block = "\n".join(f"{lab}. {o}" + (f" — {self.hints[o]}" if self.hints.get(o) else "")
                          for lab, o in zip(labels, opts))
        return self.template.replace("{options}", block), opts, labels


# ── items ──────────────────────────────────────────────────────────────────
def adjudicator_items(settings: Settings, rows: Sequence[tuple[dict, Any, bool]]) -> list[Item]:
    """rows: (article, disputed Decision, gold_exists)."""
    from .adjudicate import definitions
    system, user = load_prompt(settings.resource(settings["readout"]["adjudicator_prompt"]))
    defs = definitions(settings)
    out = []
    for art, d, gold in rows:
        cands = "\n".join(f"- {c['source']}: \"{c['text']}\" (characters {c['start']}–{c['end']})"
                          for c in d.candidates)
        tpl = fill(user, definitions=defs, kind=d.kind, candidates=cands,
                   title=art.get("title") or "", date=art.get("date") or "", text=art["text"])
        out.append(Item(f"{art['doc_id']}|{d.id}", "adjudicator", system, tpl,
                        ["accept", "reject"],
                        {"accept": "it is a location reference under the guidelines",
                         "reject": "it is not"},
                        gold="accept" if gold else "reject",
                        meta={"generative": d.accepted if d.decided_by == "adjudicator" else None,
                              "decided_by": d.decided_by}))
    return out


def _roles_blocks(settings: Settings) -> tuple[str, dict[str, str]]:
    _, user = load_prompt(settings.resource(settings["roles"]["prompt"]))
    m = re.search(r"(Elements.*?)\n\{fewshot\}", user, re.S)
    block = m.group(1).strip() if m else ""
    hints: dict[str, str] = {}
    cm = re.search(r"- class: (.*?)\n", user)
    if cm:
        for part in re.split(r"\),\s*", cm.group(1)):
            nm = re.match(r"([A-Z_]+) \((.*)", part.strip())
            if nm:
                hints[nm.group(1)] = nm.group(2).rstrip(").")
    return block, hints


def role_items(settings: Settings, rows: Sequence[tuple[dict, dict, dict | None]],
               schema: dict[str, Any]) -> list[Item]:
    """rows: (article, description span {start,end,text}, gold role record or None).

    A gold record of GANDR gives only the relation class (``class_expected``); a
    hand-annotated record (step-7 format) gives classes, elements and attributes.
    """
    system, user = load_prompt(settings.resource(settings["readout"]["roles_prompt"]))
    block, hints = _roles_blocks(settings)
    enums = schema["properties"]["elements"]["items"]["properties"]
    out = []
    for art, desc, gold in rows:
        base = dict(schema_block=block, title=art.get("title") or "", date=art.get("date") or "",
                    start=str(desc["start"]), end=str(desc["end"]), description=desc["text"])
        key = f"{art['doc_id']}|{desc['start']}-{desc['end']}"
        rels = (gold or {}).get("relations")
        g_class = (gold or {}).get("class_expected") or (rels[0]["class"] if rels and len(rels) == 1
                                                         else None)
        if g_class or gold is None:
            tpl = fill(user, target="", question="which relation class does the description "
                       "express?", **{k: v for k, v in base.items()}, text=art["text"])
            out.append(Item(key + "|relation", "relation", system, tpl, list(RELATION_CLASSES),
                            hints, gold=g_class,
                            meta={"ambiguous": bool(rels[0].get("ambiguous")) if rels and len(rels) == 1
                                  else None}))
        for el in (gold or {}).get("elements", []) or []:
            for attr in ATTRIBUTES:
                if attr not in el or attr not in enums or "enum" not in enums[attr]:
                    continue
                target = f'Element: {el["type"]} "{el.get("text", "")}"'
                tpl = fill(user, target=target, question=f"which value of '{attr}' applies to "
                           "this element?", **base, text=art["text"])
                out.append(Item(f"{key}|{el['id']}|{attr}", f"attr:{attr}", system, tpl,
                                list(enums[attr]["enum"]), gold=el[attr]))
    return out


# ── answering ──────────────────────────────────────────────────────────────
def ask_llm(client, items: Sequence[Item], reverse: bool,
            progress: Callable[[int], None] | None = None) -> dict[str, dict[str, Any]]:
    from concurrent.futures import ThreadPoolExecutor
    res: dict[str, dict[str, Any]] = {}

    def work(it: Item) -> None:
        prompt, opts, labels = it.prompt(reverse)
        r = client.option_probs(it.system, prompt, labels, variant=f"rev={int(reverse)}")
        probs = None if r["probs"] is None else {o: r["probs"][lab] for o, lab in zip(opts, labels)}
        res[it.id] = {"probs": probs, "mass": r.get("mass"), "seconds": r.get("seconds")}
        if progress:
            progress(1)

    with ThreadPoolExecutor(max_workers=client.concurrency) as pool:
        list(pool.map(work, items))
    return res


@dataclass
class DecisionModel:
    name: str
    command: str
    timeout_s: int = 86400

    def ask(self, items: Sequence[Item], reverse: bool) -> dict[str, dict[str, Any]]:
        with tempfile.TemporaryDirectory() as tmp:
            inp, outp = Path(tmp) / "in.jsonl", Path(tmp) / "out.jsonl"
            with inp.open("w", encoding="utf-8") as fh:
                for it in items:
                    prompt, opts, labels = it.prompt(reverse)
                    fh.write(json.dumps({"id": it.id, "system": it.system, "prompt": prompt,
                                         "options": opts, "labels": labels}) + "\n")
            cmd = [c.replace("{input}", str(inp)).replace("{output}", str(outp))
                   for c in shlex.split(self.command)]
            t0 = time.perf_counter()
            subprocess.run(cmd, check=True, timeout=self.timeout_s)
            wall = time.perf_counter() - t0
            got = {}
            for line in outp.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    got[r["id"]] = r
        res = {}
        for it in items:
            r = got.get(it.id)
            opts = it.order(reverse)
            if not r or r.get("probs") is None or len(r["probs"]) != len(opts):
                res[it.id] = {"probs": None, "mass": None, "seconds": None}
                continue
            tot = sum(r["probs"]) or 1.0
            res[it.id] = {"probs": {o: p / tot for o, p in zip(opts, r["probs"])}, "mass": 1.0,
                          "seconds": r.get("seconds", wall / max(len(items), 1))}
        return res


def check_reference(model: DecisionModel, reference: Path, tolerance: float) -> dict[str, Any]:
    """Phase-1 exit: the model reproduces its vendor's reference outputs on this hardware.

    ``reference`` is JSONL ``{"id", "system", "prompt", "options", "probs"}`` taken
    from the vendor's documentation; the prompt is passed through unchanged.
    """
    refs = [json.loads(x) for x in reference.read_text(encoding="utf-8").splitlines() if x.strip()]
    items = [Item(r["id"], "reference", r.get("system", ""), r["prompt"], list(r["options"]))
             for r in refs]
    for it in items:                    # the vendor prompt is used as is, without an options block
        it.template = it.template.replace("{options}", "")
    got = model.ask(items, reverse=False)
    worst, missing, flipped = 0.0, 0, 0
    for r in refs:
        p = (got.get(r["id"]) or {}).get("probs")
        if p is None:
            missing += 1
            continue
        tot = sum(r["probs"]) or 1.0
        ref = {o: q / tot for o, q in zip(r["options"], r["probs"])}
        worst = max(worst, max(abs(p[o] - ref[o]) for o in ref))
        flipped += int(max(p, key=p.get) != max(ref, key=ref.get))
    # Passes when no answer changes and no probability moves by more than the tolerance.
    return {"items": len(refs), "missing": missing, "answers_changed": flipped,
            "max_abs_diff": worst, "tolerance": tolerance,
            "ok": missing == 0 and flipped == 0 and worst <= tolerance}


# ── metrics ────────────────────────────────────────────────────────────────
def _top(p: dict[str, float] | None) -> tuple[str | None, float | None, float | None]:
    if not p:
        return None, None, None
    ranked = sorted(p.items(), key=lambda kv: -kv[1])
    gap = ranked[0][1] - (ranked[1][1] if len(ranked) > 1 else 0.0)
    return ranked[0][0], ranked[0][1], gap


def metrics(items: Sequence[Item], fwd: dict[str, dict[str, Any]],
            rev: dict[str, dict[str, Any]] | None, bins: int = 10) -> dict[str, Any]:
    gold, pred, conf, correct, flips, mass, secs = [], [], [], [], [], [], []
    failed = 0
    for it in items:
        if it.gold is None:
            continue
        choice, pc, _ = _top(fwd.get(it.id, {}).get("probs"))
        if choice is None:
            failed += 1
            choice = "(none)"
        gold.append(it.gold)
        pred.append(choice)
        correct.append(int(choice == it.gold))
        if pc is not None:
            conf.append(pc)
        if fwd.get(it.id, {}).get("mass") is not None:
            mass.append(fwd[it.id]["mass"])
        if fwd.get(it.id, {}).get("seconds") is not None:
            secs.append(fwd[it.id]["seconds"])
        if rev is not None:
            other, _, _ = _top(rev.get(it.id, {}).get("probs"))
            if other is not None and choice != "(none)":
                flips.append(int(other != choice))
    n = len(gold)
    labels = sorted(set(gold) | set(p for p in pred if p != "(none)"))
    ok_conf = [c for c, p in zip(conf, pred) if p != "(none)"]
    ok_corr = [c for c, p in zip(correct, pred) if p != "(none)"]
    return {"items": n, "failed": failed,
            "accuracy": sum(correct) / n if n else None,
            "macro_f1": st.macro_f1(gold, pred, labels) if n else None,
            "ece": calibration.ece(ok_conf, ok_corr, bins) if ok_conf else None,
            "reorder_flip_share": sum(flips) / len(flips) if flips else None,
            "mean_mass": sum(mass) / len(mass) if mass else None,
            "seconds_per_item": sum(secs) / len(secs) if secs else None}


def generative_metrics(items: Sequence[Item], answers: dict[str, str | None]) -> dict[str, Any]:
    gold = [it.gold for it in items if it.gold is not None]
    pred = [answers.get(it.id) or "(none)" for it in items if it.gold is not None]
    n = len(gold)
    labels = sorted(set(gold) | {p for p in pred if p != "(none)"})
    return {"items": n, "failed": sum(p == "(none)" for p in pred),
            "accuracy": sum(g == p for g, p in zip(gold, pred)) / n if n else None,
            "macro_f1": st.macro_f1(gold, pred, labels) if n else None}


def auroc(scores: Sequence[float], labels: Sequence[int]) -> float | None:
    """Area under the ROC curve (Mann–Whitney), ties counted half."""
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    if not pos or not neg:
        return None
    wins = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
    return wins / (len(pos) * len(neg))


def ambiguity(items: Sequence[Item], fwd: dict[str, dict[str, Any]],
              self_flags: dict[str, bool | None]) -> dict[str, Any]:
    """Does a small top-2 gap predict the annotated ambiguous flag better than the
    flag the model sets itself (schema annex; D8)?"""
    rows = [(it, fwd.get(it.id, {}).get("probs")) for it in items
            if it.task == "relation" and it.meta.get("ambiguous") is not None]
    rows = [(it, p) for it, p in rows if p]
    y = [int(it.meta["ambiguous"]) for it, _ in rows]
    gap = [1.0 - _top(p)[2] for _, p in rows]
    own = [(it, self_flags.get(it.id)) for it, _ in rows]
    own_rows = [(int(it.meta["ambiguous"]), float(f)) for it, f in own if f is not None]
    return {"items": len(rows), "ambiguous": sum(y),
            "auroc_small_gap": auroc(gap, y),
            "auroc_self_flag": auroc([f for _, f in own_rows], [g for g, _ in own_rows])}
