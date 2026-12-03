#!/usr/bin/env python
"""Which errors do the models share on the development parts? Reads stored answers only; calls no
model, writes no result. Used to find unclear wording in the extractor prompt.

    python scripts/63f_list_errors.py locref-gemma-4-31b locref-qwen3.8-27b ...

Spans are compared as in stage 66 (each dataset's own view). Every error is one of:
  boundary   model and gold overlap, but start or end differs; grouped by the words that differ
  joined     one model span covers several gold spans
  split      one gold span is covered by several model spans
  dropped    the model returned exactly the gold span, but the dataset's view leaves it out, mostly
             because the model called it adjectival
  missed     a gold span that no other model span touches
  extra      a model span that no other gold span touches (not for GANDR: its gold is partial)
Counts are sums over the models; "all models" counts the errors that every model makes alike.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset.locref import datasets as ds, settings                         # noqa: E402
from tornado_dataset.locref.experiments import (Layout, gold_spans, llm_as_refs,    # noqa: E402
                                                load_part, read_by_doc)
from tornado_dataset.locref.pipeline import view                                    # noqa: E402

DATASETS = ("geowebnews", "harvey2017", "fgloctweet", "gandr")
KINDS = ("boundary", "joined", "split", "dropped", "missed", "extra")
Span = tuple[int, int]


def edge(text: str, model: int, gold: int, side: str) -> str:
    """What the model adds or leaves out at one edge of the gold span."""
    if model == gold:
        return ""
    words = " ".join(text[min(model, gold):max(model, gold)].lower().split())
    words = re.sub(r"\d+", "#", words)
    words = words if len(words.split()) <= 2 else f"<{len(words.split())} words>"
    adds = model < gold if side == "start" else model > gold
    return f"{'adds' if adds else 'leaves out'} {words!r} at the {side}"


def errors(text: str, pred: list[Span], gold: list[Span], partial: bool) -> list[tuple[str, str, str]]:
    """(kind, pattern, example) of every span that is not matched exactly."""
    both = set(pred) & set(gold)
    pred, gold = [p for p in pred if p not in both], [g for g in gold if g not in both]
    hit = lambda x, ys: [y for y in ys if x[0] < y[1] and y[0] < x[1]]              # noqa: E731
    cut = lambda x: " ".join(text[x[0]:x[1]].split())                              # noqa: E731
    out = []
    for g in gold:
        ps = hit(g, pred)
        if not ps:
            out.append(("missed", cut(g).lower(), cut(g)))
        elif len(ps) > 1:
            out.append(("split", "", f"gold [{cut(g)}] model " + " ".join(f"[{cut(p)}]" for p in ps)))
        elif len(hit(ps[0], gold)) == 1:
            p = ps[0]
            pat = ", ".join(x for x in (edge(text, p[0], g[0], "start"), edge(text, p[1], g[1], "end")) if x)
            out.append(("boundary", pat, f"gold [{cut(g)}] model [{cut(p)}]"))
    for p in pred:
        gs = hit(p, gold)
        if len(gs) > 1:
            out.append(("joined", "", f"model [{cut(p)}] gold " + " ".join(f"[{cut(g)}]" for g in gs)))
        elif not gs and not partial:
            out.append(("extra", cut(p).lower(), cut(p)))
    return out


def dropped(refs: list, span: Span) -> str:
    """Why the view left out a span the model returned ("" if the model did not return it). Spans
    inside a description are no such case: the description itself is compared with the gold."""
    d = next((d for d in refs if (d.start, d.end) == span), None)
    if d is None or d.parent:
        return ""
    return "called adjectival" if d.adjectival else "other level or usage"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("models", nargs="+")
    ap.add_argument("--datasets", nargs="+", default=list(DATASETS), choices=DATASETS)
    ap.add_argument("--top", type=int, default=12, help="patterns or examples per kind")
    a = ap.parse_args()
    lay = Layout(settings.load())
    for name in a.datasets:
        arts, _ = load_part(lay, name, "dev", purpose="common extractor errors (prompt wording)")
        sc = ds.SCORING[name]
        n, shared = Counter(), defaultdict(set)
        patterns: dict[str, Counter] = {k: Counter() for k in KINDS}
        example: dict[tuple[str, str], str] = {}
        n_gold = sum(len(gold_spans(x, sc)) for x in arts)
        for m in a.models:
            recs = read_by_doc(lay.llm(m, name, "dev"))
            if not recs:
                print(f"no development answers of {m} for {name}", file=sys.stderr)
                return 1
            refs = llm_as_refs(arts, recs)
            for art in arts:
                pred = view(refs.get(art["doc_id"], []), sc.view, sc.usage, sc.adjectival,
                            sc.whole_categories, sc.whole_if_single, sc.outside_words)
                pred = [tuple(p) for p in pred]
                gold = [(g["start"], g["end"]) for g in gold_spans(art, sc)]
                lost = {g: why for g in set(gold) - set(pred) if (why := dropped(refs.get(art["doc_id"], []), g))}
                found = errors(art["text"], pred, [g for g in gold if g not in lost], sc.partial_gold)
                found += [("dropped", f"{art['text'][g[0]:g[1]].lower()} ({why})", art["text"][g[0]:g[1]])
                          for g, why in lost.items()]
                for kind, pat, ex in found:
                    n[kind] += 1
                    patterns[kind][pat or ex] += 1
                    example.setdefault((kind, pat or ex), ex)
                    shared[(kind, art["doc_id"], ex)].add(m)
        every = Counter(k for (k, _, _), ms in shared.items() if len(ms) == len(a.models))
        print(f"\n=== {name} (dev): {n_gold} gold spans, {len(a.models)} models")
        for kind in KINDS:
            if not n[kind]:
                continue
            print(f"{kind}: {n[kind]} (all models: {every[kind]})")
            for pat, c in patterns[kind].most_common(a.top):
                ex = example[(kind, pat)]
                print(f"  {c:>4}  {pat[:150]}" + (f"   e.g. {ex[:150]}" if kind == "boundary" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
