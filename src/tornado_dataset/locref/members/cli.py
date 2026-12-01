"""Run one NER member over an articles file — the entry point inside each container.

    python -m tornado_dataset.locref.members.cli --member stanza --adapter stanza \
        --model en --labels GPE LOC FAC -- articles.jsonl spans.jsonl

``--`` ends the label list; without it, ``--labels`` (one or more values) would also take the
two file names when it is the last option.

In a member image the package is installed as ``locref_members`` and the same
arguments apply (``python -m locref_members.cli ...``).
"""

from __future__ import annotations

import argparse
import json

from .adapters import FACTORIES
from .protocol import run


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--member", required=True, help="name written into the output")
    p.add_argument("--adapter", required=True, choices=sorted(FACTORIES))
    p.add_argument("--model", default="")
    p.add_argument("--labels", nargs="+", required=True)
    p.add_argument("--batch", type=int, default=32)
    p.add_argument("--max-errors", type=int, default=0,
                   help="texts the member may fail on before the run fails (default 0)")
    p.add_argument("input")
    p.add_argument("output")
    return p


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    factory = FACTORIES[a.adapter]
    tag, versions, device = factory(a.model) if a.model else factory()
    meta = run(a.member, a.model, a.labels, a.input, a.output, tag, versions, device, a.batch,
               a.max_errors)
    print(json.dumps(meta, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
