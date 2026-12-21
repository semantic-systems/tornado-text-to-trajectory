# Errors on humset467 (final test, locref-gemma-4-31b)

Descriptive, after the test (decision 38): stored outputs of `final_test/locref-gemma-4-31b/humset467`, 467 articles. Nothing is tested or changed. Written 2026-12-21 13:26 UTC, git 49be46f.

## Error types per system

Strict (ours): unmatched predictions and unmatched gold spans by type. Cafferata exact: tags after merging adjacent predictions.

**Strict**

| system | F1 | TP | pred shorter | pred longer | pred shifted | pred piece | pred joined | pred extra | gold shorter | gold longer | gold shifted | gold piece | gold joined | gold missed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pipeline | 49.9 | 4951 | 467 | 309 | 3 | 5269 | 13 | 1077 | 467 | 309 | 3 | 1680 | 15 | 320 |
| without the adjudicator | 49.9 | 4945 | 464 | 308 | 3 | 5298 | 13 | 1062 | 464 | 308 | 3 | 1688 | 15 | 322 |
| LLM alone | 50.0 | 4939 | 392 | 329 | 3 | 5232 | 13 | 1111 | 392 | 329 | 3 | 1672 | 15 | 395 |
| stanza | 46.0 | 4417 | 876 | 101 | 6 | 5104 | 1 | 969 | 876 | 101 | 6 | 1663 | 2 | 680 |
| flair_ontonotes | 46.4 | 4635 | 1013 | 52 | 8 | 5396 | 2 | 1129 | 1013 | 52 | 8 | 1745 | 4 | 288 |
| flair_conll | 43.5 | 4345 | 1219 | 33 | 2 | 5503 | 0 | 1113 | 1219 | 33 | 2 | 1795 | 0 | 351 |
| gazpne2 | 41.8 | 4211 | 986 | 55 | 12 | 4806 | 0 | 2310 | 986 | 55 | 12 | 1607 | 0 | 874 |

**Cafferata exact** (an incomplete tag, i.e. shorter, longer or shifted, is one FP and one FN)

| system | F1 | TP | shorter | longer | shifted | extra | missed | ignored overlaps |
|---|---|---|---|---|---|---|---|---|
| pipeline | 77.2 | 6159 | 827 | 351 | 33 | 906 | 320 | 341 |
| without the adjudicator | 77.4 | 6175 | 818 | 344 | 33 | 898 | 322 | 337 |
| LLM alone | 78.7 | 6259 | 626 | 367 | 37 | 936 | 395 | 281 |
| stanza | 69.0 | 5365 | 1567 | 101 | 25 | 756 | 680 | 479 |
| flair_ontonotes | 69.7 | 5608 | 1749 | 62 | 28 | 901 | 288 | 486 |
| flair_conll | 68.0 | 5451 | 1878 | 50 | 13 | 891 | 351 | 549 |
| gazpne2 | 60.6 | 5035 | 1675 | 126 | 29 | 2023 | 874 | 550 |

## Pipeline: who proposed the predictions

Strict: share right of the scored predictions. Cafferata exact: tags by outcome.

| proposed by | strict: predictions | strict: % right | Cafferata: tags | TP | incomplete | extra |
|---|---|---|---|---|---|---|
| LLM and NER | 11008 | 43.3 | 7916 | 5969 | 1044 | 592 |
| LLM only | 619 | 20.7 | 403 | 133 | 36 | 223 |
| NER only: flair_conll + gazpne2 | 24 | 16.7 | 19 | 4 | 4 | 11 |
| NER only: flair_conll + gazpne2 + stanza | 294 | 11.6 | 173 | 36 | 104 | 18 |
| NER only: flair_conll + stanza | 84 | 13.1 | 53 | 10 | 21 | 21 |
| NER only: gazpne2 + stanza | 60 | 10.0 | 53 | 7 | 2 | 41 |

## Pipeline, Cafferata exact: incomplete tags

By the words that differ (word lists, a reading aid).

| type | words that differ | tags |
|---|---|---|
| shorter | admin word ('province', 'region') | 400 |
| shorter | other words | 195 |
| shorter | list (comma, 'and') | 165 |
| longer | other words | 138 |
| longer | direction or part ('central', 'north of') | 79 |
| longer | list (comma, 'and') | 66 |
| longer | admin word ('province', 'region') | 66 |
| shorter | direction or part ('central', 'north of') | 54 |
| shifted | other words | 17 |
| shorter | 'the' | 13 |
| shifted | 'the' | 5 |
| shifted | direction or part ('central', 'north of') | 4 |
| shifted | admin word ('province', 'region') | 4 |
| shifted | list (comma, 'and') | 3 |
| longer | 'the' | 2 |

Most frequent edges (top 15):

| edge | tags |
|---|---|
| leaves out '<3 words>' at the end | 77 |
| leaves out '<4 words>' at the end | 67 |
| adds '<3 words>' at the start | 63 |
| leaves out 'provinces' at the end | 58 |
| leaves out 'districts' at the end | 47 |
| leaves out '<5 words>' at the end | 32 |
| adds '<4 words>' at the start | 30 |
| leaves out '<3 words>' at the start | 26 |
| leaves out 'district' at the end | 24 |
| leaves out 'governorates' at the end | 23 |
| leaves out 'lgas' at the end | 22 |
| leaves out 'state' at the end | 21 |
| adds 'between' at the start | 16 |
| leaves out '<6 words>' at the end | 14 |
| adds '#' at the end | 14 |

## Pipeline, Cafferata exact: extra tags (no gold overlap)

906 extra tags. The same name is gold elsewhere in the same article for 261 (28.8 %), and gold somewhere in the dataset for 515 (56.8 %).

| name | extra tags | gold somewhere |
|---|---|---|
| venezuela | 22 | yes |
| east | 20 | yes |
| south | 18 | yes |
| sudan | 17 | yes |
| north-east | 16 | no |
| yemen | 15 | yes |
| libya | 15 | yes |
| somalia | 13 | yes |
| west | 12 | yes |
| afghanistan | 11 | yes |
| southern governorates | 9 | no |
| region | 9 | no |
| syria | 9 | yes |
| africa | 9 | yes |
| cameroon | 9 | yes |

## Pipeline, Cafferata exact: missed gold spans

320 gold spans no tag overlaps.

| why | gold spans | % |
|---|---|---|
| accepted, labelled associative | 289 | 90.3 |
| rejected by the vote (NER only) | 14 | 4.4 |
| accepted, called adjectival | 7 | 2.2 |
| nobody proposed it | 6 | 1.9 |
| rejected by the vote (LLM had it) | 4 | 1.2 |

| name | missed |
|---|---|
| syria | 15 |
| bangladesh | 14 |
| colombia | 12 |
| tripoli | 12 |
| honduras | 10 |
| peru | 9 |
| drc | 7 |
| libya | 6 |
| panama | 6 |
| paraguay | 6 |
| yemen | 5 |
| al hudaydah | 5 |
| ecuador | 5 |
| bolivia | 5 |
| el salvador | 5 |

## Sample for coding by hand

`errors_humset467_sample.csv` (not tracked): 200 errors of the pipeline under Cafferata exact, seed 20261221: 100 extra, 60 incomplete, 40 missed. Codes for the `code` column:

- extra: `ASSOC` place used for its people or government ("Mali announced"); `UNANNOTATED` a literal place the gold leaves out; `NOT_PLACE` not a place; `OTHER`
- incomplete: `MODIFIER` the gold adds a word such as "central" or "province"; `LIST` the gold keeps a list as one span; `OURS_LONGER` our span has words the gold leaves out; `GOLD_ODD` the gold span looks wrong; `OTHER`
- missed: `MISSED` a place we should have found; `GOLD_ODD` the gold looks wrong; `OTHER`
