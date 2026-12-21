# Location reference recognition — test scores

Written 2026-12-21 11:25 UTC · configuration sha256 `1391f155be11` · recog-v1.1 · git `9d1eed2c62e6`

Micro-averaged over mentions; 95% intervals by bootstrap over articles (10000 resamples). Strict = identical span; relaxed = any overlap, one-to-one. Each dataset is scored under its own place definition (mapping below each table).

## Overview

Every dataset has its own definition of a place, so only systems are compared, never datasets, and scores of different datasets are not averaged.

### Place names in news articles: strict F1

| system | lgl | geovirus | trnews | geowebnews |
|---|---|---|---|---|
| pipeline (gemma-4-31b) | 82.0 | 92.6 | 91.0 | 90.9 |
| without the adjudicator | 81.4 | 92.5 | 90.5 | 90.5 |
| without the adjudicator and gazpne2 | 81.5 | 93.2 | 90.4 | 91.7 |
| LLM alone (with examples) | 80.6 | 92.4 | 88.6 | 87.5 |
| stanza | 67.6 | 84.5 | 75.6 | 69.6 |
| flair_ontonotes | 71.3 | 89.4 | 80.7 | 76.4 |
| flair_conll | 74.2 | 94.6 | 82.5 | 78.9 |
| gazpne2 | 63.8 | 78.5 | 71.7 | 67.3 |

### Location references in reports and tweets: strict F1

| system | humset467 | harvey2017 | fgloctweet |
|---|---|---|---|
| pipeline (gemma-4-31b) | 49.9 | 83.9 | 83.6 |
| without the adjudicator | 49.9 | 84.0 | 83.1 |
| without the adjudicator and gazpne2 | 50.6 | 83.0 | 81.6 |
| LLM alone (with examples) | 50.0 | 84.6 | 81.3 |
| stanza | 46.0 | 57.7 | 60.6 |
| flair_ontonotes | 46.4 | 53.5 | 68.9 |
| flair_conll | 43.5 | 54.2 | 70.6 |
| gazpne2 | 41.8 | 59.8 | 69.9 |

### Location descriptions, one annotated per article: share found exactly

| system | gandr |
|---|---|
| pipeline (gemma-4-31b) | 98.5 |
| without the adjudicator | 98.5 |
| without the adjudicator and gazpne2 | 98.5 |
| LLM alone (with examples) | 98.5 |

## lgl (test, 588 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 75.4 [73.2, 77.5] | 89.8 [88.6, 91.0] | 82.0 [80.3, 83.6] | 82.6 [80.7, 84.5] | 98.4 [98.0, 98.9] | 89.8 [88.6, 91.0] |
| without the adjudicator | 74.7 [72.4, 76.9] | 89.5 [88.2, 90.7] | 81.4 [79.7, 83.1] | 82.2 [80.3, 84.2] | 98.5 [98.1, 98.9] | 89.7 [88.4, 90.8] |
| without the adjudicator and gazpne2 | 75.1 [72.8, 77.3] | 89.1 [87.9, 90.4] | 81.5 [79.8, 83.2] | 82.9 [81.0, 84.9] | 98.4 [98.0, 98.8] | 90.0 [88.8, 91.2] |
| LLM alone (with examples) | 74.6 [72.4, 76.7] | 87.6 [86.3, 88.8] | 80.6 [79.0, 82.1] | 83.2 [81.2, 85.1] | 97.7 [97.1, 98.2] | 89.8 [88.7, 90.9] |
| stanza | 74.1 [72.0, 76.2] | 62.2 [60.1, 64.4] | 67.6 [65.9, 69.3] | 85.5 [83.7, 87.2] | 71.8 [69.6, 73.9] | 78.1 [76.6, 79.5] |
| flair_ontonotes | 76.8 [74.7, 78.8] | 66.5 [64.4, 68.6] | 71.3 [69.6, 72.9] | 86.7 [84.9, 88.4] | 75.1 [72.9, 77.3] | 80.5 [79.1, 81.9] |
| flair_conll | 79.5 [77.5, 81.5] | 69.6 [67.5, 71.6] | 74.2 [72.6, 75.8] | 86.9 [85.2, 88.6] | 76.0 [73.8, 78.2] | 81.1 [79.7, 82.5] |
| gazpne2 | 60.9 [58.7, 63.1] | 66.9 [64.7, 69.0] | 63.8 [62.0, 65.5] | 76.9 [74.9, 78.8] | 84.4 [81.9, 86.7] | 80.5 [79.1, 81.9] |

Mapping: predictions `toponyms`, usage `all`, adjectival `True`, gold levels `toponym`. Source: Gritta et al. 2020, §2.1: LGL has some adjectival forms and demonyms as ordinary toponyms and does not distinguish usage; guide §4.


Published results on this dataset (reported alongside, not re-run, not tested; guide §5):

| paper | system | evaluated on | counting rule | F1 | pipeline (gemma-4-31b), same rule |
|---|---|---|---|---|---|
| Wang & Hu 2019 (EUPEG) | DBpedia Spotlight | whole dataset | eupeg | 71.3 | 82.0 (+10.7) |
| Hu et al. 2023 (survey) | Stanza 1.2 | whole dataset | survey | 72.2 | 85.3 (+13.1) |
| Hu et al. 2023 (survey) | Flair NER (Ont) | whole dataset | survey | 75.5 | 85.3 (+9.8) |
| Hu et al. 2023 (survey) | Flair NER | whole dataset | survey | 74.8 | 85.3 (+10.5) |
| Hu et al. 2023 (survey) | GazPNE2 | whole dataset | survey | 68.9 | 85.3 (+16.4) |
| Hu et al. 2023 (survey) | nLORE | whole dataset | survey | 60.3 | 85.3 (+25.0) |
| Hu et al. 2023 (survey) | Flair NER (Ont) (best of 27 approaches) | whole dataset | survey | 75.5 | 85.3 (+9.8) |

## geovirus (test, 229 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 90.3 [88.0, 92.4] | 95.1 [93.8, 96.2] | 92.6 [91.2, 94.0] | 91.5 [89.3, 93.5] | 96.4 [95.2, 97.4] | 93.9 [92.6, 95.0] |
| without the adjudicator | 90.0 [87.8, 92.2] | 95.1 [93.8, 96.2] | 92.5 [91.1, 93.8] | 91.3 [89.1, 93.3] | 96.4 [95.2, 97.4] | 93.7 [92.5, 94.9] |
| without the adjudicator and gazpne2 | 91.6 [89.6, 93.5] | 94.8 [93.5, 96.0] | 93.2 [91.9, 94.4] | 93.0 [91.1, 94.7] | 96.2 [95.0, 97.2] | 94.5 [93.4, 95.6] |
| LLM alone (with examples) | 91.5 [89.9, 93.0] | 93.4 [92.0, 94.7] | 92.4 [91.3, 93.5] | 94.1 [92.7, 95.5] | 96.0 [94.8, 97.1] | 95.1 [94.1, 95.9] |
| stanza | 85.7 [83.6, 87.7] | 83.4 [81.6, 85.3] | 84.5 [82.8, 86.2] | 93.7 [91.7, 95.3] | 91.2 [89.6, 92.6] | 92.4 [91.0, 93.6] |
| flair_ontonotes | 90.1 [88.6, 91.4] | 88.8 [87.2, 90.4] | 89.4 [88.1, 90.7] | 96.6 [95.6, 97.5] | 95.3 [93.9, 96.6] | 95.9 [95.0, 96.8] |
| flair_conll | 93.7 [92.1, 95.1] | 95.5 [94.5, 96.6] | 94.6 [93.5, 95.5] | 94.6 [93.3, 95.9] | 96.5 [95.5, 97.4] | 95.6 [94.7, 96.3] |
| gazpne2 | 74.1 [70.8, 77.3] | 83.4 [81.2, 85.5] | 78.5 [75.9, 81.0] | 82.1 [79.3, 84.8] | 92.4 [90.9, 93.8] | 87.0 [85.2, 88.6] |

Mapping: predictions `toponyms`, usage `all`, adjectival `False`, gold levels `toponym`. Source: Gritta et al. 2018, §4.3: buildings, POIs, street names and rivers are not annotated (rivers stay: our category holds other natural features too); Gritta et al. 2020, §4.6: no adjectival toponyms.


Published results on this dataset (reported alongside, not re-run, not tested; guide §5):

| paper | system | evaluated on | counting rule | F1 | pipeline (gemma-4-31b), same rule |
|---|---|---|---|---|---|
| Hu et al. 2023 (survey) | Stanza 1.2 | whole dataset | survey | 89.0 | 93.2 (+4.2) |
| Hu et al. 2023 (survey) | Flair NER (Ont) | whole dataset | survey | 92.6 | 93.2 (+0.6) |
| Hu et al. 2023 (survey) | Flair NER | whole dataset | survey | 93.1 | 93.2 (+0.1) |
| Hu et al. 2023 (survey) | GazPNE2 | whole dataset | survey | 83.4 | 93.2 (+9.8) |
| Hu et al. 2023 (survey) | nLORE | whole dataset | survey | 71.2 | 93.2 (+22.0) |
| Hu et al. 2023 (survey) | Flair NER (best of 27 approaches) | whole dataset | survey | 93.1 | 93.2 (+0.1) |

## trnews (test, 118 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 87.1 [84.3, 89.5] | 95.1 [93.5, 96.6] | 91.0 [89.0, 92.7] | 90.6 [88.1, 92.6] | 98.9 [98.3, 99.5] | 94.6 [93.2, 95.7] |
| without the adjudicator | 86.5 [83.6, 88.9] | 94.8 [93.2, 96.3] | 90.5 [88.4, 92.2] | 90.2 [87.7, 92.3] | 98.9 [98.3, 99.5] | 94.4 [92.9, 95.5] |
| without the adjudicator and gazpne2 | 86.7 [83.8, 89.1] | 94.3 [92.6, 95.7] | 90.4 [88.3, 92.1] | 90.9 [88.4, 92.9] | 98.9 [98.2, 99.4] | 94.7 [93.3, 95.8] |
| LLM alone (with examples) | 85.4 [82.3, 88.0] | 92.0 [90.0, 93.8] | 88.6 [86.3, 90.6] | 91.0 [88.4, 93.0] | 98.0 [97.2, 98.8] | 94.4 [93.0, 95.5] |
| stanza | 85.3 [82.3, 88.0] | 67.9 [63.9, 71.9] | 75.6 [72.5, 78.5] | 94.1 [91.9, 96.0] | 74.9 [70.8, 78.8] | 83.4 [80.7, 85.9] |
| flair_ontonotes | 88.6 [85.9, 90.9] | 74.1 [70.7, 77.5] | 80.7 [78.0, 83.1] | 95.4 [93.6, 96.9] | 79.8 [76.5, 83.2] | 86.9 [84.7, 89.0] |
| flair_conll | 90.5 [87.9, 92.7] | 75.9 [72.5, 79.2] | 82.5 [80.0, 84.9] | 95.3 [93.5, 96.8] | 79.9 [76.4, 83.4] | 86.9 [84.6, 89.1] |
| gazpne2 | 74.6 [71.1, 77.9] | 69.0 [64.3, 73.7] | 71.7 [68.5, 74.8] | 86.7 [83.7, 89.4] | 80.2 [74.7, 85.5] | 83.3 [80.1, 86.3] |

Mapping: predictions `toponyms`, usage `all`, adjectival `True`, gold levels `toponym`. Source: Gritta et al. 2020, §2.1: adjectival toponyms, facilities and place names inside other names are annotated, and usage is not distinguished; demonyms and languages are not, but our output has one flag for all of them.


Published results on this dataset (reported alongside, not re-run, not tested; guide §5):

| paper | system | evaluated on | counting rule | F1 | pipeline (gemma-4-31b), same rule |
|---|---|---|---|---|---|
| Wang & Hu 2019 (EUPEG) | TopoCluster | whole dataset | eupeg | 79.0 | 91.0 (+12.0) |
| Hu et al. 2023 (survey) | Stanza 1.2 | whole dataset | survey | 81.0 | 92.6 (+11.6) |
| Hu et al. 2023 (survey) | Flair NER (Ont) | whole dataset | survey | 82.3 | 92.6 (+10.3) |
| Hu et al. 2023 (survey) | Flair NER | whole dataset | survey | 81.1 | 92.6 (+11.5) |
| Hu et al. 2023 (survey) | GazPNE2 | whole dataset | survey | 75.8 | 92.6 (+16.8) |
| Hu et al. 2023 (survey) | nLORE | whole dataset | survey | 67.6 | 92.6 (+25.0) |
| Hu et al. 2023 (survey) | Flair NER (Ont) (best of 27 approaches) | whole dataset | survey | 82.3 | 92.6 (+10.3) |

## geowebnews (test, 40 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 90.2 [84.4, 95.3] | 91.5 [87.4, 94.7] | 90.9 [86.5, 94.5] | 93.5 [87.9, 98.2] | 94.8 [91.7, 97.4] | 94.2 [90.4, 97.1] |
| without the adjudicator | 89.7 [83.9, 94.8] | 91.3 [87.3, 94.6] | 90.5 [86.1, 94.2] | 93.1 [87.4, 97.9] | 94.8 [91.7, 97.4] | 94.0 [90.2, 96.9] |
| without the adjudicator and gazpne2 | 92.1 [87.0, 96.3] | 91.3 [87.1, 94.7] | 91.7 [88.0, 94.7] | 95.6 [90.7, 99.3] | 94.8 [91.7, 97.4] | 95.2 [92.4, 97.5] |
| LLM alone (with examples) | 88.9 [83.2, 94.0] | 86.2 [81.5, 90.4] | 87.5 [83.2, 91.5] | 95.7 [90.8, 99.5] | 92.8 [89.4, 95.8] | 94.2 [91.6, 96.5] |
| stanza | 84.2 [76.5, 90.7] | 59.4 [52.3, 66.4] | 69.6 [63.4, 75.6] | 93.9 [87.8, 98.4] | 66.2 [59.1, 72.9] | 77.6 [72.3, 82.6] |
| flair_ontonotes | 91.4 [87.4, 95.2] | 65.6 [59.2, 72.0] | 76.4 [71.4, 81.1] | 98.0 [95.9, 99.6] | 70.3 [63.6, 76.8] | 81.9 [77.1, 86.1] |
| flair_conll | 94.0 [88.5, 98.3] | 68.0 [59.8, 75.6] | 78.9 [72.9, 84.0] | 95.4 [89.7, 99.7] | 69.1 [60.6, 76.7] | 80.1 [74.0, 85.2] |
| gazpne2 | 72.4 [64.3, 80.0] | 62.9 [56.4, 69.6] | 67.3 [61.4, 73.2] | 82.7 [76.2, 88.5] | 71.8 [64.9, 78.8] | 76.8 [71.8, 81.5] |

Mapping: predictions `toponyms`, usage `all`, adjectival `True`, gold levels `toponym`. Source: GWN type → literal/associative mapping after Gritta et al. 2020 (GWN_TYPES).

- usage, pipeline (gemma-4-31b): accuracy 85.4, macro-F1 84.7, κ 0.70 on 444 matched toponyms
- usage, without the adjudicator: accuracy 85.3, macro-F1 84.7, κ 0.69 on 443 matched toponyms
- usage, without the adjudicator and gazpne2: accuracy 85.1, macro-F1 84.5, κ 0.69 on 443 matched toponyms
- usage, LLM alone (with examples): accuracy 86.8, macro-F1 86.2, κ 0.72 on 418 matched toponyms
- usage, stanza: accuracy 69.4, macro-F1 41.0, κ 0.00 on 288 matched toponyms
- usage, flair_ontonotes: accuracy 69.8, macro-F1 41.1, κ 0.00 on 318 matched toponyms
- usage, flair_conll: accuracy 70.0, macro-F1 41.2, κ 0.00 on 330 matched toponyms
- usage, gazpne2: accuracy 64.6, macro-F1 39.2, κ 0.00 on 305 matched toponyms

Strict recall by gold category:

| category | gold | pipeline (gemma-4-31b) | without the adjudicator | without the adjudicator and gazpne2 | LLM alone (with examples) | stanza | flair_ontonotes | flair_conll | gazpne2 |
|---|---:|---|---|---|---|---|---|---|---|
| Coercion | 34 | 70.6 | 70.6 | 67.6 | 67.6 | 26.5 | 47.1 | 44.1 | 41.2 |
| Demonym | 16 | 81.2 | 81.2 | 81.2 | 81.2 | 0.0 | 0.0 | 0.0 | 6.2 |
| Embedded_Literal | 1 | 100.0 | 100.0 | 100.0 | 100.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| Embedded_Non_Lit | 61 | 60.7 | 60.7 | 62.3 | 63.9 | 4.9 | 8.2 | 8.2 | 47.5 |
| Homonym | 4 | 100.0 | 100.0 | 100.0 | 75.0 | 75.0 | 75.0 | 75.0 | 100.0 |
| Language | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| Literal | 160 | 100.0 | 99.4 | 99.4 | 98.8 | 89.4 | 93.1 | 98.8 | 89.4 |
| Literal_Modifier | 30 | 100.0 | 100.0 | 100.0 | 83.3 | 56.7 | 83.3 | 83.3 | 40.0 |
| Metonymic | 47 | 100.0 | 100.0 | 100.0 | 85.1 | 78.7 | 87.2 | 91.5 | 78.7 |
| Mixed | 41 | 97.6 | 97.6 | 97.6 | 97.6 | 75.6 | 78.0 | 80.5 | 68.3 |
| Non_Literal_Modifier | 90 | 97.8 | 97.8 | 97.8 | 84.4 | 50.0 | 52.2 | 53.3 | 41.1 |

Published results on this dataset (reported alongside, not re-run, not tested; guide §5):

| paper | system | evaluated on | counting rule | F1 | pipeline (gemma-4-31b), same rule |
|---|---|---|---|---|---|
| Wang & Hu 2019 (EUPEG) | StanfordNER | whole dataset | eupeg | 73.9 | 90.9 (other test articles) |
| Gritta et al. 2020 | NCRF++, trained on GeoWebNews | all 200 articles, five-fold cross-validation | not stated | 88.6 | – |
| Li et al. 2023 | GeoLM, trained on GeoWebNews | 20 % of the articles, only names with coordinates | strict | 83.9 | 90.9 (other test articles) |
| GeoReasoner (CIKM 2024) | GeoReasoner, trained on GeoWebNews | split not stated, only names with coordinates | strict | 85.2 | 90.9 (other test articles) |

## humset467 (test, 467 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 41.0 [39.1, 42.8] | 63.9 [62.2, 65.7] | 49.9 [48.1, 51.8] | 61.4 [59.6, 63.1] | 95.8 [94.8, 96.6] | 74.8 [73.5, 76.1] |
| without the adjudicator | 40.9 [39.0, 42.8] | 63.8 [62.1, 65.6] | 49.9 [48.0, 51.7] | 61.3 [59.6, 63.1] | 95.7 [94.8, 96.6] | 74.8 [73.4, 76.1] |
| without the adjudicator and gazpne2 | 41.6 [39.7, 43.5] | 64.5 [62.8, 66.2] | 50.6 [48.7, 52.4] | 61.7 [60.0, 63.5] | 95.6 [94.6, 96.5] | 75.0 [73.7, 76.3] |
| LLM alone (with examples) | 41.1 [39.2, 43.0] | 63.8 [62.1, 65.5] | 50.0 [48.2, 51.8] | 61.1 [59.4, 62.9] | 94.8 [93.8, 95.7] | 74.3 [73.0, 75.6] |
| stanza | 38.5 [36.7, 40.3] | 57.0 [55.2, 58.9] | 46.0 [44.2, 47.7] | 61.6 [59.9, 63.3] | 91.2 [89.7, 92.6] | 73.5 [72.2, 74.8] |
| flair_ontonotes | 37.9 [36.0, 39.8] | 59.8 [57.8, 61.9] | 46.4 [44.4, 48.4] | 60.9 [59.3, 62.6] | 96.3 [95.6, 96.8] | 74.6 [73.4, 75.9] |
| flair_conll | 35.6 [33.7, 37.5] | 56.1 [53.9, 58.3] | 43.5 [41.6, 45.5] | 60.5 [59.0, 62.2] | 95.5 [94.2, 96.5] | 74.1 [72.8, 75.4] |
| gazpne2 | 34.0 [32.4, 35.6] | 54.4 [52.5, 56.3] | 41.8 [40.2, 43.5] | 55.5 [54.0, 57.1] | 88.7 [87.1, 90.2] | 68.3 [67.1, 69.5] |

Mapping: predictions `outermost`, usage `literal`, adjectival `False`, gold levels `reference`. Source: HumSet-467 spans include modifiers and lists ('central Mali'); scored against outermost literal references.

- usage, pipeline (gemma-4-31b): accuracy 100.0, macro-F1 100.0, κ nan on 4573 matched toponyms
- usage, without the adjudicator: accuracy 100.0, macro-F1 100.0, κ nan on 4579 matched toponyms
- usage, without the adjudicator and gazpne2: accuracy 100.0, macro-F1 100.0, κ nan on 4628 matched toponyms
- usage, LLM alone (with examples): accuracy 100.0, macro-F1 100.0, κ nan on 4505 matched toponyms
- usage, stanza: accuracy 100.0, macro-F1 100.0, κ nan on 4417 matched toponyms
- usage, flair_ontonotes: accuracy 100.0, macro-F1 100.0, κ nan on 4635 matched toponyms
- usage, flair_conll: accuracy 100.0, macro-F1 100.0, κ nan on 4345 matched toponyms
- usage, gazpne2: accuracy 100.0, macro-F1 100.0, κ nan on 4211 matched toponyms

Published results on this dataset (reported alongside, not re-run, not tested; guide §5):

| paper | system | evaluated on | counting rule | F1 | pipeline (gemma-4-31b), same rule |
|---|---|---|---|---|---|
| Cafferata et al. 2026 | GPT 4o JSON | whole dataset | cafferata_exact | 84.0 | 77.2 (-6.8) |
| Cafferata et al. 2026 | SpaCy TRF tuned | whole dataset | cafferata_exact | 84.0 | 77.2 (-6.8) |
| Cafferata et al. 2026 | SpaCy TRF tuned | whole dataset | cafferata_partial | 94.0 | 92.3 (-1.7) |
| Cafferata et al. 2026 | GPT 4o JSON | whole dataset | cafferata_partial | 88.0 | 92.3 (+4.3) |

## harvey2017 (test, 200 articles) — **provisional split**

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 78.1 [73.7, 82.4] | 90.6 [86.8, 93.9] | 83.9 [80.1, 87.4] | 84.2 [80.7, 87.8] | 97.7 [95.9, 99.2] | 90.5 [88.1, 92.7] |
| without the adjudicator | 78.3 [73.8, 82.5] | 90.6 [86.9, 93.9] | 84.0 [80.2, 87.5] | 84.2 [80.5, 87.8] | 97.4 [95.5, 99.1] | 90.3 [87.9, 92.6] |
| without the adjudicator and gazpne2 | 77.9 [73.4, 82.3] | 88.9 [84.6, 92.6] | 83.0 [79.0, 86.8] | 85.0 [81.3, 88.6] | 96.9 [94.6, 98.6] | 90.5 [88.0, 92.8] |
| LLM alone (with examples) | 79.1 [74.7, 83.4] | 90.9 [87.3, 94.1] | 84.6 [80.8, 88.1] | 85.1 [81.5, 88.5] | 97.7 [95.9, 99.2] | 91.0 [88.6, 93.2] |
| stanza | 61.0 [54.5, 67.0] | 54.9 [48.8, 60.7] | 57.7 [51.8, 63.3] | 85.7 [81.9, 89.5] | 77.1 [72.3, 81.7] | 81.2 [78.0, 84.3] |
| flair_ontonotes | 48.8 [42.9, 54.7] | 59.1 [53.2, 64.6] | 53.5 [47.7, 58.9] | 71.9 [67.6, 76.2] | 87.1 [83.3, 90.7] | 78.8 [75.7, 81.8] |
| flair_conll | 48.9 [43.0, 54.7] | 60.9 [55.0, 66.2] | 54.2 [48.5, 59.7] | 71.8 [67.3, 76.3] | 89.4 [85.9, 92.7] | 79.6 [76.3, 82.8] |
| gazpne2 | 55.5 [49.6, 61.4] | 64.9 [59.5, 70.2] | 59.8 [54.2, 65.3] | 76.5 [72.3, 80.6] | 89.4 [86.0, 92.7] | 82.5 [79.6, 85.2] |
| pipeline (gemma-4-31b) [unmapped: outermost] | 52.5 [46.7, 58.4] | 73.7 [68.6, 78.5] | 61.4 [55.8, 66.8] | 69.0 [64.4, 73.7] | 96.9 [94.7, 98.8] | 80.6 [77.3, 83.8] |
| without the adjudicator [unmapped: outermost] | 52.3 [46.6, 58.2] | 73.4 [68.3, 78.2] | 61.1 [55.6, 66.5] | 68.8 [64.2, 73.5] | 96.6 [94.3, 98.5] | 80.4 [77.0, 83.6] |
| without the adjudicator and gazpne2 [unmapped: outermost] | 51.6 [45.7, 57.7] | 71.7 [66.3, 76.7] | 60.0 [54.3, 65.6] | 69.1 [64.4, 73.9] | 96.0 [93.5, 98.2] | 80.4 [76.9, 83.6] |
| LLM alone (with examples) [unmapped: outermost] | 52.6 [46.7, 58.5] | 73.4 [68.3, 78.2] | 61.3 [55.6, 66.7] | 69.3 [64.6, 74.0] | 96.9 [94.6, 98.8] | 80.8 [77.4, 84.1] |
| stanza [unmapped: outermost] | 52.9 [46.2, 59.5] | 51.4 [45.2, 57.4] | 52.2 [46.0, 58.0] | 79.4 [74.9, 83.8] | 77.1 [72.3, 81.7] | 78.3 [74.9, 81.4] |
| flair_ontonotes [unmapped: outermost] | 48.8 [42.9, 54.7] | 59.1 [53.2, 64.6] | 53.5 [47.7, 58.9] | 71.9 [67.6, 76.2] | 87.1 [83.3, 90.7] | 78.8 [75.7, 81.8] |
| flair_conll [unmapped: outermost] | 48.9 [43.0, 54.7] | 60.9 [55.0, 66.2] | 54.2 [48.5, 59.7] | 71.8 [67.3, 76.3] | 89.4 [85.9, 92.7] | 79.6 [76.3, 82.8] |
| gazpne2 [unmapped: outermost] | 49.3 [43.6, 55.2] | 61.1 [55.7, 66.5] | 54.6 [49.1, 60.1] | 72.1 [67.9, 76.3] | 89.4 [86.0, 92.7] | 79.8 [76.8, 82.7] |

Mapping: predictions `units`, usage `all`, adjectival `False`, gold levels `toponym, description`. Source: Hu et al. 2023, Table 1 (LOCREF.md decision 29): an address is one unit with its city, state and postal code (C1); intersections (C5), multiple areas (C10) and road segments (C11) are kept whole; everything else is a name without 'near', 'downtown' or 'area'. Final full stops are annotated inconsistently and do not count.

Rows marked [unmapped: outermost] score the same output without the unit mapping, to show its effect.


Strict recall by gold category:

| category | gold | pipeline (gemma-4-31b) | without the adjudicator | without the adjudicator and gazpne2 | LLM alone (with examples) | stanza | flair_ontonotes | flair_conll | gazpne2 |
|---|---:|---|---|---|---|---|---|---|---|
| address | 62 | 90.3 | 91.9 | 93.5 | 93.5 | 37.1 | 1.6 | 0.0 | 29.0 |
| admin_unit | 132 | 94.7 | 93.9 | 87.9 | 94.7 | 73.5 | 79.5 | 80.3 | 80.3 |
| highway_exit | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 100.0 |
| intersection | 15 | 53.3 | 53.3 | 53.3 | 53.3 | 26.7 | 0.0 | 0.0 | 0.0 |
| natural_feature | 15 | 93.3 | 93.3 | 100.0 | 86.7 | 53.3 | 66.7 | 100.0 | 60.0 |
| poi | 59 | 94.9 | 94.9 | 94.9 | 94.9 | 47.5 | 64.4 | 64.4 | 72.9 |
| road_segment | 1 | 100.0 | 100.0 | 100.0 | 100.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| traffic_way | 65 | 87.7 | 87.7 | 87.7 | 87.7 | 49.2 | 81.5 | 83.1 | 76.9 |

Published results on this dataset (reported alongside, not re-run, not tested; guide §5):

| paper | system | evaluated on | counting rule | F1 | pipeline (gemma-4-31b), same rule |
|---|---|---|---|---|---|
| Hu et al. 2023 (Geo-GPT) | Geo-GPT-4, 22 examples | 978 of the 1,000 tweets (all but the 22 prompt examples) | strict | 69.5 | 83.9 (other test articles) |

## fgloctweet (test, 1868 articles) — **provisional split**

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 83.0 [80.7, 85.3] | 84.2 [81.8, 86.4] | 83.6 [81.5, 85.6] | 91.9 [90.1, 93.5] | 93.1 [91.6, 94.5] | 92.5 [91.3, 93.6] |
| without the adjudicator | 82.2 [79.9, 84.5] | 83.9 [81.6, 86.2] | 83.1 [80.9, 85.1] | 91.4 [89.6, 93.1] | 93.3 [91.8, 94.7] | 92.3 [91.1, 93.5] |
| without the adjudicator and gazpne2 | 81.2 [78.7, 83.5] | 82.1 [79.6, 84.5] | 81.6 [79.4, 83.8] | 91.8 [90.1, 93.5] | 92.9 [91.4, 94.4] | 92.4 [91.2, 93.5] |
| LLM alone (with examples) | 80.6 [78.1, 83.1] | 81.9 [79.3, 84.3] | 81.3 [78.9, 83.5] | 91.9 [90.1, 93.5] | 93.3 [91.8, 94.7] | 92.6 [91.4, 93.7] |
| stanza | 75.8 [72.6, 78.9] | 50.6 [47.1, 54.0] | 60.6 [57.4, 63.8] | 93.9 [92.1, 95.5] | 62.6 [59.4, 65.9] | 75.1 [72.6, 77.6] |
| flair_ontonotes | 76.7 [73.8, 79.7] | 62.6 [59.4, 65.8] | 68.9 [66.0, 71.8] | 93.1 [91.3, 94.8] | 75.9 [73.1, 78.7] | 83.6 [81.7, 85.5] |
| flair_conll | 75.8 [72.9, 78.7] | 66.0 [62.8, 69.1] | 70.6 [67.8, 73.3] | 90.7 [88.7, 92.6] | 78.9 [76.1, 81.6] | 84.4 [82.5, 86.2] |
| gazpne2 | 74.5 [71.6, 77.4] | 65.8 [62.9, 68.7] | 69.9 [67.2, 72.5] | 90.1 [88.0, 92.0] | 79.5 [77.0, 81.9] | 84.4 [82.7, 86.1] |
| pipeline (gemma-4-31b) [unmapped: outermost] | 79.7 [77.2, 82.1] | 78.0 [75.0, 80.9] | 78.8 [76.4, 81.2] | 91.9 [90.2, 93.6] | 90.0 [87.9, 92.0] | 91.0 [89.5, 92.3] |
| without the adjudicator [unmapped: outermost] | 79.3 [76.8, 81.7] | 78.8 [76.1, 81.5] | 79.1 [76.7, 81.4] | 91.5 [89.7, 93.2] | 90.9 [89.2, 92.5] | 91.2 [89.9, 92.4] |
| without the adjudicator and gazpne2 [unmapped: outermost] | 78.6 [76.1, 81.1] | 77.5 [74.8, 80.3] | 78.1 [75.6, 80.4] | 92.0 [90.2, 93.6] | 90.7 [89.0, 92.4] | 91.3 [90.1, 92.5] |
| LLM alone (with examples) [unmapped: outermost] | 78.0 [75.4, 80.5] | 77.2 [74.3, 80.0] | 77.6 [75.0, 80.1] | 91.9 [90.2, 93.5] | 91.0 [89.3, 92.6] | 91.4 [90.2, 92.7] |
| stanza [unmapped: outermost] | 75.8 [72.6, 78.9] | 50.6 [47.1, 54.0] | 60.6 [57.4, 63.8] | 93.9 [92.1, 95.5] | 62.6 [59.4, 65.9] | 75.1 [72.6, 77.6] |
| flair_ontonotes [unmapped: outermost] | 76.7 [73.8, 79.7] | 62.6 [59.4, 65.8] | 68.9 [66.0, 71.8] | 93.1 [91.3, 94.8] | 75.9 [73.1, 78.7] | 83.6 [81.7, 85.5] |
| flair_conll [unmapped: outermost] | 75.8 [72.9, 78.7] | 66.0 [62.8, 69.1] | 70.6 [67.8, 73.3] | 90.7 [88.7, 92.6] | 78.9 [76.1, 81.6] | 84.4 [82.5, 86.2] |
| gazpne2 [unmapped: outermost] | 74.5 [71.6, 77.4] | 65.8 [62.9, 68.7] | 69.9 [67.2, 72.5] | 90.1 [88.0, 92.0] | 79.5 [77.0, 81.9] | 84.4 [82.7, 86.1] |

Mapping: predictions `units`, usage `all`, adjectival `False`, gold levels `reference`. Source: FGLOCTweet's unit (Fernández-Martínez 2022, §3 and Fig. 1): one proper-noun reference with an optional distance, direction, movement or time marker ('16 KM ESE of Shimoda', 'south of Madrid'); lists, hierarchies and intersections are separate references (Table 1: '48 St' and '32 Ave NE'). So offset and direction descriptions are kept whole and every other description is scored through its toponyms, except a path or part-of description with one name and a marker inside FGLOCTweet's spans ('southbound I-91'). Gold is LORE output revised by hand, no agreement reported.

Rows marked [unmapped: outermost] score the same output without the unit mapping, to show its effect.


## gandr (test, 400 articles) — **provisional split**

| system | strict accuracy | relaxed accuracy |
|---|---|---|
| pipeline (gemma-4-31b) † | 98.5 [97.2, 99.5] | 99.7 [99.2, 100.0] |
| without the adjudicator † | 98.5 [97.2, 99.5] | 99.7 [99.2, 100.0] |
| without the adjudicator and gazpne2 † | 98.5 [97.2, 99.5] | 99.7 [99.2, 100.0] |
| LLM alone (with examples) † | 98.5 [97.2, 99.5] | 99.7 [99.2, 100.0] |

Mapping: predictions `descriptions`, usage `all`, adjectival `False`, gold levels `description` — accuracy: share of the one annotated description per article recognised; precision undefined

† GANDR was generated by Gemma 3 27B; Gemma-family results on it may be inflated (guide §8).


Strict recall by gold category:

| category | gold | pipeline (gemma-4-31b) | without the adjudicator | without the adjudicator and gazpne2 | LLM alone (with examples) |
|---|---:|---|---|---|---|
| between | 38 | 97.4 | 97.4 | 97.4 | 97.4 |
| offset | 327 | 99.7 | 99.7 | 99.7 | 99.7 |
| proximity | 33 | 87.9 | 87.9 | 87.9 | 87.9 |

## Planned comparisons

Difference A − B in the metric with a paired bootstrap interval (same article resamples). Test: McNemar on mention-level decisions (guide §5, after Gritta et al. 2020), Holm-corrected over the 104 comparisons of this run, α = 0.01. Units are the gold mentions and every mention either system predicted; a system is correct on a gold unit it finds and on a non-gold unit it does not predict, so b counts units only A gets right and c units only B gets right. McNemar weighs a missed and a spurious mention equally, F1 does not: the two can point in different directions, and both are reported.

| comparison (A vs B) | metric | A − B [95% CI] | McNemar b / c | favours | p | p (Holm) | significant |
|---|---|---|---|---|---|---|---|
| lgl, strict, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.5 [+0.3, +0.8] | 83 / 16 | A | 3.3e-11 | 2e-09 | yes |
| lgl, relaxed, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.2 [+0.1, +0.3] | 32 / 5 | A | 1.9e-05 | 0.00092 | yes |
| lgl, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.1 [-0.4, +0.2] | 65 / 86 | B | 0.1 | 1 | no |
| lgl, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.4 [-0.5, -0.2] | 4 / 50 | B | 9.1e-10 | 5.3e-08 | yes |
| lgl, strict, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | +1.4 [+0.7, +2.1] | 388 / 250 | A | 5.8e-08 | 3e-06 | yes |
| lgl, relaxed, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | +0.0 [-0.4, +0.4] | 110 / 109 | A | 1 | 1 | no |
| lgl, strict, pipeline (gemma-4-31b) vs stanza | f1 | +14.3 [+12.4, +16.3] | 2009 / 992 | A | 8.7e-77 | 8.6e-75 | yes |
| lgl, relaxed, pipeline (gemma-4-31b) vs stanza | f1 | +11.8 [+10.2, +13.4] | 1467 / 696 | A | 1.4e-61 | 1.4e-59 | yes |
| lgl, strict, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +10.7 [+8.8, +12.5] | 1818 / 1103 | A | 7.6e-40 | 7.1e-38 | yes |
| lgl, relaxed, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +9.4 [+7.8, +10.9] | 1275 / 778 | A | 6.9e-28 | 5.6e-26 | yes |
| lgl, strict, pipeline (gemma-4-31b) vs flair_conll | f1 | +7.7 [+6.0, +9.5] | 1384 / 936 | A | 1.7e-20 | 1.2e-18 | yes |
| lgl, relaxed, pipeline (gemma-4-31b) vs flair_conll | f1 | +8.7 [+7.2, +10.3] | 1185 / 707 | A | 5.6e-28 | 4.6e-26 | yes |
| lgl, strict, pipeline (gemma-4-31b) vs gazpne2 | f1 | +18.2 [+16.5, +19.9] | 2667 / 812 | A | 7.2e-217 | 7.5e-215 | yes |
| lgl, relaxed, pipeline (gemma-4-31b) vs gazpne2 | f1 | +9.4 [+8.1, +10.7] | 1282 / 431 | A | 1e-93 | 1e-91 | yes |
| geovirus, strict, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.1 [+0.0, +0.2] | 7 / 1 | A | 0.07 | 1 | no |
| geovirus, relaxed, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.1 [+0.0, +0.2] | 6 / 0 | A | 0.031 | 1 | no |
| geovirus, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.7 [-1.3, -0.2] | 14 / 48 | B | 2.8e-05 | 0.0013 | yes |
| geovirus, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.8 [-1.3, -0.4] | 4 / 42 | B | 4.9e-08 | 2.6e-06 | yes |
| geovirus, strict, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | +0.2 [-1.1, +1.4] | 90 / 86 | A | 0.82 | 1 | no |
| geovirus, relaxed, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | -1.2 [-2.1, -0.5] | 13 / 69 | B | 1.2e-09 | 7.1e-08 | yes |
| geovirus, strict, pipeline (gemma-4-31b) vs stanza | f1 | +8.1 [+6.3, +9.9] | 521 / 188 | A | 1.1e-35 | 9.6e-34 | yes |
| geovirus, relaxed, pipeline (gemma-4-31b) vs stanza | f1 | +1.5 [+0.4, +2.6] | 208 / 156 | A | 0.0075 | 0.27 | no |
| geovirus, strict, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +3.2 [+1.5, +4.8] | 337 / 211 | A | 9.3e-08 | 4.7e-06 | yes |
| geovirus, relaxed, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | -2.1 [-3.1, -1.1] | 79 / 176 | B | 1.8e-09 | 1e-07 | yes |
| geovirus, strict, pipeline (gemma-4-31b) vs flair_conll | f1 | -2.0 [-3.2, -0.8] | 134 / 226 | B | 1.6e-06 | 7.9e-05 | yes |
| geovirus, relaxed, pipeline (gemma-4-31b) vs flair_conll | f1 | -1.7 [-2.8, -0.6] | 121 / 197 | B | 2.6e-05 | 0.0012 | yes |
| geovirus, strict, pipeline (gemma-4-31b) vs gazpne2 | f1 | +14.1 [+12.3, +16.0] | 743 / 80 | A | 8.1e-118 | 8.3e-116 | yes |
| geovirus, relaxed, pipeline (gemma-4-31b) vs gazpne2 | f1 | +6.9 [+5.8, +8.1] | 416 / 72 | A | 2.3e-54 | 2.2e-52 | yes |
| trnews, strict, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.5 [+0.1, +1.0] | 17 / 3 | A | 0.0026 | 0.1 | no |
| trnews, relaxed, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.2 [+0.0, +0.5] | 6 / 0 | A | 0.031 | 1 | no |
| trnews, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | +0.1 [-0.4, +0.6] | 16 / 14 | A | 0.86 | 1 | no |
| trnews, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.3 [-0.6, -0.1] | 1 / 11 | B | 0.0063 | 0.25 | no |
| trnews, strict, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | +2.4 [+1.2, +3.6] | 96 / 33 | A | 4.8e-08 | 2.6e-06 | yes |
| trnews, relaxed, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | +0.2 [-0.2, +0.7] | 18 / 14 | A | 0.6 | 1 | no |
| trnews, strict, pipeline (gemma-4-31b) vs stanza | f1 | +15.4 [+11.9, +18.6] | 471 / 143 | A | 9.2e-40 | 8.4e-38 | yes |
| trnews, relaxed, pipeline (gemma-4-31b) vs stanza | f1 | +11.2 [+8.3, +14.0] | 339 / 119 | A | 1.4e-24 | 1.1e-22 | yes |
| trnews, strict, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +10.3 [+7.5, +12.9] | 373 / 155 | A | 3.6e-21 | 2.7e-19 | yes |
| trnews, relaxed, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +7.7 [+5.2, +10.0] | 271 / 127 | A | 7.6e-13 | 4.8e-11 | yes |
| trnews, strict, pipeline (gemma-4-31b) vs flair_conll | f1 | +8.4 [+5.7, +11.0] | 303 / 129 | A | 8.5e-17 | 6.1e-15 | yes |
| trnews, relaxed, pipeline (gemma-4-31b) vs flair_conll | f1 | +7.7 [+5.2, +10.1] | 258 / 106 | A | 2.5e-15 | 1.7e-13 | yes |
| trnews, strict, pipeline (gemma-4-31b) vs gazpne2 | f1 | +19.2 [+16.0, +22.6] | 590 / 122 | A | 1.4e-68 | 1.4e-66 | yes |
| trnews, relaxed, pipeline (gemma-4-31b) vs gazpne2 | f1 | +11.3 [+8.3, +14.4] | 344 / 75 | A | 3.6e-39 | 3.3e-37 | yes |
| geowebnews, strict, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.4 [+0.0, +0.9] | 4 / 0 | A | 0.12 | 1 | no |
| geowebnews, relaxed, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.2 [+0.0, +0.5] | 3 / 1 | A | 0.62 | 1 | no |
| geowebnews, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -1.2 [-3.4, +0.6] | 4 / 17 | B | 0.0072 | 0.27 | no |
| geowebnews, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -1.3 [-3.3, -0.1] | 0 / 13 | B | 0.00024 | 0.011 | no |
| geowebnews, strict, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | +3.4 [-1.2, +7.1] | 50 / 20 | A | 0.00053 | 0.022 | no |
| geowebnews, relaxed, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | -0.1 [-3.8, +2.6] | 17 / 19 | B | 0.87 | 1 | no |
| geowebnews, strict, pipeline (gemma-4-31b) vs stanza | f1 | +21.2 [+16.1, +26.7] | 193 / 31 | A | 5.5e-27 | 4.4e-25 | yes |
| geowebnews, relaxed, pipeline (gemma-4-31b) vs stanza | f1 | +16.5 [+11.7, +21.9] | 145 / 29 | A | 2.8e-18 | 2e-16 | yes |
| geowebnews, strict, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +14.5 [+9.5, +19.6] | 156 / 48 | A | 6.8e-14 | 4.4e-12 | yes |
| geowebnews, relaxed, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +12.3 [+6.9, +17.8] | 124 / 43 | A | 6e-10 | 3.5e-08 | yes |
| geowebnews, strict, pipeline (gemma-4-31b) vs flair_conll | f1 | +11.9 [+5.9, +18.6] | 125 / 38 | A | 1.6e-11 | 1e-09 | yes |
| geowebnews, relaxed, pipeline (gemma-4-31b) vs flair_conll | f1 | +14.0 [+8.1, +20.6] | 127 / 28 | A | 3.5e-15 | 2.3e-13 | yes |
| geowebnews, strict, pipeline (gemma-4-31b) vs gazpne2 | f1 | +23.6 [+19.0, +28.0] | 233 / 26 | A | 1.6e-37 | 1.5e-35 | yes |
| geowebnews, relaxed, pipeline (gemma-4-31b) vs gazpne2 | f1 | +17.3 [+12.5, +22.3] | 173 / 23 | A | 1.9e-26 | 1.5e-24 | yes |
| humset467, strict, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.1 [-0.1, +0.2] | 112 / 96 | A | 0.3 | 1 | no |
| humset467, relaxed, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.0 [-0.1, +0.1] | 47 / 59 | B | 0.29 | 1 | no |
| humset467, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.7 [-1.0, -0.5] | 185 / 376 | B | 1e-15 | 7.2e-14 | yes |
| humset467, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.2 [-0.3, -0.2] | 11 / 72 | B | 4.5e-11 | 2.7e-09 | yes |
| humset467, strict, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | -0.1 [-0.4, +0.3] | 537 / 583 | B | 0.18 | 1 | no |
| humset467, relaxed, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | +0.5 [+0.3, +0.7] | 242 / 198 | A | 0.04 | 1 | no |
| humset467, strict, pipeline (gemma-4-31b) vs stanza | f1 | +4.0 [+2.6, +5.3] | 3056 / 2603 | A | 1.9e-09 | 1e-07 | yes |
| humset467, relaxed, pipeline (gemma-4-31b) vs stanza | f1 | +1.3 [+0.4, +2.2] | 1051 / 1142 | B | 0.055 | 1 | no |
| humset467, strict, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +3.5 [+2.3, +4.8] | 3151 / 2373 | A | 1.4e-25 | 1.1e-23 | yes |
| humset467, relaxed, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +0.2 [-0.5, +0.8] | 819 / 934 | B | 0.0065 | 0.25 | no |
| humset467, strict, pipeline (gemma-4-31b) vs flair_conll | f1 | +6.4 [+5.1, +7.7] | 3184 / 1846 | A | 2.9e-79 | 2.9e-77 | yes |
| humset467, relaxed, pipeline (gemma-4-31b) vs flair_conll | f1 | +0.7 [-0.1, +1.6] | 813 / 887 | B | 0.077 | 1 | no |
| humset467, strict, pipeline (gemma-4-31b) vs gazpne2 | f1 | +8.1 [+6.7, +9.4] | 4241 / 2470 | A | 1.6e-103 | 1.6e-101 | yes |
| humset467, relaxed, pipeline (gemma-4-31b) vs gazpne2 | f1 | +6.5 [+5.5, +7.6] | 2479 / 1421 | A | 2.9e-64 | 2.8e-62 | yes |
| harvey2017, strict, pipeline (gemma-4-31b) vs without the adjudicator | f1 | -0.1 [-0.9, +0.6] | 3 / 4 | B | 1 | 1 | no |
| harvey2017, relaxed, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.1 [-0.4, +0.7] | 3 / 1 | A | 0.62 | 1 | no |
| harvey2017, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | +0.9 [-0.8, +2.7] | 16 / 10 | A | 0.33 | 1 | no |
| harvey2017, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.2 [-0.8, +0.4] | 2 / 3 | B | 1 | 1 | no |
| harvey2017, strict, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | -0.7 [-2.4, +0.8] | 10 / 16 | B | 0.33 | 1 | no |
| harvey2017, relaxed, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | -0.5 [-1.3, +0.4] | 4 / 6 | B | 0.75 | 1 | no |
| harvey2017, strict, pipeline (gemma-4-31b) vs stanza | f1 | +26.1 [+20.5, +32.1] | 221 / 62 | A | 5.9e-21 | 4.4e-19 | yes |
| harvey2017, relaxed, pipeline (gemma-4-31b) vs stanza | f1 | +9.3 [+5.8, +12.9] | 81 / 44 | A | 0.0013 | 0.053 | no |
| harvey2017, strict, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +30.4 [+24.5, +36.4] | 298 / 60 | A | 5.4e-36 | 4.8e-34 | yes |
| harvey2017, relaxed, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +11.7 [+8.3, +15.1] | 63 / 39 | A | 0.023 | 0.8 | no |
| harvey2017, strict, pipeline (gemma-4-31b) vs flair_conll | f1 | +29.7 [+23.7, +35.7] | 298 / 60 | A | 5.4e-36 | 4.8e-34 | yes |
| harvey2017, relaxed, pipeline (gemma-4-31b) vs flair_conll | f1 | +10.8 [+7.5, +14.2] | 48 / 36 | A | 0.23 | 1 | no |
| harvey2017, strict, pipeline (gemma-4-31b) vs gazpne2 | f1 | +24.0 [+18.6, +29.5] | 237 / 54 | A | 1.4e-26 | 1.1e-24 | yes |
| harvey2017, relaxed, pipeline (gemma-4-31b) vs gazpne2 | f1 | +8.0 [+4.9, +11.2] | 52 / 38 | A | 0.17 | 1 | no |
| fgloctweet, strict, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.5 [+0.2, +1.0] | 15 / 1 | A | 0.00052 | 0.022 | no |
| fgloctweet, relaxed, pipeline (gemma-4-31b) vs without the adjudicator | f1 | +0.1 [-0.1, +0.4] | 7 / 2 | A | 0.18 | 1 | no |
| fgloctweet, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | +1.4 [+0.4, +2.5] | 49 / 17 | A | 0.00014 | 0.0061 | yes |
| fgloctweet, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.1 [-0.4, +0.3] | 6 / 10 | B | 0.45 | 1 | no |
| fgloctweet, strict, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | +2.4 [+1.1, +3.7] | 84 / 28 | A | 2e-07 | 1e-05 | yes |
| fgloctweet, relaxed, pipeline (gemma-4-31b) vs LLM alone (with examples) | f1 | -0.1 [-0.6, +0.4] | 15 / 19 | B | 0.61 | 1 | no |
| fgloctweet, strict, pipeline (gemma-4-31b) vs stanza | f1 | +23.0 [+20.0, +25.9] | 528 / 145 | A | 4.5e-49 | 4.2e-47 | yes |
| fgloctweet, relaxed, pipeline (gemma-4-31b) vs stanza | f1 | +17.3 [+14.9, +19.8] | 388 / 132 | A | 5e-29 | 4.2e-27 | yes |
| fgloctweet, strict, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +14.7 [+12.1, +17.3] | 429 / 154 | A | 7.6e-30 | 6.5e-28 | yes |
| fgloctweet, relaxed, pipeline (gemma-4-31b) vs flair_ontonotes | f1 | +8.8 [+7.0, +10.8] | 254 / 107 | A | 1.5e-14 | 1e-12 | yes |
| fgloctweet, strict, pipeline (gemma-4-31b) vs flair_conll | f1 | +13.1 [+10.5, +15.5] | 408 / 149 | A | 8.1e-28 | 6.6e-26 | yes |
| fgloctweet, relaxed, pipeline (gemma-4-31b) vs flair_conll | f1 | +8.1 [+6.3, +9.9] | 244 / 98 | A | 4.5e-15 | 3e-13 | yes |
| fgloctweet, strict, pipeline (gemma-4-31b) vs gazpne2 | f1 | +13.7 [+11.2, +16.2] | 434 / 156 | A | 4e-30 | 3.4e-28 | yes |
| fgloctweet, relaxed, pipeline (gemma-4-31b) vs gazpne2 | f1 | +8.0 [+6.4, +9.7] | 241 / 89 | A | 9.4e-17 | 6.6e-15 | yes |
| gandr, strict, pipeline (gemma-4-31b) vs without the adjudicator | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, relaxed, pipeline (gemma-4-31b) vs without the adjudicator | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, strict, without the adjudicator vs without the adjudicator and gazpne2 | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, strict, pipeline (gemma-4-31b) vs LLM alone (with examples) | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, relaxed, pipeline (gemma-4-31b) vs LLM alone (with examples) | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
