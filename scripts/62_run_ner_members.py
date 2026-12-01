#!/usr/bin/env python
"""Stage 62 — run the NER members over dataset parts (step 2b, D3).

Each member runs as configured in ``locref/resources/config.toml`` (Docker image,
this environment, or a command), reads ``interim/locref/inputs/<dataset>_<part>.jsonl``
and writes ``interim/locref/members/<member>/<dataset>_<part>.jsonl`` plus a
``.meta.json`` with library versions, device and wall time — the measured
speed that the guide reports per member (Q5).

    python scripts/62_run_ner_members.py --datasets lgl geovirus --part dev
    python scripts/62_run_ner_members.py --members stanza --datasets lgl --part dev --dry-run
    python scripts/62_run_ner_members.py --input my_articles.jsonl --tag corpus   # any articles file
    python scripts/62_run_ner_members.py --members stanza --datasets lgl --part test --reproduction

``--reproduction`` is the one planned development-time run on a held-out part
(guide phase 3 exit): one off-the-shelf member, never the LLM, on the whole
dataset, to check that the survey's published score is reproduced within one
F1 point (scripts/66_score_locref.py reproduce). It is written to the access log
with that purpose, and nothing computed from it may be used for tuning.

Existing outputs are kept unless ``--force``: members are deterministic given
their version, so a rerun would only reproduce the file.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset.locref import datasets as ds, settings                  # noqa: E402
from tornado_dataset.locref.experiments import Layout, load_part            # noqa: E402
from tornado_dataset.locref.runner import run_member                        # noqa: E402


EMPTY_MIN_DOCS = 20        # parts this large with 0 spans are rejected as a broken member


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--members", nargs="+", default=None, help="default: every configured member")
    p.add_argument("--datasets", nargs="+", default=[])
    p.add_argument("--part", default="dev", help="train, dev, test or all")
    p.add_argument("--input", type=Path, default=None, help="an articles JSONL instead of a dataset part")
    p.add_argument("--tag", default=None, help="name for --input outputs")
    p.add_argument("--no-gpu", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--reproduction", action="store_true",
                   help="allow a test part for the phase-3 reproduction check (members only)")
    a = p.parse_args()
    s = settings.load(a.config)
    lay = Layout(s)
    members = a.members or s.member_names()
    jobs = []
    if a.input:
        tag = a.tag or a.input.stem
        jobs.append((tag, "all", a.input))
    for name in a.datasets:
        if a.part in ("test", "all") and not a.reproduction:
            print("refusing: test parts are run only by scripts/69_run_locref.py from a frozen "
                  "release (or, for the phase-3 check, with --reproduction)")
            return 2
        arts, _ = load_part(lay, name, a.part, purpose="reproduction" if a.reproduction else "")
        inp = lay.inputs(name, a.part)
        ds.write_jsonl(inp, ({"doc_id": r["doc_id"], "text": r["text"]} for r in arts))
        jobs.append((name, a.part, inp))
    failed = 0
    for m in members:
        for name, part, inp in jobs:
            out = lay.member(m, name, part)
            if out.exists() and not a.force:
                print(f"{m} {name}/{part}: exists, skipped")
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            try:
                meta = run_member(s, m, inp, out, gpu=not a.no_gpu, dry_run=a.dry_run)
                if meta and meta["spans"] == 0 and meta["documents"] >= EMPTY_MIN_DOCS:
                    # No place at all in a dataset part of location-annotated texts means the
                    # member is broken, not that the texts mention no places; do not keep it.
                    for f in (out, Path(str(out) + ".meta.json")):
                        f.unlink(missing_ok=True)
                    raise RuntimeError(f"0 spans in {meta['documents']} documents — output removed")
                if meta:
                    print(f"{m} {name}/{part}: {meta['spans']} spans, "
                          f"{meta['seconds_per_1000_words']} s / 1,000 words on {meta['device']}")
            except Exception as exc:                       # keep going: one member must not stop the rest
                failed += 1
                print(f"{m} {name}/{part}: FAILED — {exc}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
