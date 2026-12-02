#!/usr/bin/env python
"""Which article metadata (title, date, ...) do the raw dataset files hold, and how much of it
reaches the step-1 records? Reads only; writes nothing.

    python scripts/61b_inspect_metadata.py

For each raw file: every field of an article record with how many articles have it non-empty
and one short example (the article text and the annotations are left out). For each built
dataset (interim/locref/articles/<dataset>.jsonl): how many records have a title, a date, and
which `meta` keys they carry.
"""
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset.locref import datasets as ds, settings  # noqa: E402

SKIP = {"text", "toponyms", "toponym", "locations", "location", "tags", "disaster_news_article"}


def show(name: str, n: int, filled: Counter, example: dict) -> None:
    print(f"  {n} articles")
    for k in sorted(filled, key=lambda k: -filled[k]):
        print(f"    {k:<28} {filled[k]:>6} non-empty   e.g. {example.get(k, '')!r}")


def xml_fields(path: Path) -> None:
    root = ET.parse(path).getroot()
    arts = list(root)
    filled, example = Counter(), {}
    for a in arts:
        for k, v in a.attrib.items():
            if v.strip():
                filled["@" + k] += 1
                example.setdefault("@" + k, v.strip()[:60])
        for c in a:
            if c.tag in SKIP:
                continue
            v = "".join(c.itertext()).strip()
            filled[c.tag] += bool(v)
            if v:
                example.setdefault(c.tag, v[:60])
    print(f"  root <{root.tag}>, article element <{arts[0].tag if arts else '-'}>")
    show(path.name, len(arts), filled, example)


def json_fields(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    recs = list(data.values()) if isinstance(data, dict) else list(data)
    filled, example = Counter(), {}
    for r in recs:
        if not isinstance(r, dict):
            continue
        for k, v in r.items():
            if k in SKIP:
                continue
            s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
            filled[k] += bool(str(s).strip()) and s not in ("null", "[]", "{}")
            if filled[k] and k not in example:
                example[k] = str(s)[:60]
    show(path.name, len(recs), filled, example)


def main() -> int:
    s = settings.load()
    raw = s.dir("raw")
    for name, spec in ds.SOURCES.items():
        path = raw / spec["file"]
        print(f"\n=== raw {name}: {path}")
        if not path.exists():
            print("  (not here)")
            continue
        if path.suffix == ".xml":
            xml_fields(path)
        elif path.suffix == ".json":
            json_fields(path)
        else:
            with path.open(encoding="utf-8") as fh:
                print(f"  plain text; first line: {fh.readline().rstrip()[:100]!r}")
    root = s.dir("interim") / "articles"
    print("\n=== step-1 records (interim/locref/articles)")
    for p in sorted(root.glob("*.jsonl")):
        recs = [json.loads(line) for line in p.open(encoding="utf-8")]
        meta = Counter(k for r in recs for k, v in (r.get("meta") or {}).items() if v not in ("", None))
        print(f"  {p.stem:<12} {len(recs):>6} records; title {sum(bool(r.get('title')) for r in recs):>6}, "
              f"date {sum(bool(r.get('date')) for r in recs):>6}; meta: {dict(meta) or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
