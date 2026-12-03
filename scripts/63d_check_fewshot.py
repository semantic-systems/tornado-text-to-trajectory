#!/usr/bin/env python
"""R3.4: check the annotated few-shot examples before they are used. Reads only.

    python scripts/63d_check_fewshot.py                  # resources/prompts/fewshot_v1.jsonl
    python scripts/63d_check_fewshot.py outputs/locref/fewshot_candidates.jsonl

Errors (exit 1): not three examples, not from train parts, the wrong order; an "output" that
does not follow the extractor schema or its key order; a toponym with a description's usage
or category (or the reverse); a mention text not found character for character in the
article at or after the previous mention (order and every occurrence matter); a nested
toponym not inside its description.

Review prompts (no error): source-gold spans no annotated mention overlaps (possible misses,
or a difference in scheme), descriptions without nested toponyms, and a word that is
annotated at one occurrence but not at another.

Prints the few-shot block exactly as the extractor will render it, with its length.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import jsonschema                                                       # noqa: E402

from tornado_dataset.locref import settings                             # noqa: E402
from tornado_dataset.locref.extract import load_fewshot                 # noqa: E402

ORDER = ("gandr", "harvey2017", "fgloctweet")
KEYS = ["text", "level", "usage", "category", "adjectival", "nested"]
NESTED_KEYS = ["text", "usage", "category", "adjectival"]
TOPONYM_CATS = {"admin_unit", "traffic_way", "natural_feature", "poi", "address",
                "postal_code", "highway_exit", "other"}
DESC_CATS = {"intersection", "road_segment", "multiple_areas", "offset", "direction",
             "proximity", "between", "part_of", "path", "other"}


def check(ex: dict, k: int, schema: dict) -> tuple[list[str], list[str]]:
    err, rev = [], []
    tag = f"example {k} ({ex.get('dataset')}:{ex.get('doc_id')})"
    if ex.get("source_part") != "train":
        err.append(f"{tag}: source_part is {ex.get('source_part')!r}, not 'train'")
    out = ex.get("output")
    try:
        jsonschema.validate(out, schema)
    except jsonschema.ValidationError as e:
        return err + [f"{tag}: schema: {e.message} at {list(e.absolute_path)}"], rev
    text = ex["text"]
    mentions = out["mentions"]
    if not mentions and ex.get("source_gold"):
        err.append(f"{tag}: no mentions, but the source gold has some: not annotated yet")
    elif not mentions:
        rev.append(f"{tag}: no mentions (fine only if the text names no place)")
    cursor, spans = 0, []
    for i, m in enumerate(mentions, 1):
        where = f"{tag} mention {i} {m['text']!r}"
        if list(m) != KEYS:
            err.append(f"{where}: keys {list(m)}, expected {KEYS}")
        if m["level"] == "toponym":
            if m["usage"] not in ("literal", "associative"):
                err.append(f"{where}: a toponym needs usage literal or associative")
            if m["category"] not in TOPONYM_CATS:
                err.append(f"{where}: {m['category']!r} is a description category")
            if m["nested"]:
                err.append(f"{where}: a toponym has nested []")
        else:
            if m["usage"] != "not_applicable":
                err.append(f"{where}: a description has usage not_applicable")
            if m["category"] not in DESC_CATS:
                err.append(f"{where}: {m['category']!r} is a toponym category")
            if m["adjectival"]:
                err.append(f"{where}: a description has adjectival false")
            if not m["nested"]:
                rev.append(f"{where}: description without nested toponyms (fine for a "
                           "common-noun landmark such as 'near the dam')")
        if not m["text"] or m["text"] != m["text"].strip():
            err.append(f"{where}: empty, or leading/trailing whitespace")
        pos = text.find(m["text"], cursor)
        if pos < 0:
            earlier = text.find(m["text"])
            err.append(f"{where}: " + ("found only before the previous mention: out of order, "
                                       "or listed twice for one occurrence" if earlier >= 0 else
                                       "not in the article character for character (check case, "
                                       "punctuation, apostrophes ’ vs ', hyphens, spaces)"))
            continue
        a, b = pos, pos + len(m["text"])
        spans.append((a, b, m))
        cursor = b
        inner = 0
        for j, n in enumerate(m["nested"], 1):
            if list(n) != NESTED_KEYS:
                err.append(f"{where} nested {j}: keys {list(n)}, expected {NESTED_KEYS}")
            q = m["text"].find(n["text"], inner)
            if q < 0:
                err.append(f"{where} nested {j} {n['text']!r}: not inside the description "
                           "(after the previous nested toponym)")
            else:
                inner = q + len(n["text"])
    for g in ex.get("source_gold") or []:
        if g.get("start") is None:
            continue
        if not any(a < g["end"] and g["start"] < b for a, b, _ in spans):
            rev.append(f"{tag}: source gold {g['text']!r} ({g.get('level')}, {g['start']}–{g['end']}) "
                       "is not covered by any mention")
    for a, b, m in spans:                     # same string annotated at one place, not at another
        for o in re.finditer(re.escape(m["text"]), text):
            if not any(x <= o.start() and o.end() <= y for x, y, _ in spans):
                rev.append(f"{tag}: {m['text']!r} also occurs at {o.start()} without a mention "
                           "(every occurrence is a mention, unless it is part of a longer name)")
                break
    return err, rev


def main() -> int:
    s = settings.load()
    default = s.resource(s["extractor"]["fewshot"])
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else default
    schema = json.loads(s.resource(s["extractor"]["schema"]).read_text())
    exs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    errors, review = [], []
    if [e.get("dataset") for e in exs] != list(ORDER):
        errors.append(f"datasets {[e.get('dataset') for e in exs]}, expected {list(ORDER)} (R3.3, R3.5)")
    for k, ex in enumerate(exs, 1):
        e, r = check(ex, k, schema)
        errors += e
        review += r
        n = len(ex.get("output", {}).get("mentions", []))
        print(f"example {k}: {ex.get('dataset')}:{ex.get('doc_id')}, {len(ex['text'].split())} words, {n} mentions")
    for r in review:
        print(f"review: {r}")
    for e in errors:
        print(f"ERROR: {e}")
    if errors:
        print(f"{len(errors)} errors in {path}")
        return 1
    block = load_fewshot(path, len(exs))
    print(f"\n--- rendered few-shot block ({len(block)} characters, about {len(block) // 4} tokens) ---")
    print(block)
    print(f"no errors in {path}" + ("" if path == default else f"; copy it to {default}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
