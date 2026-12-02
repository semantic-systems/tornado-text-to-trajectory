# Temporal tagging benchmark: setup and procedure

Results: [outputs/temporal_benchmark_report.md](../outputs/temporal_benchmark_report.md). Discussion:
[meeting_2026-11-29_tasks.md](meeting_2026-11-29_tasks.md#task-4-heideltime-vs-regex-vs-llm).

## Install (local, not in git)

HeidelTime is GPL-3. TreeTagger's licence does not allow redistribution, so both live in `local/tools/`, which
git ignores. They were downloaded on 2026-11-29.

```bash
mkdir -p local/tools/dl && cd local/tools/dl
curl -LO https://github.com/HeidelTime/heideltime/releases/download/VERSION2.2.1/heideltime-standalone-2.2.1.tar.gz
B=https://www.cis.uni-muenchen.de/~schmid/tools/TreeTagger/data
curl -LO $B/tree-tagger-MacOSX-M1-3.2.3.tar.gz   # Linux: tree-tagger-linux-3.2.3.tar.gz
curl -LO $B/tagger-scripts.tar.gz
curl -LO $B/english.par.gz
cd .. && mkdir -p treetagger/lib
tar xzf dl/tree-tagger-MacOSX-M1-3.2.3.tar.gz -C treetagger
tar xzf dl/tagger-scripts.tar.gz -C treetagger
gunzip -c dl/english.par.gz > treetagger/lib/english.par
tar xzf dl/heideltime-standalone-2.2.1.tar.gz
```

`text/temporal.py` sets `treeTaggerHome` in `heideltime-standalone/config.props` on first use. Java 8 or later is
needed (tested with Temurin 25).

## Run

```bash
python scripts/45_silver_validation_split.py
```

```bash
python scripts/47_temporal_benchmark.py
```

With the LLM arm. The run of 2026-11-30 used Qwen3-14B on the group server (`ssh aix`, needs the VPN), on the
free GPU 1, from the shared Hugging Face cache, bound to localhost only:

```bash
ssh aix 'CUDA_VISIBLE_DEVICES=1 HF_HUB_CACHE=/data/ghaith/huggingface_cache/hub HF_HUB_OFFLINE=1 nohup ~/venvs/vllm/bin/vllm serve Qwen/Qwen3-14B --host 127.0.0.1 --port 8000 --max-model-len 8192 --gpu-memory-utilization 0.90 > ~/vllm-logs/qwen3-14b.log 2>&1 < /dev/null &'
```

```bash
ssh -f -N -L 8000:127.0.0.1:8000 aix
```

`~/venvs/vllm` is a plain venv (system Python 3.12) with `pip install vllm` (0.34.0). Then:

```bash
python scripts/47_temporal_benchmark.py --llm
```

HeidelTime starts one JVM per article; with 6 in parallel, 166 articles take about 1.5 minutes. Answers are
cached under `data/interim/heideltime/` and `data/interim/llm_cache_temporal.jsonl`.

## What is compared

All systems get the same text: headline, the first two paragraphs and the rest, with curly apostrophes and quotes
made straight. Only day-granular values count. The truth is the local start dates of the target's tornadoes, where
local means the main time zone of the first state (`silver_slice.STATE_TZ`).

| system | what it is |
|---|---|
| regex (linker now) | `linking.stated_dates_typed`, kinds month_day_year, month_day, weekday |
| regex, fixed | the same weekday on the publication day is that day; yesterday, last night, overnight = −1 day; today, tonight, this morning/afternoon/evening = 0 |
| HeidelTime + TreeTagger | standalone 2.2.1, `-l english -t news -dct <publication date>` |
| HeidelTime, no POS | the same with `-pos no` |
| LLM | the served model at temperature 0, asked for every day-referring expression with its YYYY-MM-DD value (`temporal.LLM_PROMPT`), JSON schema enforced, reasoning off, 1,500 tokens |
| LLM, calendar | the same with the week up to the publication date listed with weekdays, the instruction to anchor on the publication date, and each distinct expression once (`temporal.LLM_PROMPT_CAL`), 3,000 tokens |
| LLM, thinking | the plain prompt with Qwen3's reasoning on, no schema (the JSON after `</think>` is read), 6,000 tokens; cached under `variant="thinking"` |
