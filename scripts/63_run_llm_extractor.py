#!/usr/bin/env python
"""Stage 63 — the LLM extractor over dataset parts (step 2a, D4).

One greedy, schema-constrained pass per whole article. Every raw answer, with
its token log-probabilities, is cached under ``interim/locref/llm/<model>/``,
and the parsed mentions are written per dataset part. Reports the share of
schema-valid answers (exit criterion of phase 5: 100% on development
articles), truncations, and throughput.

    eval "$(docker/locref/vllm.sh env)"                   # our vLLM server (docker/locref/vllm.sh up)
    python scripts/63_run_llm_extractor.py --model <served id> --datasets lgl harvey2017 --part dev
    python scripts/63_run_llm_extractor.py --model <id> screen --per-dataset 20   # D4 screen subset

The ``screen`` subcommand runs on a fixed development subset (the first
``--per-dataset`` dev articles after a seeded shuffle), identical for every
candidate model, so the screen compares models on the same articles.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset.locref import datasets as ds, settings, tuning               # noqa: E402
from tornado_dataset.locref.experiments import (Layout, development_sets, load_part, screen_subset,  # noqa: E402
                                                 write_json)
from tornado_dataset.locref.extract import Extractor                              # noqa: E402
from tornado_dataset.locref.llm import Client, from_settings                      # noqa: E402


def progress(total: int, desc: str):
    try:
        from tqdm import tqdm
        bar = tqdm(total=total, desc=desc)
        return bar.update, bar.close
    except ImportError:
        return (lambda n: None), (lambda: None)


def client_for(s, model: str, lay: Layout, role: str) -> Client:
    return from_settings(s, model, lay.llm_cache(model, role))


def run(a, s, lay: Layout, subsets: dict[str, list[dict]], part_label: str) -> int:
    model = a.model or s.require("llm.extractor_model")
    client = client_for(s, model, lay, "extract")
    if getattr(a, "fresh", False):
        # R1.6: throughput from a run without cached answers. Every article is asked again; the
        # new answers are appended to the cache and become the ones later runs read.
        client._cache = {}
    if not a.offline:
        client.check_model()
    ex = Extractor(s, client)
    summary = {}
    for name, arts in subsets.items():
        t0 = time.perf_counter()
        upd, close = progress(len(arts), f"{name}/{part_label}")
        recs = ex.run(arts, upd)
        close()
        elapsed = time.perf_counter() - t0
        ds.write_jsonl(lay.llm(model, name, part_label), recs)
        status = {k: sum(r["status"] == k for r in recs) for k in ("ok", "invalid", "truncated", "failed")}
        words = sum(len(x["text"].split()) for x in arts)
        out_tok = sum((r.get("usage") or {}).get("completion_tokens", 0) for r in recs)
        summary[name] = {"articles": len(arts), **status,
                         "schema_valid_share": status["ok"] / max(len(arts), 1),
                         "confidence_unavailable": sum(r.get("confidence_status") == "unavailable" for r in recs),
                         "wall_seconds": elapsed, "words": words, "completion_tokens": out_tok,
                         "seconds_per_1000_words": 1000 * elapsed / max(words, 1),
                         "note": "wall time includes cached answers" if client.stats["cached"] else ""}
        print(name, json.dumps(summary[name]))
    write_json(lay.llm_summary(model, part_label),
               {"model": model, "provenance": s.provenance(), "client": client.stats, "datasets": summary})
    no_conf = sum(v["confidence_unavailable"] for v in summary.values())
    if no_conf:
        print(f"{no_conf} answers have no span confidences (token log-probabilities could not be "
              "placed) — calibration, voting and stacking need them; check before using this model")
    bad = sum(v["articles"] - v["ok"] for v in summary.values())
    if bad:
        print(f"{bad} answers are not schema-valid — phase 5 exit criterion not met for this model")
    return 0


def show_prompt(a, s, lay: Layout) -> int:
    """outputs/locref/prompts/<model>_<dataset>_<doc>.{json,txt}: the request body as sent
    (API key left out: it is a header) and the text the model reads."""
    model = a.model or s.require("llm.extractor_model")
    arts = screen_subset(lay, a.dataset, a.per_dataset)
    art = next((x for x in arts if a.doc_id in (None, x["doc_id"])), None)
    if art is None:
        print(f"{a.doc_id} is not in the {a.dataset} screen subset")
        return 2
    client = from_settings(s, model, None)
    ex = Extractor(s, client)
    system, user = ex.prompt(art)
    payload = client.request(system, user, ex.schema, ex.max_tokens, client.temperature)
    from tornado_dataset import config
    out = config.OUTPUT_DIR / "locref" / "prompts"                                   # as stage 66
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{client_slug(model)}_{a.dataset}_{slug_id(art['doc_id'])}"   # "qwen3.8": no with_suffix
    body_path, text_path = out / f"{stem}.json", out / f"{stem}.txt"
    write_json(body_path, {"note": f"server decoding: {client.decoding or 'default'}; "
                                           "the cache key includes it", "request": payload})
    print(f"request body: {body_path}")
    try:
        served = client.served_models()
        if model not in served:
            print(f"no rendered prompt: the server serves {served}, not {model} (screen_all.sh "
                  "switches models; run this while that model is up)")
            return 0
        r = client.rendered(payload)
    except Exception as exc:                      # server down, or no /tokenize
        print(f"no rendered prompt ({type(exc).__name__}: {str(exc)[:200]}); start the server "
              "with this model (vllm.sh up) for the text after the chat template")
        return 0
    text_path.write_text(r["text"], encoding="utf-8")
    print(f"prompt as the model reads it ({r['prompt_tokens']} tokens): {text_path}")
    return 0


def slug_id(doc_id: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(doc_id))


def client_slug(model: str) -> str:
    from tornado_dataset.locref.experiments import slug
    return slug(model)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--model", default=None, help="served model id (default: llm.extractor_model)")
    p.add_argument("--offline", action="store_true", help="answer from the cache only (no model check)")
    p.add_argument("--fresh", action="store_true",
                   help="ask every article again, ignoring cached answers (throughput, R1.6)")
    p.add_argument("--fewshot", action="store_true",
                   help=f"with the {tuning.FEWSHOT_K} examples of R3; the answers get their own files "
                        "(*_k3) and are compared with those without by 66 fewshot")
    sub = p.add_subparsers(dest="cmd")
    sc = sub.add_parser("screen")
    sc.add_argument("--datasets", nargs="+", default=None,
                    help="default: every dataset with a development part (Q8)")
    sc.add_argument("--per-dataset", type=int, default=20)
    sp = sub.add_parser("show-prompt", help="write the exact request for one screen article (and, "
                        "with the server up, the prompt after its chat template); calls no model")
    sp.add_argument("--dataset", default="geowebnews")
    sp.add_argument("--doc-id", default=None, help="default: the first article of the screen subset")
    sp.add_argument("--per-dataset", type=int, default=20)
    p.add_argument("--datasets", nargs="+", default=[])
    p.add_argument("--part", default="dev")
    a = p.parse_args()
    s = settings.load(a.config)
    if a.fewshot:
        s = s.with_overrides({"extractor.n_fewshot": tuning.FEWSHOT_K})
    lay = Layout(s)
    if a.cmd == "show-prompt":
        return show_prompt(a, s, lay)
    if a.cmd == "screen":
        a.datasets = a.datasets or development_sets(
            s, ["lgl", "geovirus", "trnews", "geowebnews", "harvey2017", "fgloctweet", "gandr"])
        # same articles for every candidate; scored with 66 recognition --part screen
        subsets = {name: screen_subset(lay, name, a.per_dataset) for name in a.datasets}
        return run(a, s, lay, subsets, "screen")
    if a.part in ("test", "all"):
        print("refusing: test parts (and whole datasets, which contain them) are run only by "
              "scripts/69_run_locref.py from a frozen release")
        return 2
    subsets = {name: load_part(lay, name, a.part)[0] for name in a.datasets}
    return run(a, s, lay, subsets, a.part)


if __name__ == "__main__":
    raise SystemExit(main())
