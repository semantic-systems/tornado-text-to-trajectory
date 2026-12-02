#!/usr/bin/env python
"""R3.3 (docs/LOCREF.md): pick the three few-shot candidates from the train parts, for annotation.

    python scripts/63c_pick_fewshot.py

Deterministic: one article per train dataset, in the order GANDR, Harvey2017, FGLOCTweet.
Within each, the train articles (sorted by id) are shuffled with the split seed; articles
above 150 words (GANDR) or below 8 words (tweets) are skipped, and the first article is
taken that adds a phenomenon not yet covered, judged on the dataset's gold: a literal
toponym, an associative toponym, an adjectival toponym, a description with a toponym in it,
no place at all. If none adds one, the first remaining article is taken.

Writes outputs/locref/fewshot_candidates.jsonl: one line per example with its text, the
source gold for reference, and an empty "output" to be annotated anew to guidelines v1.0
(R3.4). The annotated file goes to src/tornado_dataset/locref/resources/prompts/fewshot_v1.jsonl.
Reads train parts only (logged in the access log).
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset import config                                    # noqa: E402
from tornado_dataset.locref import settings                           # noqa: E402
from tornado_dataset.locref.experiments import Layout, load_part      # noqa: E402

ORDER = ("gandr", "harvey2017", "fgloctweet")
MAX_WORDS = {"gandr": 150}
MIN_WORDS = {"harvey2017": 8, "fgloctweet": 8}
PHENOMENA = ("literal toponym", "associative toponym", "adjectival toponym",
             "description with a toponym", "no place")


def phenomena(art: dict) -> set[str]:
    gold = art["gold"]
    out = set()
    if not gold:
        out.add("no place")
    for g in gold:
        if g["level"] in ("toponym", "reference"):
            out.add("associative toponym" if g.get("usage") == "associative" else "literal toponym")
            if g.get("adjectival"):
                out.add("adjectival toponym")
        if g["level"] == "description":
            inner = any(h is not g and h["level"] == "toponym" and g["start"] <= h["start"]
                        and h["end"] <= g["end"] for h in gold)
            landmark = (g.get("attrs") or {}).get("landmark")            # GANDR
            if inner or (landmark and landmark in g["text"]):
                out.add("description with a toponym")
    return out


def main() -> int:
    s = settings.load()
    lay = Layout(s)
    seed = int(s["splits"]["seed"])
    covered: set[str] = set()
    picked = []
    for name in ORDER:
        arts, _ = load_part(lay, name, "train", purpose="R3 few-shot selection")
        arts = sorted(arts, key=lambda r: r["doc_id"])
        random.Random(seed).shuffle(arts)
        ok = [a for a in arts if len(a["text"].split()) <= MAX_WORDS.get(name, 10 ** 9)
              and len(a["text"].split()) >= MIN_WORDS.get(name, 0)]
        choice = next((a for a in ok if phenomena(a) - covered), ok[0] if ok else None)
        if choice is None:
            print(f"{name}: no train article passes the length filter")
            return 2
        new = phenomena(choice) - covered
        covered |= phenomena(choice)
        picked.append(choice)
        print(f"{name}: {choice['doc_id']} ({len(choice['text'].split())} words) adds "
              f"{', '.join(sorted(new)) or 'nothing new (first remaining)'}")
    missing = [p for p in PHENOMENA if p not in covered]
    print(f"covered: {', '.join(p for p in PHENOMENA if p in covered)}"
          + (f"; not covered by the source gold: {', '.join(missing)}" if missing else ""))
    out = config.OUTPUT_DIR / "locref" / "fewshot_candidates.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for a in picked:
            fh.write(json.dumps({
                "doc_id": a["doc_id"], "dataset": a["dataset"], "source_part": "train",
                "text": a["text"],
                "source_gold": [{k: g.get(k) for k in ("start", "end", "text", "level", "usage",
                                                        "category", "adjectival")} for g in a["gold"]],
                "output": {"mentions": []},
                "annotation_note": "annotate anew to guidelines v1.0, every mention (R3.4)"},
                ensure_ascii=False) + "\n")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
