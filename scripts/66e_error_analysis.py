#!/usr/bin/env python
"""Where do the errors of the final test come from? A descriptive analysis after the test (decision 38):
it reads the stored outputs of the frozen run, calls no model, changes nothing, and tests nothing.

    python scripts/66e_error_analysis.py                       # HumSet-467, primary model
    python scripts/66e_error_analysis.py --dataset harvey2017 --model locref-qwen3.8-27b

Writes ``outputs/locref/errors_<dataset>.md`` (counts and short name lists only) and
``errors_<dataset>_sample.csv`` (a seeded sample of errors with their context, for coding by hand;
not tracked by git, because it holds article text).

Two counting rules:
  strict     ours: a prediction is right only with exactly the gold span.
  cafferata  Cafferata et al.'s exact rule (scoring._cafferata): adjacent predictions are first merged
             ("Mali, Niger" becomes one tag); a tag that overlaps a gold tag without equalling it is
             "incomplete" and counts as one false positive and one false negative.
Error types:
  shorter    the prediction lies inside the gold span (the gold adds words)
  longer     the gold span lies inside the prediction
  shifted    they overlap, neither contains the other
  piece      strict only: one of several predictions inside one gold span (a list the gold keeps whole)
  joined     strict only: one prediction overlaps several gold spans
  extra      a prediction that overlaps no gold span
  missed     a gold span no prediction overlaps
The words that differ at the edges are grouped by simple word lists (EDGE_GROUPS); the groups are a
reading aid, not a result. The sample CSV is for checking them by hand.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import random
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset import config                                                  # noqa: E402
from tornado_dataset.locref import datasets as ds, scoring, settings, stats as st    # noqa: E402
from tornado_dataset.locref.experiments import (Layout, gold_spans, llm_as_refs,     # noqa: E402
                                                load_part, member_as_refs, read_by_doc,
                                                read_decisions, slug, system_refs)
from tornado_dataset.locref.pipeline import scored_spans                            # noqa: E402
from tornado_dataset.locref.runner import read_spans                                # noqa: E402

_spec = importlib.util.spec_from_file_location("list_errors", Path(__file__).with_name("63f_list_errors.py"))
_63f = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_63f)
edge = _63f.edge

OUT = config.OUTPUT_DIR / "locref"
Span = tuple[int, int]
PRED_KINDS = ("shorter", "longer", "shifted", "piece", "joined", "extra")
GOLD_KINDS = ("shorter", "longer", "shifted", "piece", "joined", "missed")
EDGE_GROUPS = (   # first match wins; applied to the words that differ at one edge
    ("list (comma, 'and')", re.compile(r"(^|\s)(and|&)(\s|$)|,")),
    ("direction or part ('central', 'north of')",
     re.compile(r"\b(north|south|east|west|central|centre|center|northern|southern|eastern|western|"
                r"north-?east|north-?west|south-?east|south-?west|upper|lower|parts?|rest|border|"
                r"outskirts|coast(al)?)\w*\b")),
    ("admin word ('province', 'region')",
     re.compile(r"\b(province|region|district|state|county|governorate|department|municipality|"
                r"commune|prefecture|division|zone|area|city|town|village|camp|settlement|island|"
                r"country|capital|sub-?county|woreda|locality|neighbou?rhood|island)s?\b")),
    ("'the'", re.compile(r"^the$")),
)


def overlaps(x: Span, ys) -> list[Span]:
    return [y for y in ys if x[0] < y[1] and y[0] < x[1]]


def shape(p: Span, g: Span) -> str:
    if g[0] <= p[0] and p[1] <= g[1]:
        return "shorter"
    if p[0] <= g[0] and g[1] <= p[1]:
        return "longer"
    return "shifted"


def classify_strict(pred: list[Span], gold: list[Span]):
    """(span, kind, partner) for every prediction and every gold span not matched exactly."""
    both = set(pred) & set(gold)
    rp, rg = [p for p in pred if p not in both], [g for g in gold if g not in both]
    out_p, out_g = [], []
    for p in rp:
        gs = overlaps(p, rg)
        if not gs:
            out_p.append((p, "extra", None))
        elif len(gs) > 1:
            out_p.append((p, "joined", gs[0]))
        elif len(overlaps(gs[0], rp)) > 1:
            out_p.append((p, "piece", gs[0]))
        else:
            out_p.append((p, shape(p, gs[0]), gs[0]))
    for g in rg:
        ps = overlaps(g, rp)
        if not ps:
            out_g.append((g, "missed", None))
        elif len(ps) > 1:
            out_g.append((g, "piece", ps[0]))
        elif len(overlaps(ps[0], rg)) > 1:
            out_g.append((g, "joined", ps[0]))
        else:
            out_g.append((g, shape(ps[0], g), ps[0]))
    return len(both), out_p, out_g


def classify_cafferata(text: str, pred: list[Span], gold: list[Span]):
    """As scoring._cafferata, but keeping each tag's kind. Returns (tp, tags, missed) with tags
    [(tag, kind, gold)] for kind in tp / shorter / longer / shifted / extra / ignored."""
    gset, gsorted = set(gold), sorted(gold)
    tags, seen = [], set()
    for t in scoring._coerce(text, pred):
        w = next(iter(overlaps(t, gsorted)), None)
        tt, wt = text[t[0]:t[1]], (text[w[0]:w[1]] if w else "")
        if t in gset or (w and ("the " + wt == tt or wt == "the " + tt)):
            tags.append((t, "tp", w))
        elif w and w not in seen:
            seen.add(w)
            tags.append((t, shape(t, w), w))
        elif w:
            tags.append((t, "ignored", w))
        else:
            tags.append((t, "extra", None))
    missed = [g for g in gold if not overlaps(g, [t for t, _, _ in tags])]
    return sum(k == "tp" for _, k, _ in tags), tags, missed


def edge_words(text: str, p: Span, g: Span) -> list[str]:
    return [x for x in (edge(text, p[0], g[0], "start"), edge(text, p[1], g[1], "end")) if x]


def edge_group(text: str, p: Span, g: Span) -> str:
    """The group of the words that differ (the first edge that differs decides)."""
    for a, b in ((p[0], g[0]), (p[1], g[1])):
        if a != b:
            words = " ".join(text[min(a, b):max(a, b)].lower().split())
            for name, rx in EDGE_GROUPS:
                if rx.search(words):
                    return name
            return "other words"
    return "other words"


def source(refs, span: Span) -> str:
    """Who proposed a predicted span: the LLM, the LLM and NER members, or NER members only."""
    ds_ = [d for d in refs if d.start < span[1] and span[0] < d.end]
    voters = {v for d in ds_ for v in d.voters}
    members = sorted(voters - {"llm"})
    if "llm" in voters:
        return "LLM and NER" if members else "LLM only"
    return "NER only: " + " + ".join(members) if members else "unknown"


def fn_cause(decisions, g: Span) -> str:
    """Why a gold span no prediction overlaps was lost, from all decisions of the run."""
    ds_ = [d for d in decisions if d.start < g[1] and g[0] < d.end]
    if not ds_:
        return "nobody proposed it"
    acc = [d for d in ds_ if d.accepted]
    if acc:
        if any(d.kind == "toponym" and d.usage == "associative" for d in acc):
            return "accepted, labelled associative"
        if any(d.adjectival for d in acc):
            return "accepted, called adjectival"
        return "accepted, left out by the view"
    if any(d.decided_by == "adjudicator" for d in ds_):
        return "rejected by the adjudicator"
    return ("rejected by the vote (LLM had it)" if any("llm" in d.voters for d in ds_)
            else "rejected by the vote (NER only)")


def f1(tp: float, fp: float, fn: float) -> float:
    return 100 * st.prf(tp, fp, fn)[2]


def pct(a: float, b: float) -> str:
    return f"{100 * a / b:.1f}" if b else "–"


def md_table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(x) for x in r) + " |" for r in rows), ""]


def context(text: str, s: Span, n: int = 80) -> tuple[str, str, str]:
    one = lambda x: " ".join(x.split())                                             # noqa: E731
    return one(text[max(0, s[0] - n):s[0]]), one(text[s[0]:s[1]]), one(text[s[1]:s[1] + n])


def analyse(arts, sysrefs, sc):
    """Counts per system, both rules; checks them against the scorer."""
    rows, per = [], {}
    for name, refs in sysrefs.items():
        sk, ck = Counter(), Counter()
        for a in arts:
            text = a["text"]
            gold = [(g["start"], g["end"]) for g in gold_spans(a, sc)]
            pred = [tuple(p) for p in scored_spans(refs.get(a["doc_id"], []), sc, text)]
            tp, ep, eg = classify_strict(pred, gold)
            sk["tp"] += tp
            sk.update(f"p_{k}" for _, k, _ in ep)
            sk.update(f"g_{k}" for _, k, _ in eg)
            ref = scoring.counts(pred, gold, "strict")
            assert (tp, len(ep), len(eg)) == tuple(ref), (name, a["doc_id"], ref)
            ctp, tags, missed = classify_cafferata(text, pred, gold)
            ck.update(k for _, k, _ in tags)                                    # "tp" included
            ck["missed"] += len(missed)
            inc = sum(k in ("shorter", "longer", "shifted") for _, k, _ in tags)
            ref = scoring._cafferata(text, pred, gold, False)
            assert (ctp, inc + ck_extra(tags), inc + len(missed)) == tuple(ref), (name, a["doc_id"], ref)
        per[name] = (sk, ck)
    return per


def ck_extra(tags) -> int:
    return sum(k == "extra" for _, k, _ in tags)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default="humset467")
    ap.add_argument("--model", help="default: the primary pipeline model")
    ap.add_argument("--sample", type=int, default=200, help="errors in the CSV for coding by hand")
    ap.add_argument("--seed", type=int, default=20261221)
    ap.add_argument("--top", type=int, default=15)
    a = ap.parse_args()
    s = settings.load()
    lay, name = Layout(s), a.dataset
    model = a.model or s["llm"]["pipeline_models"][0]
    root = s.dir("processed") / "final_test"
    run, ner = root / slug(model) / name, root / "ner" / name
    if not (run / "manifest.json").exists():
        print(f"no final-test run {run}", file=sys.stderr)
        return 2
    arts, _ = load_part(lay, name, "test", purpose="error analysis after the final test (decision 38)")
    sc = ds.SCORING[name]
    decisions = read_decisions(run / "decisions.jsonl")
    pipe = system_refs(read_decisions(run / "decisions.jsonl"))
    sysrefs = {"pipeline": pipe,
               "without the adjudicator": system_refs(read_decisions(run / "decisions_vote.jsonl")),
               "LLM alone": llm_as_refs(arts, read_by_doc(run / "llm_extract.jsonl"))}
    for m in s.member_names():
        p = ner / f"member_{m}.jsonl"
        if p.exists():
            sysrefs[m] = member_as_refs(arts, {k: {m: v} for k, v in read_spans(p).items()}, m)
    per = analyse(arts, sysrefs, sc)

    # pipeline details: sources, edge words, missed gold, names
    src_s, src_c = Counter(), Counter()             # (source, outcome)
    edges, groups, fn = Counter(), Counter(), Counter()
    extra_names, missed_names, gold_names = Counter(), Counter(), Counter()
    extra_gold_here, sample = Counter(), []
    for art in arts:
        text, doc = art["text"], art["doc_id"]
        refs = pipe.get(doc, [])
        gold = [(g["start"], g["end"]) for g in gold_spans(art, sc)]
        here = {text[g[0]:g[1]].lower() for g in gold}
        gold_names.update(here)
        pred = [tuple(p) for p in scored_spans(refs, sc, text)]
        for p in pred:
            src_s[(source(refs, p), "right" if p in gold else "wrong")] += 1
        _, tags, missed = classify_cafferata(text, pred, gold)
        for t, k, w in tags:
            src_c[(source(refs, t), k)] += 1
            if k in ("shorter", "longer", "shifted"):
                edges[", ".join(edge_words(text, t, w))] += 1
                groups[(k, edge_group(text, t, w))] += 1
                sample.append(("incomplete", k, doc, t, w, source(refs, t), edge_group(text, t, w)))
            elif k == "extra":
                nm = text[t[0]:t[1]].lower()
                extra_names[nm] += 1
                extra_gold_here["same name is gold elsewhere in the article" if nm in here
                                else "name not gold in this article"] += 1
                sample.append(("extra", k, doc, t, None, source(refs, t), ""))
        for g in missed:
            c = fn_cause(decisions.get(doc, []), g)
            fn[c] += 1
            missed_names[text[g[0]:g[1]].lower()] += 1
            sample.append(("missed", c, doc, g, None, "", ""))
    extra_gold_any = sum(c for n, c in extra_names.items() if n in gold_names)

    # report
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    git = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    L = [f"# Errors on {name} (final test, {model})", "",
         f"Descriptive, after the test (decision 38): stored outputs of `{run.relative_to(s.dir('processed'))}`, "
         f"{len(arts)} articles. Nothing is tested or changed. Written {when}, git {git}.", "",
         "## Error types per system", "",
         "Strict (ours): unmatched predictions and unmatched gold spans by type. "
         "Cafferata exact: tags after merging adjacent predictions.", ""]
    head = ["system", "F1", "TP", *(f"pred {k}" for k in PRED_KINDS), *(f"gold {k}" for k in GOLD_KINDS)]
    rows = []
    for n, (sk, _) in per.items():
        fp = sum(sk[f"p_{k}"] for k in PRED_KINDS)
        fn_ = sum(sk[f"g_{k}"] for k in GOLD_KINDS)
        rows.append([n, f"{f1(sk['tp'], fp, fn_):.1f}", sk["tp"], *(sk[f"p_{k}"] for k in PRED_KINDS),
                     *(sk[f"g_{k}"] for k in GOLD_KINDS)])
    L += ["**Strict**", "", *md_table(head, rows)]
    head = ["system", "F1", "TP", "shorter", "longer", "shifted", "extra", "missed", "ignored overlaps"]
    rows = []
    for n, (_, ck) in per.items():
        inc = ck["shorter"] + ck["longer"] + ck["shifted"]
        rows.append([n, f"{f1(ck['tp'], inc + ck['extra'], inc + ck['missed']):.1f}", ck["tp"], ck["shorter"],
                     ck["longer"], ck["shifted"], ck["extra"], ck["missed"], ck["ignored"]])
    L += ["**Cafferata exact** (an incomplete tag, i.e. shorter, longer or shifted, is one FP and one FN)", "",
          *md_table(head, rows)]

    L += ["## Pipeline: who proposed the predictions", "",
          "Strict: share right of the scored predictions. Cafferata exact: tags by outcome.", ""]
    srcs = sorted({k for k, _ in src_s} | {k for k, _ in src_c}, key=lambda x: (x.startswith("NER"), x))
    rows = []
    for x in srcs:
        n_s = src_s[(x, "right")] + src_s[(x, "wrong")]
        n_c = sum(v for (k, _), v in src_c.items() if k == x)
        rows.append([x, n_s, pct(src_s[(x, "right")], n_s), n_c, src_c[(x, "tp")],
                     src_c[(x, "shorter")] + src_c[(x, "longer")] + src_c[(x, "shifted")], src_c[(x, "extra")]])
    L += md_table(["proposed by", "strict: predictions", "strict: % right", "Cafferata: tags", "TP",
                   "incomplete", "extra"], rows)

    L += ["## Pipeline, Cafferata exact: incomplete tags", "", "By the words that differ (word lists, a reading aid).", ""]
    L += md_table(["type", "words that differ", "tags"],
                  [[k, g, c] for (k, g), c in sorted(groups.items(), key=lambda x: -x[1])])
    L += [f"Most frequent edges (top {a.top}):", ""]
    L += md_table(["edge", "tags"], [[e, c] for e, c in edges.most_common(a.top)])

    n_ex = sum(extra_names.values())
    L += ["## Pipeline, Cafferata exact: extra tags (no gold overlap)", "",
          f"{n_ex} extra tags. The same name is gold elsewhere in the same article for "
          f"{extra_gold_here['same name is gold elsewhere in the article']} ({pct(extra_gold_here['same name is gold elsewhere in the article'], n_ex)} %), "
          f"and gold somewhere in the dataset for {extra_gold_any} ({pct(extra_gold_any, n_ex)} %).", ""]
    L += md_table(["name", "extra tags", "gold somewhere"],
                  [[nm, c, "yes" if nm in gold_names else "no"] for nm, c in extra_names.most_common(a.top)])

    n_fn = sum(fn.values())
    L += ["## Pipeline, Cafferata exact: missed gold spans", "", f"{n_fn} gold spans no tag overlaps.", ""]
    L += md_table(["why", "gold spans", "%"], [[k, c, pct(c, n_fn)] for k, c in fn.most_common()])
    L += md_table(["name", "missed"], [[nm, c] for nm, c in missed_names.most_common(a.top)])

    # sample for coding by hand
    rnd = random.Random(a.seed)
    rnd.shuffle(sample)
    by = {k: [x for x in sample if x[0] == k] for k in ("extra", "incomplete", "missed")}
    quota = {"extra": a.sample // 2, "incomplete": a.sample * 3 // 10, "missed": a.sample - a.sample // 2 - a.sample * 3 // 10}
    pick = [x for k, xs in by.items() for x in xs[:quota[k]]]
    texts = {x["doc_id"]: x["text"] for x in arts}
    csv_path = OUT / f"errors_{name}_sample.csv"
    OUT.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["n", "error", "type", "doc_id", "before", "span", "after", "gold", "proposed_by",
                    "edge_group", "code", "note"])
        for i, (err, k, doc, span, g, src, grp) in enumerate(pick, 1):
            b, m, aft = context(texts[doc], span)
            w.writerow([i, err, k, doc, b, m, aft, texts[doc][g[0]:g[1]] if g else "", src, grp, "", ""])
    L += ["## Sample for coding by hand", "",
          f"`{csv_path.name}` (not tracked): {len(pick)} errors of the pipeline under Cafferata exact, "
          f"seed {a.seed}: {', '.join(f'{len(by[k][:quota[k]])} {k}' for k in by)}. Codes for the `code` column:", "",
          "- extra: `ASSOC` place used for its people or government (\"Mali announced\"); `UNANNOTATED` a literal "
          "place the gold leaves out; `NOT_PLACE` not a place; `OTHER`",
          "- incomplete: `MODIFIER` the gold adds a word such as \"central\" or \"province\"; `LIST` the gold keeps "
          "a list as one span; `OURS_LONGER` our span has words the gold leaves out; `GOLD_ODD` the gold span "
          "looks wrong; `OTHER`",
          "- missed: `MISSED` a place we should have found; `GOLD_ODD` the gold looks wrong; `OTHER`", ""]
    out = OUT / f"errors_{name}.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    print(f"\nwrote {out} and {csv_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
