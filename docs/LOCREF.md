# Location reference recognition — stages 60–69

The implementation of the *Location reference recognition pipeline: development and
experiment guide* (revision of 30 Nov 2026) and its step-7 *spatial role schema*. The
guide is the specification; this file says where each part lives, how to run the two
tracks of experiments, and what is still open.

**Track A — the standard task first.** Develop on public development data, freeze, run
once on the public held-out data and compare with the survey (Hu et al. 2023), EUPEG
(Wang & Hu 2019) and HumSet-467 (Cafferata et al. 2026). **Track B — the new data.**
Sample and annotate disaster news, then run the same frozen release on it once.

## Where the guide lives in the code

| guide | code |
|---|---|
| step 1 preprocess (NFC, offsets, metadata) | `locref/text.py`, `locref/datasets.py` (public datasets), `locref/corpus.py` (LexisNexis + Media Cloud) |
| step 2a LLM extractor (thinking off, greedy, schema, log-probabilities) | `locref/extract.py`, `locref/llm.py`, `resources/prompts/extractor_v1.txt`, `resources/schemas/extractor_v1.json` |
| step 2b NER members | `locref/members/`, `locref/runner.py`, `docker/locref/Dockerfile.member-*` |
| step 3 align and cluster (D5) | `locref/align.py` |
| steps 4–5 voting, agreement check (D6, D7) | `locref/vote.py`, `locref/calibration.py`; stacking: `locref/stacking.py` |
| step 6 adjudicator (D7) | `locref/adjudicate.py`, `pipeline.adjudicate` |
| step 7 role parser (D8), schema v3 with path roles (decision 43) | `locref/roles.py`, `resources/prompts/roles_v3.txt`, `resources/schemas/roles_v3.json`; annotator guidelines: [Spatial role annotation guidelines v3.0](https://claude.ai/artifact/9pp2Zd2g5U5a26BNgt2Dwc); reasoning and literature: the schema annex (v1 files kept for release `recog-v1.1`) |
| annotation by hand: places (decision 48), roles (decision 45) | `scripts/annotate.py`, `locref/annotation.py` (storage, checks, comparison; roles), `locref/marking.py` (places), `viewer/annotate.py` (the form), `resources/annotation/` (help texts, practice, demo) |
| D7/D8 option-probability readout, decision models | `locref/readout.py`, `llm.Client.option_probs`, `resources/prompts/*_readout_v1.txt` |
| step 8 output (D9) | `locref/pipeline.records`, `resources/schemas/output_v1.json` |
| D2 splits, Q8 | `locref/splits.py`, `[splits]` in the config |
| D10 protocol | `locref/scoring.py`, `locref/stats.py`, `locref/calibration.py` |
| published scores to compare with | `resources/published_scores.toml` |
| every setting | `resources/config.toml` (its SHA-256, and that of every resource file, is written next to every output) |

## How the held-out data are protected

* **Split modes** (`[splits.mode]`): `whole_test` (the whole dataset is the test part,
  as in the survey and EUPEG), `folds` (GeoWebNews: Gritta et al.'s fold 3 is the test
  part, folds 1, 2, 4, 5 are development) and `split` (published split, else one seeded
  draw flagged *provisional*). **Q8 (decided 1 Dec 2026): LGL, GeoVirus and TR-News are
  held out whole**, as in the survey and EUPEG. HumSet-467 is held out whole too:
  Cafferata et al. score all 467 documents.
* A dataset held out whole has no `train`/`dev` part: every development script refuses it.
* Stages 62, 63, 64, 65 and 68 refuse test parts and whole datasets. Single exception:
  `62 --reproduction`, which runs **one off-the-shelf member** on a whole dataset for the
  phase-3 exit check (it is never the LLM, and nothing is tuned on it).
* Every read of a dataset part is logged in `interim/locref/access_log.jsonl` (script,
  part, articles, split mode, purpose). Stage 69 refuses to run if the log shows a
  dataset held out whole being used in development (for example under an earlier split
  mode), or a test part read by anything other than 66, 69 or the reproduction check.
* The split actually used is stored once by stage 61 and compared on every read; a
  changed mode, seed or ratio stops the scripts until the old file is moved aside
  deliberately.
* Stage 69 runs test parts only from a frozen release: Q8 decided
  (`splits.q8_decided = true`), no placeholder in the settings it needs, a clean working
  tree under `src/` and `scripts/`, and a git tag at HEAD. `--allow-unfrozen` is for
  smoke runs; such outputs carry `"frozen": false`.

## Track A — the standard task

Run on the GPU server, with vLLM serving the model (BF16, both L40S, thinking off; see
"Serving a model with vLLM" below).
`<id>` is the served model id.

```bash
# phase 1 — data
python scripts/60_fetch_locref_data.py
python scripts/61_build_locref_articles.py datasets        # articles, splits, outputs/locref_ingest_report.md
docker build -f docker/locref/Dockerfile.member-stanza-flair -t locref-member-stanza-flair:0.1 .

# phase 3 exit — reproduce a survey score on a whole dataset (survey counting rule)
python scripts/62_run_ner_members.py --members stanza --datasets lgl --part test --reproduction
python scripts/66_score_locref.py reproduce --member stanza --dataset lgl

# phases 4–7 — development parts only (D=the datasets that have one)
D="geowebnews harvey2017 fgloctweet gandr"
python scripts/62_run_ner_members.py --datasets $D --part dev
python scripts/63_run_llm_extractor.py --model <id> screen --per-dataset 20     # D4 screen, every candidate
python scripts/66_score_locref.py recognition --part screen --datasets geowebnews harvey2017 fgloctweet gandr \
    --systems llm:<id> llm:<id2> ...                                           # the screen's quality, for the shortlist
python scripts/63_run_llm_extractor.py --model <id> --datasets $D --part dev         # or: docker/locref/screen_all.sh --part dev
python scripts/66_score_locref.py select --models <id> <id2> ...                # R1: the extractor
python scripts/63c_pick_fewshot.py                                              # R3: examples to annotate
docker/locref/screen_all.sh --fewshot <id> <id2> ...                            # R3: answers with the examples
docker/locref/screen_all.sh --tune                                              # R4 and decision 29, all of the following; or one by one:
python scripts/64_combine_locref.py calibrate --llm-model <id>                  # every model
python scripts/67_select_members.py                                             # D3, D6: one choice for all models
python scripts/68_tune_locref.py escalation --llm-model <id>                    # D7: every model; <id> must be served
python scripts/68_tune_locref.py adjudicator                                    # D7: one choice for all models
python scripts/68_tune_locref.py stack                                          # D6: vote or trained combiner, one choice for all models
python scripts/68_tune_locref.py readout --task adjudicator --llm-model <id> --decision-models pplx_decider sieve
python scripts/65_parse_roles.py --source gold --datasets gandr --part dev --model <id>
python scripts/68_tune_locref.py readout --task roles --llm-model <id> --decision-models pplx_decider sieve
python scripts/66_score_locref.py recognition --part dev --datasets $D \
    --systems member:stanza llm:<id> ensemble:dev-rules ensemble:dev-adj \
    --compare ensemble:dev-adj:member:stanza ensemble:dev-adj:ensemble:dev-rules

# rehearsal of phase 10 on the development parts, with the real models
docker/locref/screen_all.sh --final --part dev locref-gemma-4-31b
python scripts/66_score_locref.py gold --part test   # before the tag: counts of the held-out gold only (decision 34)
# phase 9 — freeze: commit, then tag (git tag recog-v1.1; decision 35)
python scripts/69_run_locref.py --check                                         # must say "ready"
# phase 10 — every model once on every held-out part, then the tables (decision 32)
docker/locref/screen_all.sh --final
# after the test: rebuild the tables from the stored outputs (published row added, decision 36; results: decision 37)
python scripts/66_score_locref.py final --part test
```

The comparison with the literature has two kinds of rows. **Re-run** rows (the survey's
approaches = our NER members, run in the same frozen release on the same articles) get
paired bootstrap intervals and McNemar tests with Holm correction. **Published** rows
(`--published`: EUPEG, survey, Cafferata et al.) are printed beside them but are never
tested, because no per-article output exists. Each published row names its paper's own
counting rule (`match`), re-implemented in `scoring.py`, and our systems are counted with
that rule before the number is put beside it:

| rule | paper | hit | partial overlap |
|---|---|---|---|
| `eupeg` | Wang & Hu 2019 | same string (case-insensitive), midpoints < 10 characters apart | miss + false positive |
| `survey` | Hu et al. 2023 §4.2 | identical span | ½ FP + ½ FN |
| `cafferata_exact` | Cafferata et al. 2026 | identical span after merging adjacent tags; "the X" = X | FP and FN |
| `cafferata_partial` | Cafferata et al. 2026 | any overlap (once per gold tag) | hit |

The survey prints only pooled scores; its per-dataset results come from the workbook in
its footnote 56. Its "formal texts" figure (Fig. 7) pools exactly LGL, GeoVirus and
TR-News. Best survey F1: LGL 0.755 and TR-News 0.823 (Flair NER OntoNotes), GeoVirus 0.931
(Flair NER).

Everything model-related is cached (`interim/locref/llm/<model>/cache_*.jsonl`), so stages
64–68 rerun on stored outputs without a GPU. `python scripts/00_selftest.py` checks
`locref/` without data (17 checks).

## Building the NER member images (phase 1, once per server)

Each member runs in its own image with its models inside, so the image digest pins code
and weights; members then run with `--network none`, one container per dataset part
(`locref/runner.py`). Run on the server from the repository root.

1. **Stanza + both Flair models** (no manual files; downloads about 3 GB at build time):
   `docker build -f docker/locref/Dockerfile.member-stanza-flair -t locref-member-stanza-flair:0.1 .`
2. **GazPNE2** needs one file placed by hand in `docker/locref/gazpne2/` (gitignored):
   `model.zip`, the trained model from the Google Drive link in the GazPNE2 README
   (github.com/xukehu/GazPNE2). Google Drive needs a browser: download it on your laptop and
   copy it over (`scp model.zip you@server:<repo>/docker/locref/gazpne2/`). Then
   `docker build -f docker/locref/Dockerfile.member-gazpne2 -t locref-member-gazpne2:0.1 .`
   (Python 3.7 image, GazPNE2 pinned to commit 41ccc8f). Two of GazPNE2's downloads are dead,
   and the build handles both (`docker/locref/gazpne2-build/`):
   - **BERTweet** (fairseq checkpoint `BERTweet_base_fairseq/`): public.vinai.io no longer
     resolves, and the only Internet Archive snapshot (12 Mar 2022) is truncated after
     247,698,005 of 1,237,836,670 bytes (its index records that length; ranges beyond it
     return nothing). The build rebuilds the checkpoint from VinAI's Hugging Face release
     `vinai/bertweet-base` at commit b349c12, every file sha256-checked (`fetch_hf.py`), with
     the original checkpoint's own args, tensor names and order and fp16 storage
     (`fairseq_args.json`, read from the truncated archive; the authors' save_dir removed),
     and stops unless the rebuilt model loads through GazPNE2's own call and its logits equal
     the Hugging Face model's on fixed sentences (max |diff| ≤ 1e-3, the tolerance of transformers'
     own RoBERTa conversion check; same top token at every
     position; `hf_to_fairseq.py`). A first limit of 1e-4, set without a reference, was
     exceeded by rounding alone on the server (max 1.75e-4 on logits of order 10; a wrong
     tensor changes them by order 1), so the published tolerance is used. Checked on 1 Dec 2026 against what survives of the
     original: bpe.codes is byte-identical, and the 81 original tensors in the truncated file
     (39.0 M of 184.1 M values; layers 2–11 and the LM head's layer norm) equal the rebuilt
     ones exactly. Hugging Face's `lm_head.bias` is all zeros; the trained output bias is
     `lm_head.decoder.bias`, which transformers loads last and the rebuild uses.
   - **transformers 3.1 weights**: its weight host cdn.huggingface.co is gone; the build points
     it at the S3 bucket that still serves the same legacy files for the three models GazPNE2
     loads (`patch_transformers_cdn.py`).
   - **Debian packages**: the python:3.7 images are Debian 11 (bullseye), which has moved to
     archive.debian.org; the build reads its packages from there.
   - **CPU only** (`[members.gazpne2] gpu = false`): GazPNE2's own models never use the GPU,
     and its internal Stanza 1.3 pipeline (torch 1.4, cuDNN 7) fails on the L40S on every
     document (`CUDNN_STATUS_EXECUTION_FAILED`). GazPNE2 catches such exceptions itself and
     returns no places, so the adapter counts them and the run fails (`--max-errors`,
     default 0), and stage 62 rejects 0 spans on a part of 20 or more documents.
   - **Offsets**: GazPNE2 strips each input text before counting offsets, so the adapter sends
     stripped pieces; and it returns a normalised string for the span it located ("John
     School" for "John's School", "23 rd St", "Harvey 2017"). Offsets are authoritative for
     every member: a span whose string has the same letters and digits as the text at its
     offsets (ignoring case, spaces, punctuation, possessive 's) keeps the original text and is
     counted `normalised_repaired`; any other mismatch is dropped (`dropped_mismatch`); both
     with examples in the run's `.meta.json`.
   - **Pieces that are too long** (3 Dec 2026): BERTweet takes at most 128 tokens, and a piece of
     400 characters can have more (GeoWebNews 138, "index out of range"). Only a piece that fails
     this way is halved at a space until it fits, and it is listed in `halved_texts` of the
     `.meta.json`. Parts that ran without an error (LGL, Harvey2017) are not affected.
   The image also fixes the cache folders (TORCH_HOME, STANZA_RESOURCES_DIR) and pre-downloads
   GazPNE2's Stanza 1.3 models, because members run offline with HOME=/tmp.
3. **Check**: `docker images --digests | grep locref-member`; write the two digests into the
   release notes. Then a dry run prints the exact `docker run` commands without running them:
   `python scripts/62_run_ner_members.py --members stanza gazpne2 --datasets geowebnews --part dev --dry-run`,
   and a real run on one small part shows the GPU is visible (`--no-gpu` falls back to CPU).
4. **nLORE** is not a member (decision 25).

If `docker build` fails on permission, your account needs to be in the server's `docker`
group (ask the administrator); `--gpus all` needs the NVIDIA container toolkit, which
`docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi` checks.

## Serving a model with vLLM on a shared server (part D)

`docker/locref/vllm.sh` runs this project's own vLLM server, kept apart from other users':
compose project, container (`locref-vllm-<you>`) and labels carry your user name; the port
(`LOCREF_PORT`, default 18000) is bound to 127.0.0.1; only the GPUs you name are used, and
`up` refuses GPUs that hold memory, a taken port, or a served name without the `locref-`
prefix; the server requires an API key created once in `~/.config/locref/vllm_api_key`;
the container runs as you, so the Hugging Face cache stays yours. The client refuses any
model id without the `locref-` prefix (`llm.SERVED_PREFIX`), so it cannot use someone
else's server by mistake. (The key keeps clients apart; it is not a secret from people who
can run `docker inspect`, which on a Docker host means root-equivalent users.)

1. `cp docker/locref/vllm.env.example docker/locref/vllm.env` and fill it in: pinned
   `VLLM_IMAGE`, the candidate's `LOCREF_MODEL` / `LOCREF_REVISION`, `LOCREF_NAME=locref-…`
   (also its id in `config.toml`), free GPUs (`nvidia-smi`), a free port (`ss -ltn`).
2. Gated models (Gemma): accept the licence on huggingface.co, then
   `HF_HOME=<HF_CACHE> huggingface-cli login` once (or set `HF_TOKEN`).
3. `docker/locref/vllm.sh up`, then `vllm.sh logs` until "Application startup complete",
   then `vllm.sh models` lists `locref-…`.
4. In the shell that runs the pipeline: `eval "$(docker/locref/vllm.sh env)"`. From a laptop:
   `ssh -N -L 18000:127.0.0.1:18000 you@server` and the same two exports.
5. Next candidate: `vllm.sh down`, change the three model lines, `vllm.sh up`.
   `vllm.sh status` shows only your containers.

## Track B — the new disaster-news data

```bash
python scripts/61_build_locref_articles.py corpus                       # LexisNexis + Media Cloud, dedup
python scripts/61_build_locref_articles.py sample-test --exclude <wikipedia validation ids> --role-dev 30
#   → mark the places blind in the form (two annotators, ≥ 20 % double), decide the differences: see "Annotating by hand"
python scripts/66_score_locref.py agreement data/annotation/<name>/export/<a>.jsonl data/annotation/<name>/export/<b>.jsonl   # human ceiling
#   → export/gold.jsonl in step-1 format at interim/locref/articles/test.jsonl (dataset "test", held out whole)
python scripts/69_run_locref.py --input interim/locref/articles/test.jsonl --test-set --out test --ner   # before the LLM server starts
python scripts/69_run_locref.py --input interim/locref/articles/test.jsonl --test-set --out test
python scripts/66_score_locref.py recognition --part test --datasets test \
    --systems frozen:test frozen-llm:test frozen-member:test:stanza --compare frozen:test:frozen-member:test:stanza
#   → two results: "test" (names) and "test-descriptions" (location descriptions), decision 49
python scripts/69_run_locref.py --input interim/locref/corpus/lexisnexis.jsonl --out corpus_ln   # corpus run
```

The test-set annotation runs in parallel with Track A phases 3–7; it needs only the frozen
guidelines. The same tagged release is used for both tracks.

### Annotating by hand: first the places (decision 48), then the roles (decision 45)

```bash
python scripts/annotate.py demo places                                   # try it: made-up texts, two annotators
python scripts/annotate.py demo roles
python scripts/annotate.py new test --task places --articles <step-1 file> --annotators kai julian
python scripts/annotate.py serve test                                    # prints a personal link for each person
python scripts/annotate.py export test                                   # each person's marks and the final ones
python scripts/annotate.py new test_roles --task roles --articles data/annotation/test/export/gold.jsonl --annotators kai julian
```

Everything about a project is in `data/annotation/<name>/`. For the places the form shows the plain text only. For the roles
the articles need marked references (`gold`): the form asks about the roles of a place, not whether it is one; a wrong
marking gets a tick in the last step. If only a part is marked by two people, make one project for that part with both
names and one project per person for the rest; with one person, `export/<name>.jsonl` is the result. Two annotators on two
computers: make the project once, copy the folder, let each use their own link, then copy `answers/<name>.jsonl` and
`practice/<name>.jsonl` back into one folder. Do not open the same project on two computers with the same link.
`export/gold.jsonl` holds the agreed and the decided answers, `export/<name>.jsonl` each person's own.

## What the data showed (30 Nov 2026, pinned copies)

| dataset | source | articles | gold spans kept | note |
|---|---|---:|---:|---|
| LGL | EUPEG 97d5b6c | 588 | 5,088 | byte-identical to Gritta et al.'s copy; 4,462 linked to GeoNames; survey table: 5,057 |
| GeoVirus | EUPEG 97d5b6c | 229 | 2,170 | **every** span shifted by one character, repaired. The file's 238 `<article>` strings include 9 empty, commented-out templates after `</articles>`: no duplicates exist (the guide's "230 unique texts, duplicates removed" should be corrected) |
| TR-News | EUPEG 97d5b6c | 118 | 1,317 of 1,319 | byte-identical to Gritta's; 115 spans shifted by 1–10 characters (repaired), 2 ambiguous (dropped) |
| GeoWebNews | Gritta 6947d46 | 200 | 2,718 toponyms | **not EUPEG**: EUPEG's copy predates Gritta's fix of six spans (9 Nov 2019), five of which are truncated there; 5 spans with negative offsets dropped |
| Harvey2017 | geoai-lab de6fada | 1,000 | 1,738 | 128 descriptions (C5, C10, C11), 1,610 toponyms |
| HumSet-467 | authors' repo 6dee1db | 467 | 7,745 | `gt_filtered_v2.json`, the only gold file and the one their metrics notebook scores: the improved annotation of Cafferata et al. §3.1 (their text: 8,213 toponyms, then 205 removed; the file holds 7,745: decision 25). No licence: used, not redistributed |
| GANDR | Zenodo 15612556 | 2,000 | 1,985 | 15 reports where the expression does not occur (no gold span) |
| FGLOCTweet | by hand, sha256 184c8fd… (1 Dec) | 9,346 of 9,435 | 5,758 | token-per-line BIOES file, no tweet ids or original text: text = tokens joined by spaces; one LOCATION class mixing names and descriptions ("16 KM ESE of Shimoda"), so gold level `reference`, scored under its own unit (view `units`, decision 10); paper: 9,405 tweets, 5,768 references; 89 exact duplicate tweets dropped; 15 malformed BIOES sequences read leniently; 14 tokens carry damaged characters from the distribution (decoded as Latin-1) |

GeoWebNews folds: Gritta et al.'s `ner.py` takes `sorted(annotations.keys())[80:120]` with
**string** ids, so fold 3 is positions 80–119 in string order ("170"…), which is also the
order of `GWN.xml`. The code's binary literal/associative map is the one used here.

The corpus is larger than the guide's planning figures: LexisNexis 24,917 articles / 21.3 M
words and Media Cloud 32,272 / 16.6 M (37.9 M words before deduplication; guide §1/§7: 12 M,
24 k). The longest articles have 13,855 and 17,041 words.

Article metadata (`scripts/61b_inspect_metadata.py`, 2 Dec 2026): every title and date the
raw files hold reaches the step-1 records; nothing is lost in parsing. Titles: LGL 588/588,
TR-News 118/118, GeoWebNews 200/200, none in the other datasets. Dates: LGL 588/588 and
TR-News 106/118, from `<dltime>`. In LGL that is the feed's download time ("2009-03-20
12:24:52-05"; the example's URL carries the same day), cut to the day. GeoVirus has only a
Wikinews URL, GeoWebNews a link (some with year and month in the path, not used: a date
taken from a URL would be ours, not the dataset's), GANDR the generation parameters (the
hazard is kept in `meta`), HumSet, Harvey2017 and FGLOCTweet nothing besides text and
annotations. The target corpus (LexisNexis, Media Cloud) has a title and a publication date
for every article, so the development data cannot show whether a model uses the date.

## Decisions taken in the code that you should check

1. **Survey reproduction target**: the survey counted 5,057 LGL toponyms where the file has
   5,088, and 2,167 / 1,300 for GeoVirus / TR-News against 2,170 / 1,319; a reproduction gap
   may come from that filtering, which the survey does not describe.
2. **GeoWebNews**: test = fold 3, development = folds 1, 2, 4, 5. The EUPEG score for
   GeoWebNews is on the whole dataset, so it is printed as "different evaluation set".
3. **GeoWebNews file**: Gritta's corrected copy instead of EUPEG's (one line in
   `datasets.SOURCES` to change if you prefer EUPEG's).
4. **Place-definition mapping** per dataset (`datasets.SCORING`, printed under every table);
   GeoVirus and TR-News: decision 32. GANDR is scored as accuracy (share of annotated descriptions recognised).
5. **GeoWebNews type mapping**, Harvey2017 levels (C5, C10, C11 = descriptions), NER label
   sets per member, NER-only toponyms default to literal — as before.
6. **Stacking (D6)**: stacker replaces only the toponym accept decision; features fixed in
   `stacking.py`; label = strict match; threshold = F1-best on the training folds; "beats
   the rule vote" = 95 % paired-bootstrap interval of ΔF1 (strict) above zero. When several
   stackers win, the simplest is kept (logistic regression, then TabICLv2, then
   TabPFN-3.5); a more complex one replaces it only if it beats it by the same criterion.
   *Now one choice for all models, at α = 0.01: decision 33.*
7. **Readout (D7/D8)**: next-token probabilities over option letters, no constrained
   decoding, renormalised over the letters (the mass held is reported); options asked in
   schema order and reversed. Adjudicator gold = a gold span overlaps the cluster (the
   readout cannot fix boundaries). Relation-class items: descriptions with exactly one gold
   relation; GANDR's class = OFFSET / NEAR / BETWEEN (schema v3).
8. **Decision-model check** (phase-1 exit): max |p − vendor p| ≤ 0.01 per option.
9. **Test-set strata**, McNemar and bearings — as before.
10. **FGLOCTweet** (development, description group). Its unit (Fernández-Martínez 2022, §3,
    Fig. 1, Table 1) is one proper-noun reference with an optional distance, direction,
    movement or time marker; lists, hierarchies and intersections are separate references
    ("48 St" and "32 Ave NE"). 35 % of its 5,758 spans sit next to another span. Gold level
    `reference`, scored under view `units`: offset and direction descriptions stay whole, every
    other description is scored through its accepted toponyms (kept whole only if it has none,
    so it still counts as a prediction); the gold is unchanged. Calibration skips descriptions
    outside the unit. Score tables add the same output `[unmapped: outermost]` to show the
    mapping's effect. A path or part-of description with exactly one name and no word that
    FGLOCTweet leaves outside its spans (along, on, near, at, …) is also kept whole, because
    movement and part markers sit inside its spans ("M1 northbound", "coast of Guatemala")
    while "along/on" never do; calibration leaves path and part-of descriptions in. Text is the tokens joined by spaces; exact duplicates are dropped
    (keep first); tweet ids are file positions.
11. **nLORE and FGLOCTweet**: nLORE was built and evaluated on FGLOCTweet (paper §4), so
    `datasets.TRAINED_ON` keeps it out of every ensemble run on FGLOCTweet (weights, τ,
    calibration, escalation), stage 67 refuses to pool it over FGLOCTweet, and its
    single-member FGLOCTweet score is printed with ‡. FGLOCTweet's gold is LORE output revised
    by hand, with no agreement reported, so it is treated as silver-like: it tests fine-grained
    names and marker descriptions in tweets; Harvey2017 and GANDR remain the main description
    development sets. The paper reports 9,405 tweets and 5,768 references; the file has 9,435
    tweets, 5,758 references after 89 exact duplicates are dropped.
12. **Phase-3 reproduction (2 Dec 2026, LGL, survey counting rule).** Stanza 1.10.1: 71.4 F1
    [69.7, 73.0] against the survey's 72.2 (−0.8): **reproduced**; the phase-3 exit is met.
    GazPNE2 (commit 41ccc8f, CPU, extract_location defaults): 67.4 [65.7, 69.1] against 68.9
    (−1.5): not within one point. Ruled out: code version (no functional change since March
    2022), the BERTweet rebuild (proven equivalent), CPU vs GPU, formal mode and `osmembed`
    (unused in both), the 31 extra gold spans (at most about 0.3 points). Remaining: GazPNE2's
    own evaluation script uses `single_person_c_t = 0.2` where extract_location uses 0.23, and
    reads a preprocessed LGL file that is not published (`data/test_data/formal/lgl_preproceed.json`),
    so its sentence splitting cannot be matched. The evaluation script's setting was fixed in
    `[members.gazpne2] model` before one diagnostic rerun, and is kept for every later run
    whatever that run shows; both runs are reported. The rerun (0.2) gave 67.4 again, with
    5,270 spans and 315 dropped by the span check (`dropped_mismatch`), almost all shifted by
    one or two characters. Cause, in our adapter: GazPNE2 counts its offsets in the NFKD-ASCII
    form of the text (`core.py` `extract_sim`: U+2019 to an apostrophe, then
    `strip_non_ascii`), so every dropped character (curly quotes, dashes, ellipses) shifts the
    later offsets of that piece. The adapter now maps them back character by character
    (`adapters.gazpne2_index_map`), and the span check compares letters without accents
    ("Compiegne" for "Compiègne"). A third LGL run measures the member as published, with
    nothing chosen on the result; all three runs are reported. *Third run (2 Dec 2026):* 69.6
    [68.0, 71.2] against 68.9 (+0.7): **reproduced**. 5,584 spans; the span check repaired 73
    by case and 199 by normalisation (hyphens and apostrophes GazPNE2 turns into spaces or
    drops, e.g. "Fargo-Moorhead") and dropped 2 still shifted by one or two characters ("42nd
    street", "soviet union"); 0 member errors; 31.4 s per 1,000 words on CPU. The first two
    runs' deficit was our offset handling, not the member. The two remaining shifts are left
    as they are (2 of 5,584 spans).
13. **D4 candidates (2 Dec 2026).** Official repositories at pinned commits, all BF16 and
    Apache-2.0 (`config.toml` `[[llm.candidates]]`). Ministral 3 14B is taken from Mistral's
    `-BF16` repository (the plain Instruct repository is FP8) and needs Mistral's vLLM loading
    flags. Muse Glimmer 30B (reasoning strength low–xhigh) and K2 Horizon 7B (always opens a
    think block; effort low–high) cannot turn reasoning off and are excluded, so every
    candidate runs as a greedy single-pass extractor with the same budget: Qwen3.8-27B,
    Gemma 4 26B-A4B, Ministral 3 14B, Gemma 4 E4B, and Gemma 4 31B — added before any screen
    result because it is served anyway as the Sieve decision model's base (D7/D8) and passes
    every hard filter (62.5 GB in BF16, about 25 GB left for the KV cache). Three of the five
    are Gemma models: their GANDR results carry the family flag.
14. **D4 screen (2 Dec 2026).** Every candidate is screened on the same 20 development
    articles per dataset (ids fixed in `interim/locref/llm/screen_ids_<dataset>.json` by the first
    screen; a screen with other articles is refused) and scored with `66 recognition --part
    screen`. vLLM's greedy decoding is not bit-reproducible across runs (batch composition
    changes the arithmetic: the two Qwen3.8-27B screens differed slightly in output tokens), so
    the cached answers are the record of every run, and results are always computed from them.
15. **First full D4 screen (2 Dec 2026): two failures were our setup, fixed before any F1
    was read.** Diagnosed with `scripts/63b_diagnose_screen.py` from the stored answers.
    (a) Ministral 3 14B: all 80 requests rejected (400 "chat_template is not supported for
    Mistral tokenizers") because `chat_template_kwargs` was sent to every model. A candidate's
    own `chat_template_kwargs` now replaces the `[llm]` default; Ministral's is empty (it has no
    reasoning mode; `ThinkingOn` still checks every answer). (b) Gemma 4 E4B (47 of 80) and
    31B (10 of 80) were cut off at `max_tokens`: 57 answers, each 98–99 % whitespace after
    the first mention, always right after `category`, before the required `adjectival` and
    `nested`. Our reading: the model would have closed the object there, the grammar forbade
    `}`, and of the tokens it allowed, greedy decoding chose whitespace until `max_tokens`.
    Same 9 articles for both models where both failed. Fix for every candidate, not only Gemma: no free whitespace inside
    schema-constrained JSON (`--structured-outputs-config` in `compose.yaml`,
    `llm.json_whitespace = "none"`, part of every cache key). vLLM 0.34 allows this only with
    an explicit backend, so the backend is fixed to xgrammar (`llm.structured_backend`, also in
    the key); before, `auto` chose it per request. This fix was rejected after the next
    screen (decision 17).
16. **Extractor prompt v2 (2 Dec 2026, decided by Kai before any screen F1 was read).** v1
    never told the model which keys an answer has; vLLM enforces the schema while decoding
    but does not show it to the model. v2 (`prompts/extractor_v2.txt`) adds two output rules:
    the `{"mentions": [...]}` wrapper, and the six keys of a mention in schema order
    (`adjectival` false for a description, `nested` empty for a toponym). The definitions
    block, which the adjudicator reuses, is unchanged. v1 stays in the repository as the
    prompt of the first screen. To see what a model gets: `63 --model <id> show-prompt
    --dataset <d> [--doc-id <id>]` writes the request body to `outputs/locref/prompts/`
    and, with that model's server up, also writes the prompt text after its chat template
    (from vLLM's `/tokenize` and `/detokenize`).
17. **No-whitespace JSON rejected (2 Dec 2026, decided by Kai before any screen F1 was
    read).** The second screen (prompt v2, `json_whitespace = "none"`) collapsed for two
    models: Qwen3.8-27B answered `{"mentions":[]}` for 79 of 80 articles (median 7 output
    tokens, against 244 in the first screen), Ministral 3 14B for 56 of 79, and Gemma 4 E4B
    apparently for all 80 (exactly 6 output tokens per answer, the length of
    `{"mentions":[]}`), while Gemma 4 26B-A4B (6.7 mentions per answer) and 31B (7.2, no
    answer cut off) worked under the same prompt and setting. Our reading:
    models that write formatted JSON lose the token they would choose after `{"mentions":`
    and `[`, and greedy decoding then takes `]`. A token-level constraint that helps one
    family and silences another is not neutral, so it is dropped: whitespace as vLLM allows by
    default, with the backend still fixed to xgrammar (`llm.json_whitespace = "any"`,
    `llm.structured_backend`, both in every cache key). The Gemma loop is addressed by prompt
    v2 (the keys are listed); an answer still cut off at `max_tokens` is a failure, as
    always. Decoding settings are judged on the screen subset by valid, cut-off and empty
    answers only. The answers of both rejected settings stay in the caches.
18. **Third D4 screen and the shortlist rule (2 Dec 2026, decided by Kai before any screen F1
    was read).** Prompt v2, whitespace allowed, xgrammar: Qwen3.8-27B and the three Gemma 4
    models 80 of 80 valid, nothing cut off (6.5 to 7.5 mentions per answer, 17 to 19 empty
    answers each, the same articles naming no place). Ministral 3 14B 78 of 80: one answer
    on `geowebnews:0` was genuine and long (81 mentions, 74 distinct) and stopped at
    `max_tokens_extract = 4096`; the other (`geowebnews:299`, "India" 82 times) looks like a
    repetition loop. The limit is raised to 8192 for every model; a cached answer that was
    cut off under a smaller limit is asked again (`llm.Client.complete`), a complete one is
    reused, so only cut-off answers change. Shortlist rule: the screen is a validity filter
    only. Every candidate with all screen answers valid, none cut off and confidences present
    goes on to the full development parts, where the extractor is chosen; screen F1 is
    reported, never used to rank (80 articles give confidence intervals several points wide).
    Result at 8192: Ministral's `geowebnews:0` answer is complete and valid; `geowebnews:299`
    ran on to the new limit ("India" 166 times in 27,763 characters), a repetition loop of
    the model. Ministral 3 14B (79 of 80) fails the filter; Qwen3.8-27B, Gemma 4 26B-A4B,
    Gemma 4 31B and Gemma 4 E4B go on to the development parts.
19. **Article metadata and empty prompt lines (2 Dec 2026, decided by Kai).** The prompts no
    longer show a title or date line when the field is empty (`extract.OMIT_WHEN_EMPTY`,
    applied by `fill` to every prompt: extractor, adjudicator, roles, readouts); before, the
    model saw `Title:` and `Date:` with nothing after them for most development articles.
    Ingest is robust for any future dataset: every reader looks up its title and date under
    a list of common field names (`datasets.TITLE_FIELDS`, `DATE_FIELDS`, first non-empty
    wins, the source field kept as `meta.date_field`); titles are NFC with whitespace
    collapsed; dates become one calendar day, YYYY-MM-DD, from ISO 8601 (with time and zone),
    YYYYMMDD, YYYY/MM/DD, RFC 2822, month names or Unix time, as written in the source (no
    time-zone conversion). Ambiguous or impossible dates ("03/04/2019", "2009-02-30", a year
    alone) are not guessed: the date stays empty and the value is kept in `meta.date_raw`.
    Stage 61 reports titles, dates and unparsed dates per dataset and points to
    `61b_inspect_metadata.py` when a dataset has neither. Existing records keep their dates
    (LGL's `dltime` gives the same day as before); splits are unchanged (they depend on ids
    only). The four shortlisted candidates are screened again with the new prompt rendering;
    the screen F1 table could be read before this decision, which concerns missing metadata,
    not scores, and screen F1 ranks nothing (decision 18).
20. **R1 result (2 Dec 2026): Gemma 4 31B is the extractor.** Development parts, zero-shot,
    every run `--fresh` on GPUs 0 and 4 (`outputs/locref/select_dev.{md,json}`). Macro
    (strict F1; GANDR strict accuracy): Gemma 4 31B 77.0, Gemma 4 26B-A4B 71.7, Gemma 4 E4B
    60.8, both significantly lower (Holm, α = 0.01). Qwen3.8-27B fails the entry condition
    (R1.3): 1,394 of 1,395 answers valid, one cut off at 8,192 tokens (GeoWebNews 144).
    Diagnosis (`63b --part dev`): a repetition loop, 146 mention texts of which one is
    distinct ("European", associative, adjectival; the article contains it 16 times), 25,151
    characters; its 1,394 valid answers need at most 4,005 output tokens (95th percentile
    1,099). The exclusion is therefore a model failure, not the output budget, and R1 stands
    as pre-registered.
    *Sensitivity analysis* (`66 select --sensitivity`, added after the result, decides
    nothing; `select_dev_sensitivity.md`): with the entry condition ignored, Qwen3.8-27B
    (macro 76.4) is tied with Gemma 4 31B (difference 0.6 points, 99 % interval [−2.6, 3.9],
    p = 0.63, Holm-corrected 0.63) and would be chosen as the faster (9.1 against 11.9 s per 1,000 words). Without
    GANDR, Qwen3.8-27B leads (73.5 against 71.8); GANDR was generated by Gemma 3 27B, so
    Gemma 4 31B's lead rests on the dataset of its own family (choice A, R1.7: reported, the
    selection stands). Qwen3.8-27B's span confidences are better calibrated (ECE
    0.119 / 0.414 for toponyms / descriptions against 0.202 / 0.554). All three are reported
    with the decision. Accepted limitation: an entry condition of zero cut-offs is strict
    (one article in 1,395 decided the selection); it was set to protect the corpus run, where
    a cut-off answer is a lost article.
21. **Extractor prompt v3: names inside names (3 Dec 2026, after the R1 result).** Definition 1 in
    v1 and v2 contradicted itself: a facility is a toponym, but a toponym inside a longer name is
    also its own toponym, which would mark "Joplin" inside "Joplin Regional Airport" as well. v3
    says: the full name of a place is one toponym and a name inside it is not marked again; the
    name of an organisation is a toponym only when its building or site is meant ("a fire at the
    Joplin Fire Department"), otherwise only the place name in it is ("the Joplin Fire Department
    said" → "Joplin", associative). Evidence: the development gold marks the whole name of a
    facility in 61 cases and never only the place inside (`63e_inspect_facility_names.py`).
    Definition 2 was made consistent too: "at the airport" was called a toponym although it is no
    name (now: not marked); several relations in one phrase are one description, as in the role
    parser's prompt ("2 miles north of Moore near I-35"), with the category of the first; a plain
    list of names is separate toponyms. The adjudicator receives the same definitions. The R1 runs
    used v2, so the extractor is selected again with v3 (R5).
    *Clarified from the error list (R5.4, 3 Dec 2026, before the run):* a toponym has no leading
    "the" and no final "'s"; names in a hyphenated compound are marked on their own; names of
    peoples and languages are adjectival toponyms, a name in front of a noun is not adjectival; an
    address ends before the city; a storm's name is no toponym; associative and adjectival
    occurrences are listed too. Decided by Kai: a region at the end is not part of a description
    ("2 km west of Joplin" and "Missouri"), which is the rule for "Joplin, Missouri". Habits of
    single datasets were not copied (FGLOCTweet "M2 westbound", Harvey2017 whole addresses with
    city and postal code).
22. **Placement of the LLM's mentions fixed (3 Dec 2026, before the second selection).** A mention
    was searched as a plain string, so "Africa" could be placed inside "African" and "US" inside
    "RUSSIA". It is now placed at whole words only (`align._find`). This changes the scores of the
    stored v2 answers as well, so the R1 table is computed again from them
    (`select_dev_v2_placement.*`) and reported beside the original: otherwise the effect of the
    fix and of the prompt could not be told apart. **Result:** the fix changes little and not the
    choice. Macro (strict) with v2 answers, before → after: Gemma 4 31B 77.0 → 77.1, Qwen3.8-27B
    76.4 → 76.7, Gemma 4 26B-A4B 71.7 → 72.1, Gemma 4 E4B 60.8 → 61.4.
    While reading this table, bootstrap p-values of exactly 0 were found (stored as 0, shown as
    0.0001); they are now (count + 1) / (resamples + 1), so never 0. No decision changes.

23. **Calibration of equal confidences fixed (3 Dec 2026, before any calibration was used).** The
    isotonic map did not pool equal scores, so all mentions with the same confidence got the value
    of the worst of them. Confidences of exactly 1.0 are common, so most mentions could have been
    set to 0. The map now equals scikit-learn's. The ECE in the R1 tables is computed on raw
    confidences and is not affected.

24. **R5 result (3 Dec 2026): Gemma 4 31B stays the extractor.** Second selection, prompt v3,
    development parts, rules of R1 (`outputs/locref/select_dev_extractor_v3.{md,json}`). Macro
    (strict F1; GANDR strict accuracy), v2 → v3, both with the placement fix (decision 22):

    | model | macro v2 → v3 | without GANDR v2 → v3 | entry condition (v3) |
    |---|---|---|---|
    | Gemma 4 31B | 77.1 → 79.7 | 72.0 → 73.6 | pass |
    | Qwen3.8-27B | 76.7 → 77.3 | 73.9 → 73.8 | fail: 1,394 of 1,395 valid |
    | Gemma 4 26B-A4B | 72.1 → 76.9 | 66.3 → 70.4 | pass |
    | Gemma 4 E4B | 61.4 → 61.6 | 62.4 → 62.4 | fail: 1,393 of 1,395 valid |

    Only the two models that pass are compared: Gemma 4 31B is significantly better than Gemma 4
    26B-A4B (2.8 points, 99 % interval [0.7, 5.1], p = 0.0016). Without GANDR the choice is the
    same, but Qwen3.8-27B, which is not eligible, is level with Gemma 4 31B there. The v3 wording
    was clarified from errors on these same development parts (R5.4), so the v2 → v3 gain is not
    an unbiased estimate. By R5.5, Gemma 4 31B is the primary system, and Qwen3.8-27B and Gemma 4
    E4B are the comparison models; both are admitted although they fail the entry condition, as
    R4.1 says for Qwen3.8-27B. The prompt is now final, except for the few-shot examples (R3).
    *Sensitivity analysis* (decides nothing; `select_dev_extractor_v3_sensitivity.md`): with the
    entry condition ignored, Qwen3.8-27B is tied with Gemma 4 31B (2.4 points lower, 99 % interval
    [−0.2, 5.0], p = 0.017, Holm-corrected 0.017) and would be chosen as the faster (9.7 against
    12.2 s per 1,000 words), as with prompt v2. The entry condition therefore decides between these
    two in both selections, and the paper says so.
    *Report extended after the result (Kai, 3 Dec 2026):* the R1 table also shows the relaxed macro
    scores and the paired differences without GANDR. They are only reported.

25. **nLORE left out, HumSet-467 used as published (decided by Kai, 3 Dec 2026).** The authors are
    not contacted.
    - *nLORE* has no public code, and it was trained on FGLOCTweet, one of the four development
      datasets, where it could not have voted (decision 11). The members are Stanza, the two Flair
      models and GazPNE2. Its published scores stay in the comparison table.
    - *HumSet-467*: the gold file has 7,745 toponyms, the paper's numbers give 8,008 (8,213 − 205),
      so 263 (3.3 %) are unexplained. The file is the one the authors' own notebook scores. It is
      used as it is, and the paper reports the difference.

26. **Gemma 4 26B-A4B added as a comparison model (decided by Kai, 3 Dec 2026).** Decided after the
    R5 scores were known, and before any few-shot, voting or held-out result of the pipeline was
    looked at. Reason: it is almost four times as fast as Gemma 4 31B (3.2 against 12.2 s per 1,000
    words), 2.8 points lower (macro), and passes the entry condition. Gemma 4 E4B stays, so no model
    is dropped because of its result. The comparison models are now Qwen3.8-27B, Gemma 4 26B-A4B and
    Gemma 4 E4B, all tuned by R4; Gemma 4 31B stays the primary system.

27. **Few-shot result, extractor alone (3 Dec 2026).** Development parts, macro as in R1
    (`outputs/locref/fewshot_<model>.md`). The last column is what R3.6 would decide per model; it
    was replaced by decision 28 before any model was tuned.

    | model | without → with examples | difference [99 %] | p | unusable answers | R3.6 |
    |---|---|---|---|---|---|
    | Gemma 4 31B | 79.7 → 80.8 | 1.1 [−0.2, 2.5] | 0.034 | 0 → 0 | no examples |
    | Qwen3.8-27B | 77.3 → 79.1 | 1.8 [−0.6, 4.1] | 0.050 | 1 → 0 | no examples |
    | Gemma 4 26B-A4B | 76.9 → 79.3 | 2.4 [0.6, 4.2] | 0.0006 | 0 → 0 | examples |
    | Gemma 4 E4B | 61.6 → 64.5 | 2.9 [−0.6, 6.3] | 0.035 | 2 → 1 | no examples |

    All four models score higher with the examples, but only one difference is significant at
    α = 0.01, the level fixed before the run. The paper reports "these three examples", not few-shot
    prompting in general: they show only two kinds of descriptions.

28. **Few-shot examples: one decision for all models, on the tuned systems (decided by Kai, 3 Dec
    2026).** Replaces R3.6.
    - *Why*: R3.6 would give the examples to Gemma 4 26B-A4B only, so the comparison between the
      models would also compare with and without examples.
    - *Rule*: each of the four models is tuned twice (R4), without and with the examples. The score
      of a tuned system is the mean of its strict toponym F1 and strict description F1 on the
      development parts (the score of R4.2). All models use the examples if the average score of the
      four is higher with them and they cause no more unusable answers in total; otherwise none does.
    - *No significance threshold*: the examples are a setting, like the voting settings, and the best
      score wins (R4.2). Interval and p-value are reported. Parts that need extra runs (NER members,
      adjudicator) must still be significantly better than leaving them out.
    - *To report*: the rule was changed after the result of decision 27 was seen (all four models
      better with the examples, 3 unusable answers without and 1 with), and before any system was
      tuned. No held-out data was used. The paper gives the development scores of both versions for
      all four models.
    - *Stackers are scored on articles they were not fitted on.* Otherwise a version with a stacker
      would have an unfair advantage in this comparison. The same now holds for escalation tuning.
    - *Result (3 Dec 2026)*: **all models use the examples.** Score of the tuned systems without → with
      examples: Gemma 4 31B 80.9 → 80.4, Qwen3.8-27B 78.3 → 79.9, Gemma 4 26B-A4B 77.7 → 78.6, Gemma 4
      E4B 71.8 → 74.7; average 77.2 → 78.4 (+1.2, 99 % interval [+0.3, +2.1]). Gemma 4 31B is slightly
      worse with them because only its version without examples keeps the adjudicator (R4.3).
    - *Escalation, to report*: the three dispute margins gave the same F1 for every model, so the 12
      points of R4.3 hold only 4 different settings. The Holm correction over 12 stays as fixed; over 4
      every decision is the same. With the LLM alone, every toponym is "near the threshold", so the
      adjudicator checks all of them.
29. **One simpler pipeline for all models (4 Dec 2026, after the development results; asked for by
    Kai).** The first tuning chose no NER member for any model. The cause was the rules, not the
    members: in the member selection, no rule let the LLM's names stand while several members together
    add one it missed. The errors were analysed on the development parts only; no held-out data was
    read. The paper says that these rules were made after seeing development results, and reports every
    row below.
    - *Clean-up, two rules that enforce our guidelines*: a name loses a final "'s" (in the development
      data a final "'s" was wrong 309 times and right 0 times), and a name the LLM marked once counts
      wherever the article uses it.
    - *Vote*: a name counts if the LLM marks it, or if two of three NER members do (Stanza, Flair CoNLL,
      GazPNE2). The voters vote on exact spans; of overlapping names the one with more votes stays, then
      the longer one. This replaces the cluster overlap, the boundary rule and the category weights.
    - *One choice for all models*, by the average score (R4.2), as for the examples (decision 28). This
      replaces the tuning per model (R4.1, R4.2) and the files in `resources/tuned/`. All choices are in
      `config.toml`.
    - *Harvey2017 was scored wrongly*, for every system. Its authors (Hu et al. 2023, Table 1) annotate an
      address with city, state and postal code as one unit, keep only intersections, multiple areas and
      road segments whole, and leave "near", "downtown" or "area" out. Final full stops are annotated
      inconsistently and no longer count. Gemma 4 31B (with examples): 58.4 → 82.0. The extractor selection
      (R5) does not change: 31B stays first.
    - *Result* (development parts, strict; score = mean of toponym and description F1):

      | step | 31B, GeoWebNews | 31B, score | average score of the four models | p, average |
      |---|---|---|---|---|
      | LLM alone | 84.0 | 82.2 | 76.5 | |
      | + three examples | 85.1 | 83.0 | 78.1 | 0.0002 |
      | + no final "'s" | 88.3 | 84.6 | 79.0 | 0.0002 |
      | + repeated names | 89.1 | 85.0 | 80.6 | 0.0002 |
      | + NER members | 90.4 | 85.8 | 82.1 | 0.0002 |

      The NER members and the examples help each of the four models.
    - *Tried, not used*: a majority of three LLMs (as good as one LLM with the NER members, three times
      the cost), and a trained combiner (logistic regression: 89.8 against 90.4 for 31B; it clearly helps
      only the smallest model; `68 stack` reports it).
    - *Adjudicator*: tested once more for names only the NER members found, names only the LLM found, or
      both (`68 escalation`, `68 adjudicator`), and used only if it helps all models together (R4.3). Result:
      decision 31.

30. **Two more clean-up rules, from an error analysis (4 Dec 2026; asked for by Kai).** The development
    articles were split at random into two halves (SHA-256 of `errors-2026-12-04|<doc_id>`, even = A).
    Errors were read in half A only. Every idea was tested on both halves and kept only if it also
    helped on half B, whose errors were not read for these rules (the analysis for decision 29 had covered
    all development articles). No held-out data was read.
    - *Organisations*: a name that the LLM itself calls associative and a building or "other" is the name
      of an organisation ("New York Times"), which our guidelines do not mark. Half B: +1.2 points on average
      over the four models (p = 0.0002).
    - *Trimmed names*: besides the final "'s", a name loses a leading "the" and the rest of a compound
      ("Texas-based", "anti-Russian"). Half B: +0.1 (p = 0.004).
    - *Correction*: for Harvey2017, the postal code of an address was counted a second time, as a wrong answer,
      for every system. The results table of decision 29 has this error; this one replaces it.
    - *Result* (development parts, strict; score as in R4.2; `68 steps` computes it):

      | step | 31B, toponyms | 31B, score | average score of the four models | p (Holm), average |
      |---|---|---|---|---|
      | LLM alone | 84.0 | 82.4 | 76.7 | |
      | + three examples | 85.1 | 83.3 | 78.3 | 0.001 |
      | + names trimmed | 88.7 | 85.1 | 79.3 | 0.001 |
      | + no organisations | 89.0 | 85.3 | 80.1 | 0.001 |
      | + repeated names | 89.8 | 85.6 | 82.1 | 0.001 |
      | + NER members | 90.9 | 86.3 | 83.6 | 0.001 |

    - *Tried, not used*: several LLMs voting together (at most +1 point on GeoWebNews, at two to three times the
      cost); the LLM's answer without examples as an extra vote; names marked the same way in the whole
      corpus (better on news, worse on tweets, and one article's result would depend on the others); a road
      and its travel direction as one description (+1 to +3 on FGLOCTweet, but it never applies in the
      news articles); a confidence threshold; no names in lower case.
    - *Remaining errors*: 100 errors of half A were drawn at random (`random.Random(20261204)`) for a check by
      hand. Claude's verdicts: 50 pipeline mistakes, 22 wrong labels, 28 cases where the dataset follows another
      rule than our guidelines. Kai's independent verdicts: decision 31. In GeoWebNews, 98 % of the place names used
      literally (types Literal and Mixed) are found; the weak spots are place names inside names of
      organisations (68 %) and organisations used as places (56 %).

31. **The adjudicator checks names that only the LLM found (4 Dec 2026).** Chosen by the rule fixed before
    (R4.3, `68 adjudicator`): the best option, if it is significantly better than no adjudicator for the four
    models together. If no NER member marks the same name and the LLM's calibrated confidence is below
    τ = 0.9, the same LLM sees the article again and keeps or rejects the name. Then the rule for descriptions
    is applied again, with the checked names; a description that is still not accepted is checked itself if its
    confidence is just below τ (0.7 to 0.9). Average score by what is checked:

      | checked | average score | difference [99 %] | p (Holm) | share checked |
      |---|---|---|---|---|
      | nothing | 83.6 | | | |
      | names only NER members found | 83.3 | −0.3 [−0.7, +0.1] | 0.095 | 11.2 % |
      | **names only the LLM found** | **83.9** | +0.3 [+0.1, +0.6] | 0.006 | 9.5 % |
      | both | 83.6 | +0.0 [−0.5, +0.5] | 0.945 | 20.7 % |

    - The gain is small and not equal: +1.0 for Gemma 4 E4B, +0.3 for 31B, +0.1 for Qwen3.8-27B, −0.1 for
      26B-A4B.
    - `68 steps` now ends with the adjudicator's row.
    - *Check of 100 remaining errors* (decision 30, so before the adjudicator), by Kai and, independently, by
      Claude: pipeline wrong 43 / 50, label wrong 39 / 22, different rule 7 / 28, unsure 11 / 0. The
      verdicts agree in 62 rows (κ = 0.44). Most differences are between "label wrong" and "different rule". For
      the question whether the pipeline made a mistake, 76 of the 89 rows Kai was sure about agree (κ = 0.71).
      Of the 28 errors in GeoWebNews that both call a pipeline mistake, 14 are missed or badly cut names that
      GeoWebNews itself types as associative ("Saudis", "US dollars").

32. **The final test, fixed before it runs (4 Dec 2026).** One command, `screen_all.sh --final`, runs the four
    tuned models once on every public part that development never read (`evaluation.held_out`), and writes
    `outputs/locref/final_test.md` and `final_test_models.md`.
    - *Data*: LGL, GeoVirus, TR-News and HumSet-467 whole, GeoWebNews fold 3, and the test parts of Harvey2017,
      FGLOCTweet and GANDR. The last three are new: the guide (§4) uses these datasets for development only, but
      their test parts were never read, and no other public data tests location descriptions. The tweets in
      FGLOCTweet repeat fixed patterns (traffic reports), so its test part resembles the development part.
    - *Comparisons* (`66 final`): the Gemma 4 31B pipeline against the same without the adjudicator, the LLM
      alone and each NER member; as a second family, against the pipelines of the other three models (R4.6).
      Published scores stand beside the primary pipeline only, never beside the best system on the test data.
    - *Place definitions*, settled from the papers and not from the data. GeoVirus: buildings, POIs, street names
      and rivers are not annotated (Gritta et al. 2018, §4.3), so our POIs, roads and addresses do not count, and
      neither do facilities of the NER members; adjectival forms are not annotated either (Gritta et al. 2020,
      §4.6). TR-News: adjectival forms are annotated and count (same paper, §2.1); before, they were dropped.
    - *Corrections to stage 69*, found in the rehearsal: the NER members run before the LLM server starts (both need
      the GPU) and once for all models; a request without an answer stops a part instead of counting as "no
      place"; the role parser, which is not tuned yet, runs only on an articles file; a finished part is never
      run again.
    - *Rehearsal (7 Dec 2026)*, `--final --part dev` with Gemma 4 31B, the NER members and the LLM run anew: GeoWebNews
      91.3, Harvey2017 85.6, FGLOCTweet 81.5 (strict F1), GANDR 99.5 (accuracy). The tuning gave 91.2, 85.6 and 81.5
      (decision 33); the 0.1 comes from asking the LLM again. The NER members take 1.5 hours on the development parts
      (GazPNE2 runs on the CPU).
    - The primary result of the study stays the annotated disaster-news test set (Track B, guide §5).
    - Kai confirmed the test parts of Harvey2017, FGLOCTweet and GANDR, each with its own task and measure
      (decision 33).

33. **Open before the freeze: trained combiner and adjudicator prompt; scores are kept apart (4 Dec 2026, asked
    for by Kai).**
    - *Trained combiner instead of the vote (D6).* TabPFN, TabICL and logistic regression were compared with the
      vote in the first tuning (3 Dec), per model and with the older pipeline; the winner differed from model to
      model. Decision 29 kept the vote, but for the new pipeline only logistic regression had been compared. `68 stack`
      now decides once for all four models, as for every other component: a combiner replaces the vote only if it is
      significantly better (α = 0.01, Holm); of several, the simplest stays (logistic regression, TabICLv2,
      TabPFN-3.5). It learns from all development sets; every article is decided by a combiner trained on other
      articles. *Result (7 Dec 2026): the vote stays.* Strict F1, average of the four models:

      | | GeoWebNews | Harvey2017 | FGLOCTweet | selection score | difference [99 %] | p (Holm) |
      |---|---|---|---|---|---|---|
      | vote | 88.1 | 82.1 | 78.3 | 83.6 | | |
      | logistic regression | 88.2 | 80.4 | 77.9 | 83.3 | −0.3 [−0.9, +0.3] | 0.30 |
      | TabICLv2 | 88.9 | 76.2 | 77.4 | 83.0 | −0.6 [−1.6, +0.3] | 0.30 |
      | TabPFN-3.5 | 88.8 | 76.4 | 77.6 | 83.0 | −0.6 [−1.6, +0.4] | 0.30 |

      The two foundation models are better on GeoWebNews, mostly for Gemma 4 E4B (81.0 → 84.3), and clearly worse on
      Harvey2017 (−6 points): a combiner learns from the news articles, which are most of the rows, and that does
      not carry over to the tweets.
    - *Adjudicator prompt v2.* Version 1 says that several annotators disagreed, although only the LLM marked the name, and
      gives its place in the text only as character numbers, so with a repeated word the LLM cannot tell which one is
      meant. Version 2 marks the passage in its sentence and asks for the reason before the decision. Version 3 (asked
      for by Kai, 7 Dec) also lists the names that only NER members proposed and that overlap the passage, with how many
      of the three proposed each. Reason: for Gemma 4 31B, 66 of the 225 names checked overlap such a name, and in 31 only
      that name is right ("Louisiana" in "Louisiana Purchase"); 12 of these 31 have one member vote and are lost unless
      the adjudicator shortens the passage itself. Risk: in the other 35 the NER name is wrong, and checking names only
      the NER members found lowered the score (decision 31). Both versions are further options in `68 escalation`, chosen
      by the same rule (R4.3). Filled examples: `outputs/locref/adjudicator_prompt_v*_example.txt`.
      *Result (7 Dec 2026): prompt v3* (`68 adjudicator`, `config.toml`). Selection score, average of the four models:

      | checked | GeoWebNews | Harvey2017 | FGLOCTweet | selection score | difference [99 %] | p (Holm) |
      |---|---|---|---|---|---|---|
      | nothing | 88.1 | 82.1 | 78.3 | 83.6 | | |
      | names only the LLM found, prompt v1 | 88.3 | 82.8 | 78.5 | 83.9 | +0.3 [+0.1, +0.6] | 0.006 |
      | the same, prompt v2 | 88.8 | 82.0 | 78.6 | 84.1 | +0.5 [+0.1, +0.8] | 0.001 |
      | **the same, prompt v3** | **88.8** | **82.1** | **78.6** | **84.1** | +0.5 [+0.1, +0.9] | 0.001 |

      The options with names only NER members found stay worse, as in decision 31. v3 is chosen because its average is the
      highest; it is not shown to be better than v2, which scores almost the same. The gain over no adjudicator comes from
      GeoWebNews, mostly for Gemma 4 E4B (81.0 → 83.4).
    - *What each NER member adds* (7 Dec 2026, asked by Kai; development parts, without the adjudicator, average of the
      four models): without GazPNE2 the selection score drops by 0.9 points, without Flair CoNLL by 0.8, without Stanza
      by 0.6 (each p = 0.001, Holm); without any member by 1.5. Flair OntoNotes in place of GazPNE2 loses 0.8. GazPNE2 is
      the most useful member and the slowest step (31 s per 1,000 words on the CPU, Gemma 4 31B 12 s on the GPUs). It
      stays. So that the test shows what a faster pipeline would lose, the final tables add a reported row "without the
      adjudicator and GazPNE2" (`66 final`, `frozen-vote-without`), computed from the stored outputs and compared with
      "without the adjudicator", so that only one thing differs.
    - *Scores of different kinds are not mixed.* The tables of the final test and of the development steps show every dataset on
      its own, and GANDR's accuracy in its own table, without the NER members, which find no descriptions. The
      mean used to choose settings (R4.2) is called selection score and is no result. The choice of the extractor
      (R1, R5) averaged GANDR's accuracy with F1 scores; without GANDR the choice is the same (decision 24).
    - *Published scores on GeoWebNews* (`published_scores.toml`): NCRF++ 88.6 (Gritta et al. 2020), GeoLM 83.9 (Li et
      al. 2023) and GeoReasoner 85.2 (2024). All three were trained on GeoWebNews, and none was tested on our fold 3
      alone, so no difference to our score is given.

34. **Last look at the development results before the freeze (7 Dec 2026, asked for by Kai).** Nothing in the pipeline
    changes. Gemma 4 31B, development parts, the vote without the adjudicator unless said otherwise.
    - *Usage labels (literal or associative).* GeoWebNews, accuracy on matched toponyms: LLM alone 87.5 (κ 0.75), vote
      85.4 (κ 0.71), pipeline 85.3 (κ 0.70). The adjudicator does not change them. The drop comes from the names only NER
      members find: they get "literal" by default (step 4), which is right for about two in three of them, no better than
      always guessing literal. HumSet-467 scores literal references only, so there these names count as false positives
      when they are used associatively. **The HumSet-467 results are reported with this limitation.**
    - *Harvey2017 precision (79.4, recall 91.1).* The 100 errors read for decision 30 were drawn from all development
      sets, so Harvey2017's false positives had not been looked at on their own. All 30 that overlap no gold span: 12 are place
      names inside hashtags ("HoustonStrong", "PrayforTexas"; the dataset's text has no "#" left, so they cannot be
      told apart from words), 5 hotels ("Holiday Inn") and 4 organisations or events ("Linn Energy", "Renaissance
      Festival") that the dataset leaves out, 6 places the gold misses ("Mesquite", "CA", "Friendswood Co."), and 3
      pipeline mistakes ("Harvey", the storm, twice; "SA" in a TV station's name). No rule is added: a hashtag rule is not
      possible without the "#", and the rest is how the dataset was annotated.
    - *Boundary errors* (strict against relaxed F1: FGLOCTweet 81.0 / 92.4, Harvey2017 84.8 / 89.8). FGLOCTweet, 631 gold
      references: 517 exact; 80 overlap but differ (52 too short, 23 too long, 5 shifted); 49 false positives and 27
      misses without overlap. Too short: a road's direction ("I-35W NB"), a station pair ("NWK-WTC"), a unit named after
      a place ("Plainfield Fire Department"), a part of a region ("S. Coast of Honshu"). Too long: a state or region after
      the name ("Surrey Bc"), a time or house number before it ("0:08 Beardmore St"), a second road name ("SR 136 Hill City
      Road"). These are FGLOCTweet's own conventions for what one reference is; the road-direction rule was tried in decision 30
      and not used because it never applies in news. GeoWebNews: 2,019 of 2,233 exact, 86 boundary errors (event and
      organisation names around a place, "Dubai World Cup"; "Mississippi State").
    - *Adjudicator per model.* Without and with the adjudicator (strict F1, GeoWebNews / Harvey2017 / FGLOCTweet): 31B
      90.9 / 84.8 / 81.0 → 91.2 / 85.6 / 81.5; Qwen3.8-27B 90.5 / 84.4 / 79.6 → 90.5 / 85.1 / 79.8; 26B-A4B 90.0 / 85.3 / 79.4 →
      90.0 / 84.7 / 79.4; E4B 81.0 / 74.0 / 73.1 → 83.4 / 72.9 / 73.9. A choice per model would drop it for 26B-A4B only,
      because of one dataset with 169 gold spans, where one span is about 0.6 points. The rule fixed before (R4) chooses
      once for all models, so that the models differ only in the LLM; it stays.
    - *Weak GeoWebNews types* (strict recall): Embedded_Literal 45 % (20 gold), Homonym 50 % (16), Coercion 56 % (101),
      Embedded_Non_Lit 68 % (218). These are mostly place names inside the names of organisations and events, which our
      guidelines do not mark (definition 2, decision 21). Not changed: the guidelines are fixed for our own test set, and
      the first two types are too small to show any change.
    - *Gold of the held-out parts* (`66 gold --part test`, run before the test by Kai's decision): counts only, by level,
      usage and category, what each dataset's mapping keeps, and spans no prediction can match (nested, crossing,
      duplicate, white space at an edge). It reads no system output and prints no text, and 66 may read test parts
      (access log). The loaders were checked in phase 1 ("What the data showed") and LGL in the phase-3 reproduction;
      the mappings of GeoVirus, TR-News and HumSet-467 had never run on their gold.
    - *Role labelling (step 7) and the decision-model readouts* are a later stage, after the final test of recognition.
      Nothing in them is tuned or examined yet: the role parser (prompt, examples, model), its evaluation on GANDR and the
      hand-labelled sample (open item 8), and the readouts (open item 4). The frozen release (`recog-v1.1`, decision 35) covers
      recognition only; the role parser in it runs only on an articles file and gives no result of this study.

35. **Ablations on the held-out parts, fixed before the test (7 Dec 2026, asked for by Kai).** The tag `recog-v1.0`
    was set but never used on a test part; `recog-v1.1` adds the following, and nothing else in the pipeline changes.
    The step table and the member ablations were only development results; on unseen data they show whether each
    step still helps.
    - *Run without the examples.* `69 --model <id>+k0`, for all four models, stores the LLM's answers without the
      few-shot examples in `final_<part>/<model>_k0/` (no vote, no adjudicator). `screen_all.sh --final` runs it right
      after each model's pipeline, while its server is up; it roughly doubles the LLM time of the test.
    - *Step table* (`final_<part>_steps.md`, all four models): the rows of `68 steps` (`tuning.step_rows`), computed
      from the stored outputs: LLM alone without examples → + three examples → + names trimmed → + no organisations
      → + repeated names → + NER members → + adjudicator. The row with the NER members must equal the stored vote
      (checked); the last row is the stored pipeline. Strict F1, GANDR's share found; each dataset on its own, no
      selection score.
    - *NER members left out* (`final_<part>_members.md`, Gemma 4 31B): the vote without Stanza, without Flair CoNLL and
      without GazPNE2, each against the full vote, all without the adjudicator.
    - *Three families of tests, each Holm-corrected on its own* (α = 0.01): the primary comparisons (decision 32,
      unchanged); the member ablations (paired bootstrap and McNemar per dataset, as in the primary table); the step
      table (per dataset, each row against the row above, the difference averaged over the four models, paired
      bootstrap over articles, Holm over the rows). The last two are secondary and labelled as such.
    - The main table's row "LLM alone" is now called "LLM alone (with examples)", so it cannot be mistaken for the
      first row of the step table.
    - *Stored for later analyses*: per article and decision, the candidates of every source, the votes, the
      confidence before and after calibration, usage, category, the adjudicator's reason and answer
      (`decisions*.jsonl`); the raw LLM answers and caches; the members' spans and run times. New: the wall-clock time of the
      extraction and of the adjudicator and the number of words per part (`manifest.json`), for a cost table.
    - *Rehearsed* on the development parts with stored answers (Gemma 4 31B): the step table repeats the development
      table (GeoWebNews 84.0 → 85.1 → 88.7 → 89.0 → 89.8 → 90.9) and the check against the stored vote passes.
    - *Lengths checked before the start* (counts only, read from the articles files without the logged reader, so no
      access-log entry): the longest held-out article has 1,488 words (LGL; HumSet-467 1,171), far below the room the
      context of 32,768 tokens leaves (about 22,000 tokens after the prompt with examples and the 8,192 answer tokens).
      The test parts hold about 0.74 million words; expected run time about one day (NER members about 8 hours).
    - *Analyses after the test are descriptive.* Anything not listed here or in decision 32 (error samples, calibration,
      usage by category) is reported as an analysis after the test, not as a planned comparison.

36. **A published result added after the final test (9 Dec 2026, decided by Kai).** The literature search after
    the test found Hu et al. (2023, IJGIS, "Geo-GPT", https://doi.org/10.1080/13658816.2023.2266495). It used the
    same 1,000 Harvey tweets as our harvey2017 and counted full spans only, like our strict F1. Its best model, GPT-4
    with 22 examples, reaches F1 0.695 (P 0.687, R 0.704) on the 978 tweets outside its prompt. The row is now in
    `resources/published_scores.toml` and appears in the table of published results of `final_test.md`.
    - *It is added after the test and says so.* It changes no prediction, no score and no test of ours. Only the
      table of published results gains one row. The run manifests keep the release `recog-v1.1`; only the git
      line at the top of the rebuilt tables names the newer commit.
    - *It is not a paired comparison.* Their 978 tweets are not our 200 test tweets, so the table prints our score
      with "(other test articles)" and no difference, like the other published rows that used other articles.
    - *Our score uses the unit mapping* (decision 29). The mapping follows the categories of the paper's Table 1,
      so their counting and ours describe the same units. Without it, our strict F1 is 61.4 (row "[unmapped:
      outermost]"), below their 69.5. So the gap of about 14 points depends on the mapping, and the paper must say
      this and show the mapping. As a check, our NER members without the mapping reach 52–55, close to the paper's
      own NER results (Stanford NER 48.8–49.5).

37. **Results of the final test of recognition (run 8 Dec 2026, recorded 21 Dec 2026).** Release `recog-v1.1`,
    git `928ed20`, configuration sha256 `1391f155be11`. All 64 runs finished (4 models × with and without examples
    × 8 datasets). Tables: `final_test.md` (primary), `final_test_models.md`, `final_test_steps.md`,
    `final_test_members.md`. Track A ends here; nothing of recognition is changed after this. Significant means
    Holm-corrected p < 0.01 within the family, as fixed in decisions 32 and 35.
    - *Primary pipeline* (Gemma 4 31B, strict F1; GANDR: share found exactly): LGL 82.0, GeoVirus 92.6, TR-News 91.0,
      GeoWebNews 90.9, HumSet-467 49.9, Harvey2017 83.9, FGLOCTweet 83.6, GANDR 98.5. The development rehearsal gave
      GeoWebNews 91.3, Harvey2017 85.6, FGLOCTweet 81.5 and GANDR 99.5, so the test shows no sign of overfitting to
      the development parts.
    - *Against the NER members* (re-run, paired tests; GANDR has none): on strict F1 the pipeline is significantly
      better than every member on every dataset, except GeoVirus, where Flair CoNLL is significantly better (94.6
      vs 92.6). On relaxed F1 it is also significantly better on LGL, TR-News, GeoWebNews and FGLOCTweet. Not
      significant on relaxed F1: Harvey2017 (+8.0 to +11.7, McNemar not significant), HumSet-467 against Stanza and
      both Flair models, GeoVirus against Stanza. Significantly worse on relaxed F1: GeoVirus against both Flair
      models (−1.7, −2.1).
    - *Against published results* (not tested; same articles and the paper's own counting rule): LGL and TR-News
      +9.8 and +10.3 over the survey's best approach (survey rule: 85.3 vs 75.5, 92.6 vs 82.3), +10.7 and +12.0
      over EUPEG's best; GeoVirus equal (93.2 vs Flair 93.1);
      HumSet-467 below Cafferata et al. (exact 77.2 vs 84.0; partial 92.3, below fine-tuned spaCy at 94.0, above
      GPT-4o at 88.0); GeoWebNews above the models trained on it, but on other test articles. Harvey2017 against
      Geo-GPT-4: decision 36.
    - *Against the LLM alone with examples*: significantly better on LGL (+1.4), TR-News (+2.4) and FGLOCTweet
      (+2.4); not significant elsewhere; on GeoVirus, relaxed F1 is significantly worse (−1.2). The adjudicator
      alone is significant only on LGL (+0.5) in the primary family.
    - *Models* (second family): Gemma 4 26B-A4B differs significantly from 31B only on HumSet-467 strict (−0.9).
      Qwen3.8-27B is significantly below 31B on GeoVirus, HumSet-467 strict, GANDR and LGL relaxed. Gemma 4 E4B is
      significantly below on every dataset except HumSet-467 strict.
    - *Steps* (secondary; mean over the four models, each row against the row above): the examples help on 7 of 8
      datasets, significantly on LGL and GeoVirus (+2.4, +2.5); the clean-up rules (names trimmed, no organisations,
      repeated names) help most on news; the NER members add nothing significant on news, help on FGLOCTweet
      (+2.3) and harm HumSet-467 (−0.5); the adjudicator adds +0.3 to +1.2, significant on LGL, GeoVirus, TR-News
      and GeoWebNews. The smallest model gains most from the pipeline (E4B, LGL 59.0 → 75.2).
    - *NER members left out* (secondary, Gemma 4 31B, without the adjudicator): no member helps everywhere. Leaving
      out GazPNE2 is significantly better on GeoVirus and HumSet-467 and worse on FGLOCTweet; leaving out Stanza is
      better on GeoVirus and HumSet-467; leaving out Flair CoNLL is worse on GeoWebNews and FGLOCTweet.
    - *To report with the results*:
      - the HumSet-467 usage lines (accuracy 100 %, κ nan) mean nothing, because the dataset annotates literal
        places only;
      - "provisional split" marks our own seeded splits of Harvey2017, FGLOCTweet and GANDR (no published split
        exists);
      - GANDR gives the same score in every ablation, because only one description per article is annotated, and
        Gemma may have seen GANDR in training;
      - the Harvey2017 unit mapping changes the score from 61.4 to 83.9 (decisions 29 and 36);
      - in the step table, tied bootstrap resamples make some p-values conservative.
    - *Not done; descriptive only, if at all*: an error analysis of the test parts, a cost and run-time table (the
      manifests hold the times), and a re-run of a newer published LLM method. Any of these is reported as an
      analysis after the test (decision 35).

38. **Error analysis of HumSet-467, after the test (21 Dec 2026, asked for by Kai).** Descriptive; it changes no
    score and tests nothing. `scripts/66e_error_analysis.py` reads the stored outputs of the final-test run
    (Gemma 4 31B) and reproduces the test scores (strict 49.9, Cafferata exact 77.2). Report
    `outputs/locref/errors_humset467.md`; a seeded sample of 200 errors (100 extra, 60 incomplete, 40 missed) was
    coded by Claude alone, not by a person (`errors_humset467_codes.md`; Kai decided a human coding is kept for the
    tornado news, Track B). Shares from the sample are rough (±10 points).
    - *Strict F1 on HumSet measures mostly lists.* 1,680 of the 7,745 gold spans (22 %) are lists the gold keeps as
      one span ("Mali, Niger and Burkina Faso"); we return each name, 5,269 pieces. Cafferata et al.'s rule merges
      adjacent predictions first, so it is the fairer reading for this dataset.
    - *The gap to Cafferata et al. (77.2 vs 84.0) is mostly span boundaries.* Under their exact rule: 6,159 right
      tags, 1,211 incomplete (counted as a false positive and a false negative), 906 extra, 320 missed. F1 if one
      kind were gone: incomplete 92.3, extra 81.8, the found-but-labelled-associative misses 79.3. In the sample of
      incomplete tags, the gold adds a type word in 25 of 60 ("Yobe state", "city of Goma"), our span is longer in
      16 ("Al Hudaydah hub area", "40 km south of Misrata"), the gold keeps a list or a wider phrase in 14. HumSet
      is not consistent here: it keeps "state" and "district" but leaves out "area", "hub" and "zone".
    - *Extra tags* (sample of 100): 46 are literal places the gold leaves out (16 of them vague: "the north",
      "northern governorates"), 26 are report titles, headers, URLs or citations, 16 are parts of organisation or
      event names or no place, 12 are countries as donors or governments. For 29 % of all extra tags the same name
      is gold elsewhere in the article.
    - *Missed gold*: 289 of 320 were found and accepted but labelled associative. In the sample of 40, our label
      is wrong in 14 ("cases in Bangladesh"), defensible in 20 (country headings, report titles, fund names), and
      only 3 are places the vote rejected.
    - *NER members*: names accepted with no LLM vote are mostly wrong (462 strict predictions, 12 % right; under
      Cafferata's rule 298 tags, 19 % right; LLM and NER together 75 %). Under Cafferata's rule the LLM alone
      scores 78.7, above the pipeline's 77.2 (not tested).
    - *For the paper*: HumSet's place definition differs from ours in span extent (type words, lists) and in usage
      (titles and headings count as literal); most of the gap is this definition, not missed places.

39. **Run time and tokens of the final test, after the test (21 Dec 2026, asked for by Kai).** Descriptive.
    `scripts/66c_cost_locref.py` reads the stored manifests, LLM caches and NER metadata of the final-test runs
    (`outputs/locref/final_test_cost.md`, Table 6 in `docs/track_a`). The 3,910 test articles hold 0.74 million words;
    no run needed scaling for an interruption. Wall clock on a shared server, vLLM on two L40S, so an upper bound.
    - *LLM steps* (extraction and adjudication, seconds per 1,000 words; GPU hours for the whole test): Gemma 4 31B
      10.8 (4.4), Qwen3.8-27B 11.2 (4.6), Gemma 4 26B-A4B 2.9 (1.2), Gemma 4 E4B 2.2 (0.9). Gemma 4 26B-A4B is
      3.7 times faster than 31B and significantly lower only on HumSet-467 strict (−0.9, decision 37).
    - *Tokens per 1,000 words* (pipeline, Gemma 4 31B): 17,504 input and 2,041 output; the three examples add about
      6,000 input tokens. Short texts cost most per word (Harvey2017 29.8 s, the prompt is sent for every tweet).
    - *Adjudicator*: Gemma 4 31B asks it 1,214 times, Qwen3.8-27B 2,387, E4B 3,778 (more disputed spans).
    - *NER models*: Stanza and both Flair models take 0.5–0.7 s per 1,000 words on one GPU; GazPNE2 34.3 s on the
      CPU, 7.0 of the run's hours, the slowest part of the pipeline, while its vote helps significantly only on
      FGLOCTweet and harms GeoVirus and HumSet-467 (decision 37).
    - *Without examples* the LLM is not always faster: the Gemma models write more output tokens without them.
40. **Relation class: a rule baseline and hard items (21 Dec 2026, decided by Kai).** Fixed before any step-7
    tuning. *Class names and the rules' input: adapted to schema v3 by decision 43.* Much of the relation class follows from the linked elements (distance + direction → OFFSET_HEADING,
    specifier → PART_OF) or from the indicator word ("near", "between"). On GANDR, whose classes are OFFSET_HEADING,
    NEAR and BETWEEN, a high class score could therefore come from a keyword rule alone.
    - *Rule baseline*: a deterministic class from (a) which elements the relation links, then (b) a closed lookup of
      the indicator's normalized lemma per class (the term lists of the schema annex, §4); no match → OTHER. Run on
      gold elements (the class step alone) and on the parser's own elements (end to end). The LLMs, the readouts
      and the decision models are reported against it; what they add above it is their contribution. If they add
      nothing on a dataset, that is reported.
    - *Hard items*, reported apart from *easy* ones: easy = the rule baseline gives the gold class from the gold
      elements; hard = every other relation, plus every relation marked ambiguous, every relation of a description
      with more than one relation, and every list (combine = union). Easy and hard are fixed from gold before any
      model is scored. The decision-model comparison (D7/D8) is read mainly on the hard items.
    - *Self-consistency*: the share of a model's relations whose class contradicts its own linked elements
      (`roles.py` rule 2) is reported per model.
41. **Role schema v2 and annotator guidelines (21 Dec 2026, decided by Kai).** *Replaced by decision 43 before any
    run.* Fixed before any step-7 tuning and
    before the pilot. Schema v2 keeps the nine elements and 13 classes of the annex and removes duplicates and
    contradictions; the annotator guidelines ([Spatial role annotation guidelines v2.0](https://claude.ai/artifact/9pp2Zd2g5U5a26BNgt2Dwc))
    are written on it, with a decision diagram for the class, value lists with examples and six worked records (all
    six pass the v2 checks). Changes:
    - *Indicator*: the whole relational phrase, one contiguous span; a DIRECTION may lie inside it; a relation that is
      only a comma or a list has none. (Part words: changed by decision 42.)
    - *Stored once*: `geospatial` on the relation only; `dynamic` derived from a linked MOTION.
    - *One object per element type* (`anyOf` in `roles_v2.json`): only the fields of that type.
    - *`path`* is its own relation field (ALONG_PATH_OFFSET, road segments); ALONG_PATH_OFFSET needs one landmark (the
      origin) and a distance, so "10 miles by road from Moore" passes. "along" is ON_PATH only (v1 listed it under
      ADJACENT too).
    - *combine* counts only relations that locate the described thing: a relation that places a landmark in another
      ("Joplin, Missouri") does not count; union is allowed for one relation with a list.
    - *Implicit trajector* is not marked.
    - *Checks* (`roles.py`): link types, and the class against the linked elements (`implied_classes`, rule 6, the
      self-consistency rate of decision 40). `rule_class` is decision 40's rule baseline.
    - *Scores* (`scoring.roles_vs_gold`): main relation score = class and landmarks, landmarks matched by overlap; the
      exact SpRL triplet with and without trajector beside it; combine, motion roles, second distance and direction,
      negated and ambiguous scored on matched relations; easy and hard per gold relation (decision 40).
    - *Readout* (`readout.element_enums`): the options of each attribute come from its element type.
    - *Documents*: the annex says that v2 applies and scores step 7 on every test description (agreement on the
      double-annotated subset), as the guide does; the guide no longer lists extent among GANDR's step-7 scores.
    - *Open question*, settled by decision 42: a reference's part in the tornado's path.
42. **Path role, and one element per span (22 Dec 2026, decided by Kai).** *Still valid: path role, its basis, the
    references, one pass. Replaced by decision 43: the elements and `path_evidence`.* Both change schema v2 before its first run.
    - *One element per span.* "northern" in "northern Joplin" is a SPATIAL_SPECIFIER only; decision 41 also marked it as
      indicator, which stored one fact twice and counted it twice in the element score. Aflaki et al. (2018) and
      SpatialML mark such a word once. No indicator either for a movement word ("southbound I-44") or a direction word
      alone ("2 km north"). A DIRECTION may still lie inside a longer indicator ("NNW of") or MOTION. Checked by rule 1.
    - *Path role.* `path_role` (none, start, on_path, end, start_and_end), `path_trigger` (the words that state it,
      verbatim) and `path_evidence` (none, motion, effect) for the reference as a whole. Not a MOTION, which gives roles
      to landmarks: in "touched down 2 miles SW of Moore" the path starts at the described place, not in Moore. Not an
      element, because the verb stands outside the description and may serve several references.
    - *Basis.* Start and end follow ISO-Space's event path (start, mids, end; Lee, Pustejovsky and Bunt 2018) and the
      begin and end points of NWSI 10-1605. `on_path` is wider than *mids*: news often does not state the position
      (SpRL-2013 makes the same point). Effect counts as evidence because NWSI 10-1605 (47.7) bases path length on
      surface damage. The wider `on_path` and the evidence label are ours and are reported as such.
    - *Which references.* Every description and every literal toponym outside one: under the guidelines "touched down in
      Moore" holds only a toponym, so descriptions alone would miss many starts, ends and hits.
    - *One pass, one schema* (`roles.RoleParser`): one record per reference, one prompt; a toponym's answer schema is cut
      down to the three path fields. The path fields come last, so they cannot influence the roles written before them.
      Recognition (step 2a) is not touched: it is frozen in `recog-v1.1`. The step-8 record of a toponym now carries
      `roles` with the path fields (`output_v1` unchanged). `[roles] toponyms` switches this for 69; 65 has `--toponyms`.
    - *Scores* (`scoring.path_vs_gold`): F1 per role over references, evidence on the references where both sides give a
      role; always reported apart from the role scores. No public dataset has these labels, so only the new test set can
      score them. Not yet wired into a 66 command.
    - *Pilot*: agreement and the frequency of start and end are unknown; the label is kept if the pilot supports it.
    - *Limit*: with several tornadoes in one article, the label does not say which one is meant.
43. **Role schema v3: copy the words, compute the rest (22 Dec 2026, revision asked for by Kai; corrected after Kai's
    review by decision 44).** Before any run and before the pilot. Schema v2 was consistent but too large to fill in reliably:
    9 element types, 13 classes, 72 fields, every word entered as an element and again as a link.
    - *Rule.* A field stays only if the geocoder or the path needs it, a reader can copy or decide it from the text,
      and it cannot be computed from another field. Result: 7 classes, 13 fields.
    - *Record.* Per relation: `indicator`, `qualifiers`, `distance`, `direction`, `part`, `landmarks` (`text`,
      `refers_to`), all copied words; `junction`, `class`, `ambiguous`. Per reference: `combine` (all, any),
      `path_trigger`, `path_role`. Code computes spans, numbers, units, bearings, sides, toponym links and the GBIF
      locality type (`roles.locality_type`).
    - *Classes* (definitions sharpened in 44): BETWEEN, OFFSET_ALONG, OFFSET, NEAR, ALONG, IN, OTHER. v2's OFFSET_HEADING,
      DIRECTION_FROM and OUTSIDE_DISTANCE are OFFSET, its PART_OF and JUNCTION are IN: they repeated what the filled
      fields say. ADJACENT is NEAR (hard to separate, 1.2% of narratives). ON_PATH is ALONG (it shared its name with a
      path role).
    - *Fixed gaps of v2.* `junction` separates "near the intersection of A and B" from "near A and B" (13.9% of
      narratives name a junction). "Joplin in Missouri" needs no relation: a region at the end is outside the
      description (decision 21), and inside one the region rule of the geocoder applies ("Handed on to geocoding").
    - *Dropped*: trajector (always the described place), stated extent (changes D1; reason corrected in 44), motion
      words and their roles (reason corrected in 44), two-axis offsets (4 of 19,144 narratives; two OFFSETs since 44),
      `geospatial`, `negated` (now OTHER), landmark kind, frame of reference, `by_air`, `path_evidence` (decided in 42; does not
      change the geometry, and the copied trigger shows it). Counts: word patterns on 19,144 Storm Events narratives
      (2014 to 2025) and 319 pilot news articles; table in the schema annex.
    - *Trial* (`outputs/locref/roles_trial_v3.md`): 32 descriptions of 14 narratives and 12 news pages filled in by
      Claude, who also designed the schema. 35 relations, no failed check, no OTHER, 1 ambiguous. BETWEEN and
      OFFSET_ALONG did not occur. This shows that the form fits, not that annotators agree or that a model can do it.
      **The 26 texts must not enter the new test set.**
    - *Consequence for decision 40.* In the trial the rule baseline gives the class of all 35 relations from the copied
      words, so class accuracy hardly separates models. The main relation score is therefore `complete` (class,
      landmarks, distance, bearing, part and junction right); `core` (class and landmarks), the exact SpRL triplet, the
      fields and the path roles stand beside it (`scoring.roles_vs_gold`). The rule baseline now reads the copied words
      (`roles.rule_class`); easy and hard stay as defined in decision 40.
    - *Checks* (`roles.postprocess`): every copied text stands in the description, `refers_to` and `path_trigger` in the
      article; the class has what it needs; role and trigger agree.
    - *Readout*: two questions only, class and path role.
    - *Files*: `roles_v2.txt` and `roles_v2.json` are removed; they were never committed and never run.
    - *Still to show*: agreement of two annotators (pilot, about 50 descriptions) and a run with the real models.
44. **Schema v3 corrected after Kai's review (22 Dec 2026).** Before any run and before the pilot; still 7 classes and
    13 fields, so the prompt keeps its version. Counts: word patterns on 19,144 narratives and 319 pilot news articles.
    - *Class definitions exclude each other.* The list "take the first that fits" sent "within 10 km of Moore" to OFFSET
      and "not near Moore" to NEAR. Now OFFSET is *at* a stated distance or in a stated direction, NEAR is close by or
      *up to* a stated distance, with no direction. "Not far from Moore" is NEAR.
    - *Three terms, one meaning each.* Relation: the tie between the described place and its landmark or landmarks.
      Indicator: the copied words that express it ("NNW of"); it can be missing ("northern Joplin"). Class: the kind of
      relation, chosen from seven. Prompt and guidelines had defined indicator and class with the same words.
    - *Two distances on two axes* are two OFFSET relations with the same landmark and `combine` all, not OTHER. Code
      sets the GBIF type of the pair (`roles.pair_types`): distance along orthogonal directions (the offsets are added)
      or distances from two distinct paths (they are intersected). The schema now covers all six GBIF offset types, and
      the near, between, path and junction types. Not covered, so never claim "all GBIF types": coordinates and grids.
    - *Reader.* Fixed: "1/2-1 mile" (was 1.5), "two hundred yards" (was unread), a road number in front of the distance
      ("160 seven miles", was 167), "one to two hundred yards", reversed ranges, "north-central" (was centre). On the
      4,099 distances of the narratives (407 forms) this changes 7 forms (10 distances). Still unread: double
      directions such as "north and west of" (about 0.6% of 20,726 directions).
    - *Reader, found in the last check of v3 (22 Dec 2026).* A distance given in two units, "10 km (6 miles)", had no
      number; now the first one counts when both give the same length (19 of 319 news articles, 6.0%; 0.1% of
      narratives). "300 yards to 1 mile" was read as 1 to 300 miles; a range in two units now has no number. Check: 30
      phrases that played no part in the design (12 references from the development part of FGLOCTweet, 18 written after
      phrase patterns of narratives and news), 37 relations filled in by hand, no rule violation.
    - *What is not computed.* Decision 43 said too much: how exact a number is ("about" stays a copied qualifier) and
      the kind of a landmark (from the recognised category or the gazetteer) are not computed.
    - *Motion words.* The 0.2% in decision 43 counted only words like "northbound". A travel direction ("moved
      northeast") stands in 44.1% of narratives and 10.7% of news. Motion roles stay out for another reason: they
      describe the tornado, not how a place lies to its landmark. A place the tornado only moved toward has the path
      role none.
    - *No path record per article* (length, width, travel direction; proposed and rejected). Only 81 of 319 news articles
      give any of the three, 9 give length and direction, and 63 of the 81 use "tornadoes" in the plural or give more
      than one EF rating (upper estimate), so the tornado meant is often unclear. These facts belong to the trajectory
      step, where the event is known. A size inside a description stays in `part` ("5-mile stretch").
    - *Denied relations* get no field: no clear case of "not near X" in either corpus. "Did not hit Moore" and "missed
      Moore" (at most 0.4% of narratives, 3% of news) are the path role none.
    - *One test for the path role* (instead of a list of exceptions): does the text say that the tornado was at this
      place, or did damage there? The words that say so are the trigger; without them the role is none. It must have
      happened (no forecast, warning, miss or "moved toward"); damage counts unless the text names another cause; a
      shelter, hospital, closed road or power cut is not damage. This keeps the label a reading task: a warned place is
      still geocoded, and how places form a path is the trajectory step. 47 of 319 news articles (14.7%) mention a
      tornado warning or watch. Damage without a named cause is the hardest case: the pilot reports agreement on
      `on_path` separately.
    - *IN or ALONG: the landmark decides* (Kai's question on the annotator page). "The west side of Moore" (IN) and "the
      west side of Highway 69" (ALONG) have the same form, and "a part of it" in the IN definition also fitted the road.
      IN now reads "a part of it (but not of a road, river or border)"; the pair is in the guide, the annex, the prompt
      and the annotator page. The rule baseline now also knows "river", "road" and the like in lower case, and county
      lines, state lines and borders; before, it gave IN for a side of "the river".
    - *Five cases added to guide and prompt after the last check; no field changed.* (1) "Tracked from Moore to Norman":
      Moore is start, Norman is end, so the two roles keep the direction and no new field is needed. If the text names
      another beginning or end, that place takes the role and gives the direction. Of 298 narratives with such a phrase
      (1.6%; news 5 of 319), 148 contain no other word for a beginning or an end, so on_path for both would lose the
      direction there. A road section is one reference: start_and_end, and the order of its landmarks keeps the
      direction. (2) A county or state line is itself the landmark (8.0% of narratives, 9.7% of news). (3) A distance
      in two units is copied whole. (4) "Just off Highway 9" is NEAR (2.0% and 2.2%). (5) "Midway" is a qualifier of
      BETWEEN (0.2% and 0.3%). All shares come from text patterns and are approximate.
    - *Path role apart from recognition.* Prompt and guidelines have two parts, the place and the path; the scores are
      already apart. The paper does not call the path role recognition. *Still to show* on development data: whether
      asking for both in one pass weakens the relations.
    - *Checks*: self-test (210 checks); the trial records of decision 43 are unchanged and pass (35 relations).

45. **The annotation form for the roles (22 Dec 2026, asked for by Kai).** A local web form, built before the pilot so that
    the pilot tests guide and form together.
    - *One question at a time*, only when it applies: how many relations, which words, the name behind "the city", the
      class, how the relations work together, whether the tornado was there, its role, a last check. Each question has its own
      rules and examples beside it. A place name gets only the path questions.
    - *Taken over from GALLOC* (Sun et al. 2025, doi 10.1080/13658816.2025.2464643): it runs locally, annotators and
      coordinator have different views, practice comes before the real task, differences are found by the computer and shown
      side by side ("take this", "change it first"), progress and working time are recorded. *Not taken over*: automatic
      pre-annotation, maps and online services, and all fields on one screen. GALLOC itself cannot hold our schema.
    - *No suggested answers.* Pre-annotation saves time but can bias the labels (Fort & Sagot 2010; Beck et al. 2025). The
      form only repeats rules of the guide: it offers to copy a direction word that the annotator has already marked, and the
      last step names broken rules, such as OFFSET without a distance or direction. The rule baseline's class is not
      shown. An answer that breaks a rule can be saved, but only with a note.
    - *Same form for everyone.* Wording and order of the questions influence the labels (Kern et al. 2023). Each answer
      records the form version, and a changed guideline text is reported. All seven classes are visible without scrolling
      from 1280 × 800 for usual descriptions.
    - *Practice*: four made-up articles with 15 places, solution and reason after each. The coordinator sees how many were
      like the guide at the first try. No minimum score: with two annotators the pilot shows whether the guide works. Aflaki et al.
      (2018) found only fair agreement for qualifiers and specifiers, so the help sets `qualifiers` and `part` apart.
    - *Blind.* Each person has a personal link and never receives another's answers. The comparison opens when everyone has
      finished; the first final decision closes the answers, so agreement rests on what each decided alone. The order of the
      articles differs between annotators.
    - *Safe.* Every change is saved at once as a new line and never overwritten; hourly copies; a save from an old window is
      refused; without the server the browser keeps the answer and tries again. A copied text must stand at its place in the
      article, and a changed article file stops the start. The page may load nothing from other addresses.
    - *Triggers count as equal if they overlap* ("destroyed" and "destroyed homes in"), because the guide does not say how
      long a trigger is. *To decide after the pilot.*
    - *Checks*: self-test (4 new, 214 in all); all 15 practice solutions entered through the form are the same as the guide's;
      four hard stops of the server while two people were saving (1,246 saves), no confirmed answer lost. *Not checked*: use by a
      person who does not know the project, real articles, Safari, Firefox and Windows.

46. **Indicator or qualifier: leave the word out (22 Dec 2026, found by Kai in the practice).** "Near" (in "near Canute") and
    "close to" were put into `qualifiers`. The old definition invited this: a qualifier makes a relation "more or less exact",
    and "near" does sound inexact.
    - *Test.* Leave the word out. If the relation is still there, it is a qualifier ("just outside Moore" → "outside
      Moore"). If only the landmark is left, it is the indicator ("near Moore" → "Moore"). The same words can be both: "close
      to Moore" (indicator), "close to 5 miles north of Moore" (qualifier).
    - *No label changes*: the solutions, the prompt examples and the 35 trial relations stay as they were. The test is in the
      guide, the prompt, the form and the annotator page.
    - *New check*: a qualifier cannot stand alone; it needs an indicator, distance, direction or part in the same relation.
      `class_problems` records it, for people and models alike, and the form says so in the step "Words".
    - *Practice*: if the two fields are swapped, the feedback now gives the reason.
    - *Why it matters*: the class was right both times, but the rule baseline reads the indicator ("near" → NEAR), and both
      fields are scored. Aflaki et al. (2018) also found only fair agreement for qualifiers, so the pilot reports this pair on its own.

47. **IN or ALONG: is the landmark a line or an area? (22 Dec 2026, found by Kai in the practice).** "The east side of
    Interstate 35" felt like IN, because "east side" is copied into `part`. "The landmark decides" (decision 44) was correct
    but gave no test.
    - *Test.* A side or part of a line, such as a road, river or border, is ALONG. A side or part of an area, such as a town,
      county, lake or park, is IN. `part` is filled in both cases: it copies the words, the class says how the place lies
      to the landmark.
    - *Reason.* A line has no inside to cut a piece from; the geocoder draws a strip beside it. How wide the strip is, the text
      does not say; geocoding decides.
    - *No label changes*: all relations with a part in the practice, the demo, the guide, the prompt and the trial (7 IN, 2 ALONG)
      already follow the test. It is now in the guide, the prompt, the form and the annotator page, and the practice explains
      it when IN and ALONG are mixed up.
    - *No automatic check*: whether a name is a line cannot be read from its words with certainty ("Fall River" is a town).

48. **The marking of places by hand (22 Dec 2026, asked for by Kai).** The test set needs every place marked by people. The form of
    decision 45 now has two tasks: `places` (mark every place of an article) and `roles` (label what is marked).
    - *Nothing is suggested.* The form shows the plain text, without any system's marks: pre-annotation can bias the labels
      (decision 45), here towards the system under test. Only the kind of a name is filled in when the same person has marked the
      same name before; it can be changed.
    - *Two passes*: first every name, then every location description, then a check. For a name two questions: its kind (the eight
      categories) and what it stands for here: the place itself (literal), something else (associative), or a people, a
      language or an adjective (associative, adjectival; as GeoWebNews' types Demonym and Language).
    - *A description has no further question.* Its category is not asked, because step 7 records the relation class. Which names
      stand inside it follows from the positions.
    - *The check* stops what cannot be scored: overlaps, a description that cuts a name or is only a name, a missing label. It
      points out what is worth a second look, for example a name that the same person marked elsewhere. It cannot find a place
      that a person missed everywhere, and it knows no other person's marks.
    - *Comparison place by place*: marks of one level that touch each other are one place. Differences are: marked or not, which words, kind,
      what it stands for. `export/gold.jsonl` holds only articles in which every difference is decided.
    - *Readings of the frozen guidelines v1.0 that people need, to be confirmed by Kai*: "counties" (plural) is not part of a name;
      in "the Joplin tornado", "Joplin" is marked and stands for the place itself; the full stop of an abbreviation belongs to the
      name ("Okla."); parks are sites; the Midwest or Tornado Alley are "other"; "the" at the start belongs to a description but not to a
      name; datelines count. The prompts of `recog-v1.1` stay as they are.
    - *Practice*: three made-up articles with 44 marks and reasons.
    - *Checks*: self-test (3 new, 217 in all); the practice entered by clicks gives the guide's marks; two people, comparison, export,
      agreement (66) and a project for the roles run in a row on made-up texts; emoji, umlauts and a text of 2,800 words keep their places;
      a lost connection and two windows lose nothing that was confirmed. All 24 role answers of practice and demo still come out the same.
      *Not checked*: real articles, a person who does not know the project, Safari, Firefox and Windows.

49. **The new test set has two results: names and descriptions (22 Dec 2026, decided by Kai).** Before any test data exist.
    - *Error.* `SCORING["test"]` compared predicted names only, without adjectival ones, with a gold of names, adjectival names and
      descriptions. An answer without any mistake reached 79.1 % recall and 88.3 % F1 on the made-up articles.
    - *Now.* `test`: every name counts, also inside a description, whatever it stands for, peoples and adjectives included, because
      guidelines v1.0 mark them. `test-descriptions`: the whole phrase. Both with precision, recall and F1, strict and relaxed,
      as in the guide's table of metrics and in the agreement of two people (66 `agreement`).
    - *Primary result*: names, pipeline against the best single member. The NER members find no descriptions, so there the pipeline is
      compared with the LLM alone. All comparisons of one run stay in one Holm family.
    - *To watch*: articles hold fewer descriptions than names, so the same difference is harder to show there. The pilot gives the
      number of descriptions per article.
    - *Track A is unchanged*: no other scoring rule was touched, and the tables of five made-up datasets (LGL, TR-News, GeoVirus,
      HumSet-467 and GANDR rules) are the same before and after.
    - *Checks*: self-test (1 new, 218 in all); it fails with the old rule. Not yet run on real test data, because none exist.

50. **Clearer help for marking places, with the rules unchanged (22 Dec 2026, decided by Kai).** Kai's first practice gave 39 of the 44
    marks and one too many. Names: 35 of 36 found, none too many. Descriptions: 5 of 8 with the exact words, 7 of 8 overlapping.
    - *Limit set by Kai*: nothing that affects the comparison with the models may change. The prompts, the schema, the pipeline, the
      scoring and the guide's own marks in the practice are the same files or the same marks as before. Only help texts,
      reasons and hints changed.
    - *"At", "in" or "on" before a description stays outside.* This is a reading of guidelines v1.0, not a new rule: none of their 15
      examples of a description starts with one of these words, and "in Joplin" and "at the airport" are none. People are now told so;
      the models see only the examples. A model that takes "at" in is wrong under strict and right under relaxed matching, as it
      was before. The pilot counts how often this is the only difference.
    - *The third meaning is now called "Another form of the name"* (Texans, American). "Oklahoma officials" uses the plain name, so
      it stands for something else, as the guidelines say.
    - *Easy to confuse*: these cases now come first in the help and fit on one screen (1440 × 900).
    - *Hints*: the form offers "Leave out 'at'" and "Take in 'the'" while a description is marked, and names both in the last check. For a
      name of an organisation there is one hint instead of two contradicting ones. The hints look only at a person's own marks.
      They never appear for the guide's own marks. They would have pointed at four of Kai's six differences; the other two
      ("Oklahoma", the joined counties) can only be prevented by the help text.
    - *Names before an authority (23 Dec 2026).* In three of three cases ("Oklahoma officials", "the Kay County sheriff", "Ponca City officials")
      Kai did not choose "Something else", although "Joplin officials said" was in the help. The choice now reads "a government or its
      officials, an organisation, a team", and the help asks: is the name right before an authority that acts or speaks? The guidelines
      already decide these cases. The label does not change the scores on names; it matters for the usage score and for georeferencing.
    - *"Where" or "what" (23 Dec 2026, approved by Kai).* The help now asks of a description: does it say where, or only what is there? "The
      west side of Moore" says where; "the gym of the school" and "the airport" only say what, so at most the name in them is marked. This is a
      reading of guidelines v1.0, not a new rule: they mark "northern Joplin" and "the centre of town", but in "a Joplin hospital"
      only "Joplin". No mark of the guide changed.
    - *All help texts compared, in both forms (23 Dec 2026).* Contradictions removed: the role help still showed "the basement of the school"
      as a description and "in Moore and just west of Norman" as one description of two relations, but the marking form marks neither like this.
      The row on the basement is also gone from the online role guidelines. Repeats removed: each rule and each example now stands
      once per step. The reasons use only words that the forms themselves use (no "trigger").
    - *Less on the screen*: rules and easily confused cases stay visible; further examples and unusual cases open with one click. The
      longest help went from two screens to one (class step, 1440 × 900); no step needs scrolling for its rules.
    - *Form versions*: 4 for marking places, 2 for roles. A project made with an older version says at its start that the questions
      and texts have changed.
    - *Checks*: self-test (218, with new cases for the hints); the form in the browser at 1440 and 400 pixels, light and dark. Not yet
      tried by a second person.

## Pre-registered rules for phase 5 (decided by Kai, 2 Dec 2026, choice A)

Fixed before any development-part F1 of an LLM exists. Nothing below changes after a result
is seen; a change is a new dated rule with its reason, and both are reported.

### R1 — Extractor selection (D4)

1. **Candidates**: the models that passed the screen (decision 18): Qwen3.8-27B, Gemma 4
   26B-A4B, Gemma 4 31B, Gemma 4 E4B. Zero-shot (`n_fewshot = 0`), prompt v2 with decision
   19, greedy, `max_tokens_extract = 8192`, every setting identical across models.
2. **Data**: the development parts of GeoWebNews (folds 1, 2, 4, 5), Harvey2017, FGLOCTweet
   and GANDR, each scored in its own view (`datasets.SCORING`). No test part, no held-out
   dataset.
3. **Entry condition** (phase-5 exit criterion): every development answer schema-valid, none
   cut off, span confidences present for every answer. A model that fails is out. A failure
   on all models, or a failure that looks like setup (the screen's pattern: many models,
   one cause), is diagnosed and fixed for all models before anything is scored, as in
   decisions 15–17.
4. **Measure**: strict (exact-boundary) F1 per dataset, from stage-66 counts; the selection
   score is the unweighted mean over the four datasets (macro), so the large FGLOCTweet
   part does not outweigh the others. *Clarified 2 Dec 2026, while implementing, before any
   result:* GANDR's gold is partial (one annotated description per report), so its F1 is
   undefined and its measure is the strict accuracy stage 66 already reports for it (the
   share of annotated descriptions found exactly); the bootstrap resamples its recall.
5. **Winner**: the model with the highest macro F1.
6. **Ties**: for every other model, a stratified paired bootstrap of the macro-F1 difference
   to the winner (articles resampled within each dataset, the same resamples for both,
   10,000 resamples, seed 20261127). With m other models, the m p-values are Holm-corrected
   at α = 0.01. A model whose difference is not significant is tied with the winner. Among
   the winner and its ties, the one with the lowest seconds per 1,000 words on a run without
   cached answers, on the same GPUs, is chosen.
7. **GANDR and the Gemma family**: GANDR was generated by Gemma 3 27B (`family_flag`). The
   macro F1 without GANDR is reported for every model. The selection uses all four datasets;
   if the winner without GANDR would be a different model, both are reported and the
   selection stands (choice A; not chosen: selecting on the three other datasets only).
8. **Reported for every model**: per-dataset strict and relaxed F1 with 99 % bootstrap
   intervals, macro F1, ECE of the span confidences, schema-valid share, throughput.

### R2 — Adjudicator (D7)

1. `adjudicator_model = extractor_model`. Two different 27–31B models cannot be served at
   once on two L40S, and switching models per disputed span is not practical.
2. D7 then decides only whether escalation to the adjudicator is used, and from which
   dispute margin, on the development parts (`68_tune_locref.py escalation`).

### R3 — Few-shot examples (D4)

1. **Order**: R1 selects the extractor zero-shot first; R3 is decided afterwards, with the
   selected model only. Accepted risk, reported: another candidate might gain more from
   examples.
2. **Pool**: train parts only. These exist for Harvey2017, FGLOCTweet and GANDR (GeoWebNews
   has development folds only; the other datasets are held out whole).
3. **Selection**, deterministic: k = 3, one per train dataset, in the order GANDR,
   Harvey2017, FGLOCTweet. Within each, the train articles are shuffled with seed
   20261127, articles above 150 words (GANDR) or below 8 words (tweets) are skipped, and
   the first article is taken that adds at least one phenomenon not yet covered by the
   examples chosen so far, judged on the dataset's gold: a literal toponym, an associative
   toponym, an adjectival toponym, a location description with a nested toponym, no place
   at all. If none adds one, the first remaining article is taken.
   *Amended 2 Dec 2026, before any few-shot result (decided by Kai):* the fixed cap of 150
   words excluded every GANDR train report (1400 reports, 251–328 words; 25/50/75 %
   283/291/299). The GANDR cap is now the 25th percentile of the train part's word counts
   (lower nearest rank, `sorted(w)[int(0.25 · (n − 1))]`), which is 283 words. It follows from
   the data, not from the candidates, and keeps the example in the shorter quarter; one
   report adds about 500 tokens to every request. The tweet minimum of 8 words is unchanged.
4. **Annotation**: the source gold follows each dataset's own scheme (GANDR marks only one
   description per report, FGLOCTweet single-location units), so each example is annotated
   anew by Kai to guidelines v1.0, all mentions, in the extractor's output format. The
   source gold is stored beside it (`fewshot_v1.jsonl`, `source_part = "train"`).
5. **Rendering**: fixed order as in 3, compact JSON (as `load_fewshot` writes it), the same
   for every request.
6. **Decision**: the selected model on the development parts with k = 0 and k = 3. k = 3 is
   adopted only if the stratified paired bootstrap of the macro-F1 difference (as R1.6)
   gives p < 0.01 in its favour and the entry condition of R1.3 still holds; otherwise
   `n_fewshot = 0`. *Replaced 3 Dec 2026, after this result and before any tuned one: one decision
   for all models, on the tuned systems (decision 28).*
7. **No other k** is tried, so there is a single test.

**Built (3 Dec 2026, before any few-shot run):** `screen_all.sh --fewshot <ids>` checks the
annotation (`63d`), runs each model on the development parts with the three examples
(`63 --fewshot`; answers in their own `*_k3` files), and then `66 fewshot --model <id>` compares
the answers with and without them. "Unusable" answers are invalid, cut off or without confidences. It
refuses if either run is incomplete or used another version of the prompt. It is a report; whether
the examples are used is decision 28.

### R4 — Comparison models and tuning (decided by Kai, 3 Dec 2026)

*Changed by decision 29 (4 Dec 2026): the settings are chosen once for all models, not per model. Points
2, 4 and 5 and "Built" below describe the first tuning.*

Written after the R1 development scores of all candidates were known, and before any voting,
adjudicator or few-shot result and any held-out run of the pipeline. The extractor is the one R5
selects; "Gemma 4 31B" below was written before R5 and is read as R5.5 says.

1. **Systems**: besides Gemma 4 31B, the full pipeline is tuned and run with Qwen3.8-27B
   (another model family) and Gemma 4 E4B (a small model), each as its own adjudicator (R2).
   All three are tuned by the rules below, with no choice by eye. Qwen3.8-27B is admitted as
   a comparison although it failed R1.3: a cut-off answer counts as an empty answer, and the
   number of cut-offs is reported. *Gemma 4 26B-A4B was added on 3 Dec 2026 (decision 26).*
2. **Settings**: the grid point with the best development score, which is the one stage 68
   uses (strict toponym F1 + strict description F1). Equal scores: the point that changes the
   fewest current defaults in `config.toml`, then the first in grid order.
   - *Voting (D5, D6)*: the grid in `68_tune_locref.py` (overlap, boundary rule, k, τ, LLM
     weight) and one on/off option: whether the LLM alone may accept an address, postal code
     or highway exit (its weight in these categories is then at least k).
   - *Escalation (D7)*: the 13 points of stage 68 (no adjudicator, or 4 trigger sets × 3
     margins).
3. **Extra components** stay only if they beat leaving them out. The adjudicator is used only
   if its best point beats voting alone (paired bootstrap over articles, Holm-corrected over
   the 12 points with an adjudicator, α = 0.01); otherwise there is no escalation.
4. **Fixed, not tuned**: every NER member's weight 1, `confidence_aggregate = "mean"`,
   `desc_dispute_band = 0.2`, `stack_margin = 0.1`, operating point by F1.
5. **Unchanged rules**: calibration (per model), stacking (D6), and few-shot (R3). Member
   selection (D3) is replaced (below). R3.6 is replaced by decision 28.
6. **Reporting**: the primary comparison stays the Gemma 4 31B pipeline against the best
   member. Comparisons between models are secondary, with their own Holm correction.
7. **Departures from the guide**: the best escalation point instead of the knee of the curve;
   equal weights instead of down-weighting correlated members (the stacker tests learned
   weights); one on/off option instead of free per-category weights.

**Built (3 Dec 2026):** `locref/tuning.py` holds the rules. Every model is tuned as `<id>+k0` (without
the few-shot examples) and `<id>+k3` (with them), in this order: `64 calibrate`, `67`, `68 voting`,
`68 stack`, `68 escalation`, each with `--llm-model <id>+k0` or `+k3`. `68 fewshot` then makes the joint
decision (decision 28, `outputs/locref/fewshot_decision.md`); from there on, `<id>` alone means the chosen
version. Every stage writes its choice to `resources/tuned/` (commit these files), which the next
stages and stage 69 read; a stage run out of order is refused, and a rerun removes the later
stages' choices and the joint decision. `69 --model <id>` runs a comparison model. `68 stack` records nothing until
TabPFN and TabICL are installed (open item 5). Tested on synthetic data only.
`docker/locref/screen_all.sh --tune <ids>` does all of this: it first lists everything that is missing
(`68 ready`), runs the stages that need no server for all models and both versions at once, then
escalation for one model after the other, writes `outputs/locref/tuning_summary.md`, and makes the
joint decision. Finished stages are skipped; `--redo` starts again at calibrate.

**Member selection (D3), replaced 3 Dec 2026 before stage 67 ran for any model (decided by
Kai):** every combination of NER members is scored together with the LLM, each at its own best
vote threshold k, and the best is taken (equal F1: fewer members). Members are used only if it
beats the LLM alone (paired bootstrap, Holm over the combinations, α = 0.01). This departs from
the guide's forward selection, which adds one member at a time: on synthetic data with realistic
errors it stopped with no member in 5 of 5 runs, although all members together scored 2.5 to
17.5 points above the LLM alone.

### R5 — Second extractor selection, with prompt v3 (decided by Kai, 3 Dec 2026, before the run)

1. **Why**: the prompt of R1 (v2) contradicted itself (decision 21). The extractor is selected
   with the prompt that will be used.
2. **Rules**: R1 unchanged, including the entry condition (R1.3), for the same four models, all
   run again with every setting identical. Only the prompt differs.
3. **The new result counts, whatever it is.** The paper reports both selections and the reason
   for the second. This is the last selection: the prompt is not changed afterwards, except for
   the few-shot examples (R3).
4. **Wording check before the run**: `63f_list_errors.py` lists the errors the four models share
   on the development parts (v2 answers). The wording may be made clearer once from that list,
   only where the guidelines are unclear, never to copy one dataset's convention, and with no
   example from the development data in the prompt. Changes are recorded in decision 21.
5. **R4 after R5**: the selected model is the primary system. The comparison models are the
   others of Gemma 4 31B, Qwen3.8-27B and Gemma 4 E4B; if Gemma 4 26B-A4B is selected, it takes
   the place of Gemma 4 31B. The adjudicator is each system's own extractor (R2).
   *Gemma 4 26B-A4B was not selected and was added as a comparison model (decision 26).*
6. **Kept**: the v2 answers (`dev_prompt_v2.tar.gz` in `interim/locref/llm/`) and the R1 table
   (`select_dev.*`). The new table is `select_dev_extractor_v3.*`.

### Implementation (2 Dec 2026)

- `stats.macro_bootstrap` / `macro_compare`: the stratified paired bootstrap of R1.6, Holm at
  α; `bootstrap` and `paired_bootstrap` take an interval level (default 95 %, as in the
  reports written so far; the R1 table uses 1 − α = 99 %).
- `66_score_locref.py select --models <ids> [--datasets ...] [--part dev]`: the R1 table and
  decision (entry condition, per-dataset measure with intervals, macro, macro without GANDR,
  ties after Holm, throughput, ECE), `outputs/locref/select_dev.{md,json}`.
  `--sensitivity` repeats the same rules with the entry condition ignored, written to
  `select_dev_sensitivity.{md,json}` and marked as not the decision (added 2 Dec 2026 after
  the R1 result, to report how much the entry condition decided; it changes nothing in R1).
- `63b_diagnose_screen.py --part dev [ids]`: the cut-off and failure diagnosis on the
  development runs.
- `63_run_llm_extractor.py --fresh`: asks every article again, ignoring cached answers, so the
  throughput of R1.6 is measured (the 20 screen articles per dataset are development
  articles and would otherwise come from the cache).
- `screen_all.sh --part dev [ids]`: every model on the development parts with `--fresh`,
  then `66 select`.
- `63c_pick_fewshot.py`: the R3.3 selection (as amended), written to
  `outputs/locref/fewshot_candidates.jsonl` for annotation; it prints the GANDR cap and the
  length quartiles, and the quartiles again if the filter leaves nothing.

## Handed on to geocoding (decided by Kai, 2 Dec 2026)

**Qualified toponyms ("Joplin, Missouri").** Recognition keeps them as two toponyms, as
every benchmark and the survey's counting rule do (guidelines v1.0, definition 2). They are
linked by the geocoder, by one rule (below), in both places where they occur:

- *Inside a location description* ("between Joplin, Missouri, and Tulsa"), the region is no
  landmark and step 7 records no link (decision 43); the rule below links the two nested toponyms. A region at the end ("2 km west of Joplin, Missouri") is outside the description since
  3 Dec 2026 (decision 21); it is linked like a standalone toponym, by the rule below, whose A
  may be a toponym nested in a description.
- *Standalone toponyms* ("The tornado hit Joplin, Missouri, on Sunday") get only a path role in
  step 7 (decision 42), and the step-8 output (`output_v1`) carries no link between them. This is
  deliberate: the link is not part of recognition, no gold data annotate it, and it is
  not scored. No `contained_in` field is added to the output.

The geocoding stage derives the link from the step-8 records (span, category, document
text), with this rule:

1. **Candidate pair:** two toponym records A, B of the same document, B the next toponym
   after A, the text between them only a comma, or "in" with at most one side word
   (`A.span.end` … `B.span.start` matches `^\s*,\s*$` or
   `^\s+in\s+((north|south|east|west|central)[\w-]*\s+)?$`: "Joplin, Missouri", "Joplin in
   southwest Missouri"; "in" added by decision 44, up to 14.7% of news), B of category `admin_unit` (a state abbreviation such as "Mo." or
   "TX" is an `admin_unit` toponym too). Chains link in turn: "Joplin, Jasper County,
   Missouri" gives Joplin in Jasper County in Missouri.
2. **Confirmation by the gazetteer, not by the pattern:** a list of places ("Joplin, Moore
   and Norman") has the same form, and cities are `admin_unit` too. A pair is used as a
   containment constraint only if the gazetteer has a place named A inside a unit named B
   (GNIS or Census for US places; `geo/gazetteer.py`); otherwise A and B are resolved
   independently. Report how many candidate pairs were confirmed, and how many were not.
3. **Use:** a confirmed pair restricts A's candidates to those inside B, the classic cue
   (Lieberman, Samet & Sankaranarayanan 2010 call it a comma group); Moore, Oklahoma
   against the other Moores, and the several Oxfords in Mississippi.
4. **Descriptions** use the same rule on their nested toponyms (decision 43), so both cases
   reach the geocoder in one form.

## Open items (your decision or a manual step)

| # | item | needed by |
|---|---|---|
| 1 | Decision-model pass threshold (`readout.reference_tolerance`, now 0.01) | phase 1 |
| 2 | ~~HumSet-467: 7,745 tags in the file vs 8,213 − 205 in the paper~~ (reported, authors not asked: decision 25) | — |
| 3 | ~~Served model ids, HF repository + revision per candidate, pinned vLLM tag~~ (filled 2 Dec: `config.toml` `[[llm.candidates]]`, vLLM v0.34.0 by digest, needs NVIDIA driver ≥ 580). Muse Glimmer 30B and K2 Horizon 7B excluded (2 Dec): no reasoning-off mode in their templates; Gemma 4 31B added (decision 13); five candidates | — |
| 4 | Decision models: revisions, a wrapper command per vendor package (protocol in `readout.py`), vendor reference outputs for the phase-1 check, served ids of the base models (Qwen3.8-27B, Gemma 4 31B) | phase 1 / 7 |
| 5 | ~~TabPFN and TabICL on the server~~ (installed 3 Dec) | — |
| 6 | ~~GazPNE2 model zip into `docker/locref/gazpne2/`; nLORE code~~ (GazPNE2 runs; nLORE left out: decision 25) | — |
| 7 | ~~Few-shot examples (train parts only)~~ (annotated 3 Dec) and review of the extractor's definitions block (it is also the adjudicator's guidelines) | phase 2/5 |
| 8 | Role-annotated development sample (Q3): hand records go into each gold description's `attrs.roles` (step-7 format) | phase 7 |
| 9 | Corpus size and long articles: `max_tokens_extract` raised to 8192 (decision 18); still check the longest corpus articles (cut-offs are recorded, never parsed partially) | phase 5 |
| 10 | `test_sample.min_pub_date`; Wikipedia loader after Julian's branch is merged | phase 8 |
| 11 | ~~Guide corrections: GeoVirus has no duplicates; GeoWebNews comes from Gritta, not EUPEG~~ (done in the guide, 1 Dec) | — |
| 12 | ~~Guidelines v1.0: names inside names~~ (settled 3 Dec, decision 21) | — |
| 13 | Role labelling (step 7) and decision-model readouts: tune and examine after the final test of recognition (decision 34); class reported against a rule baseline, easy and hard items apart (decision 40); path role (decision 42); schema v3 and annotator guidelines v3.0 (decision 43), annotation form (decisions 45, 48); open: draw the pilot of about 50 descriptions, agreement per field, length of a trigger | next (Track A closed, decision 37) |
| 14 | Automatic GPU choice: `vllm.sh up` checks only the GPUs named in `LOCREF_GPUS` and refuses busy ones. Add `LOCREF_GPUS=auto` (two free GPUs of the same type) and let `screen_all.sh` wait for free GPUs instead of failing. Not before the final test: it would need a new commit and tag (8 Dec 2026) | after phase 10 |
| 15 | ~~Scoring rule of the new test set~~ (names and descriptions scored apart, 22 Dec 2026: decision 49) | — |

## Not verified

Run end to end on the real public datasets with a mock OpenAI-compatible server (also
answering readout requests), regex stand-ins for the NER members and a stand-in decision
model, all in a scratch data directory. On the server, extraction, the NER members, voting and the
adjudicator, TabPFN-3.5 and TabICLv2 have run with the real models on the development parts. The frozen run (69) ran the final test
(decision 37). Not yet run with real models: the role parser (65) and the vendors' decision-model packages. Role labelling
and the readouts are a later stage: not tuned, not examined (decision 34). Schema v3 (decision 43) is checked only
offline (self-test and trial); whether vLLM's xgrammar backend accepts it is shown by the first
run of 65 on GANDR development (`schema_valid` in its `.meta.json`).
