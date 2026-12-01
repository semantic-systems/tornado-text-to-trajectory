#!/usr/bin/env python
"""Stage 65 — the role parser over location descriptions (step 7, D8).

Step 7 is scored twice (guide §5): on **gold** descriptions, which measures the
parser alone, and on the descriptions the **pipeline** accepted, which measures
it end to end.

    python scripts/65_parse_roles.py --source gold --datasets gandr --part dev --model <id>
    python scripts/65_parse_roles.py --source pipeline --tag dev-adj --datasets gandr --part dev --model <id>

``--source gold`` takes every gold span of level "description" (GANDR's one
annotated description per report; the role-annotated development sample once
it exists as an articles file with ``--input``). ``--source pipeline`` takes the
accepted descriptions of a stage-64 run (``--tag``).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset.locref import datasets as ds, settings                       # noqa: E402
from tornado_dataset.locref.experiments import Layout, load_part, read_decisions, write_json  # noqa: E402
from tornado_dataset.locref.llm import from_settings                              # noqa: E402
from tornado_dataset.locref.pipeline import references                            # noqa: E402
from tornado_dataset.locref.roles import RoleParser                               # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--model", default=None, help="default: llm.extractor_model (step 7 uses the extractor)")
    p.add_argument("--source", choices=("gold", "pipeline"), required=True)
    p.add_argument("--tag", default=None, help="stage-64 run for --source pipeline")
    p.add_argument("--datasets", nargs="+", default=["gandr"])
    p.add_argument("--part", default="dev")
    a = p.parse_args()
    s = settings.load(a.config)
    lay = Layout(s)
    if a.part == "test":
        print("refusing: test parts are parsed only by scripts/69_run_locref.py")
        return 2
    model = a.model or s.require("llm.extractor_model")
    client = from_settings(s, model, lay.llm_cache(model, "roles"))
    client.check_model()
    parser = RoleParser(s, client)
    for name in a.datasets:
        arts, _ = load_part(lay, name, a.part)
        items = []
        decs = read_decisions(lay.combined(a.tag, name, a.part)) if a.source == "pipeline" else {}
        for art in arts:
            if a.source == "gold":
                for g in art["gold"]:
                    if g["level"] == "description":
                        items.append((art, {"id": g["id"], "start": g["start"], "end": g["end"],
                                            "text": g["text"]}, []))
            else:
                refs = references(decs.get(art["doc_id"], []))
                tops = [{"id": d.id, "start": d.start, "end": d.end, "usage": d.usage}
                        for d in refs if d.kind == "toponym"]
                for d in refs:
                    if d.kind == "description":
                        items.append((art, {"id": d.id, "start": d.start, "end": d.end,
                                            "text": d.text}, tops))
        recs = parser.run(items)
        out = lay.roles(model, a.source if a.source == "gold" else f"pipeline-{a.tag}", name, a.part)
        ds.write_jsonl(out, recs)
        n_ok = sum(r["status"] == "ok" for r in recs)
        n_viol = sum(bool(r.get("violations")) for r in recs)
        write_json(Path(str(out) + ".meta.json"), {"model": model, "source": a.source, "tag": a.tag,
                                                    "descriptions": len(recs), "schema_valid": n_ok,
                                                    "with_violations": n_viol,
                                                    "provenance": s.provenance(), "client": client.stats})
        print(name, json.dumps({"descriptions": len(recs), "schema_valid": n_ok, "with_violations": n_viol}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
