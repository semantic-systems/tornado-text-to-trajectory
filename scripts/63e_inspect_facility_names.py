#!/usr/bin/env python
"""How do the gold and the models treat facility names ("Joplin Regional Airport")? Reads the
development parts and stored answers only; calls no model, writes no result.

    python scripts/63e_inspect_facility_names.py locref-gemma-4-31b locref-qwen3.8-27b locref-gemma-4-e4b

For every capitalised name that ends in a facility word, it counts which toponyms are marked:
the whole name, only a place inside it, both, or neither.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset.locref import settings                                         # noqa: E402
from tornado_dataset.locref.align import place_mentions                             # noqa: E402
from tornado_dataset.locref.experiments import Layout, load_part, read_by_doc       # noqa: E402

NAME = re.compile(r"(?:[A-Z][\w.'’&-]*[ ]){1,5}(?:Airport|School|Hospital|University|College|Stadium|"
                  r"Church|Library|Museum|Station|Park|Bridge|Mall|Hotel|Prison|Jail|Center|Centre)\b")
KINDS = ("whole name", "inner place only", "both", "neither")


def kind(name: tuple[int, int], spans: list[tuple[int, int]]) -> str:
    """A span that ends where the name ends is the whole name (a leading "The" may be left out)."""
    inside = [x for x in spans if name[0] <= x[0] and x[1] <= name[1]]
    whole = any(x[1] == name[1] for x in inside)
    inner = any(x[1] < name[1] for x in inside)
    return KINDS[2] if whole and inner else KINDS[0] if whole else KINDS[1] if inner else KINDS[3]


def main() -> int:
    lay = Layout(settings.load())
    for dataset in ("geowebnews", "harvey2017"):
        arts, _ = load_part(lay, dataset, "dev", purpose="facility names (guidelines definition 1)")
        names = [(a, m.span(), m.group()) for a in arts for m in NAME.finditer(a["text"])]
        print(f"\n=== {dataset} (dev): {len(names)} facility names")
        for system in ("gold", *sys.argv[1:]):
            recs = {} if system == "gold" else read_by_doc(lay.llm(system, dataset, "dev"))
            spans = {}
            for a in arts:
                if system == "gold":
                    spans[a["doc_id"]] = [(g["start"], g["end"]) for g in a["gold"] if g["level"] == "toponym"]
                else:
                    r = recs.get(a["doc_id"]) or {}
                    spans[a["doc_id"]] = [(c.start, c.end) for c in place_mentions(a["text"], r.get("mentions") or [])
                                          if c.level == "toponym"]
            n, ex = Counter(), {}
            for a, span, text in names:
                k = kind(span, spans[a["doc_id"]])
                n[k] += 1
                ex.setdefault(k, []).append(text)
            print(f"{system:<24} " + ", ".join(f"{k} {n[k]}" for k in KINDS))
            if system == "gold":
                for k in KINDS:
                    print(f"    {k}: {'; '.join(dict.fromkeys(ex.get(k, [])).keys() if ex.get(k) else ['-'])[:300]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
