# Location reference recognition — test scores

Written 2026-12-21 11:25 UTC · configuration sha256 `1391f155be11` · recog-v1.1 · git `9d1eed2c62e6`

Micro-averaged over mentions; 95% intervals by bootstrap over articles (10000 resamples). Strict = identical span; relaxed = any overlap, one-to-one. Each dataset is scored under its own place definition (mapping below each table).

## Overview

Every dataset has its own definition of a place, so only systems are compared, never datasets, and scores of different datasets are not averaged.

### Place names in news articles: strict F1

| system | lgl | geovirus | trnews | geowebnews |
|---|---|---|---|---|
| pipeline (gemma-4-31b) | 82.0 | 92.6 | 91.0 | 90.9 |
| pipeline (qwen3.8-27b) | 82.2 | 90.4 | 90.4 | 91.7 |
| pipeline (gemma-4-26b-a4b) | 81.8 | 92.1 | 90.1 | 88.7 |
| pipeline (gemma-4-e4b) | 75.2 | 89.4 | 84.8 | 82.6 |

### Location references in reports and tweets: strict F1

| system | humset467 | harvey2017 | fgloctweet |
|---|---|---|---|
| pipeline (gemma-4-31b) | 49.9 | 83.9 | 83.6 |
| pipeline (qwen3.8-27b) | 47.4 | 82.6 | 81.1 |
| pipeline (gemma-4-26b-a4b) | 49.1 | 83.6 | 82.2 |
| pipeline (gemma-4-e4b) | 49.5 | 68.6 | 74.4 |

### Location descriptions, one annotated per article: share found exactly

| system | gandr |
|---|---|
| pipeline (gemma-4-31b) | 98.5 |
| pipeline (qwen3.8-27b) | 93.0 |
| pipeline (gemma-4-26b-a4b) | 96.2 |
| pipeline (gemma-4-e4b) | 65.3 |

## lgl (test, 588 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 75.4 [73.2, 77.5] | 89.8 [88.6, 91.0] | 82.0 [80.3, 83.6] | 82.6 [80.7, 84.5] | 98.4 [98.0, 98.9] | 89.8 [88.6, 91.0] |
| pipeline (qwen3.8-27b) | 75.9 [73.7, 78.0] | 89.6 [88.2, 90.9] | 82.2 [80.6, 83.7] | 82.0 [80.0, 83.9] | 96.8 [95.6, 97.7] | 88.8 [87.5, 89.9] |
| pipeline (gemma-4-26b-a4b) | 76.5 [74.3, 78.6] | 88.0 [86.7, 89.2] | 81.8 [80.2, 83.4] | 83.4 [81.5, 85.3] | 96.0 [95.2, 96.8] | 89.3 [88.1, 90.4] |
| pipeline (gemma-4-e4b) | 70.2 [67.9, 72.5] | 80.9 [79.2, 82.5] | 75.2 [73.4, 76.9] | 80.8 [78.8, 82.8] | 93.1 [91.8, 94.2] | 86.5 [85.2, 87.8] |

Mapping: predictions `toponyms`, usage `all`, adjectival `True`, gold levels `toponym`. Source: Gritta et al. 2020, §2.1: LGL has some adjectival forms and demonyms as ordinary toponyms and does not distinguish usage; guide §4.


## geovirus (test, 229 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 90.3 [88.0, 92.4] | 95.1 [93.8, 96.2] | 92.6 [91.2, 94.0] | 91.5 [89.3, 93.5] | 96.4 [95.2, 97.4] | 93.9 [92.6, 95.0] |
| pipeline (qwen3.8-27b) | 90.1 [87.8, 92.3] | 90.6 [88.7, 92.3] | 90.4 [88.7, 92.0] | 91.8 [89.6, 93.7] | 92.3 [90.6, 93.8] | 92.0 [90.6, 93.4] |
| pipeline (gemma-4-26b-a4b) | 90.1 [87.9, 92.2] | 94.2 [92.7, 95.5] | 92.1 [90.6, 93.6] | 91.9 [89.8, 93.8] | 96.1 [94.8, 97.2] | 94.0 [92.7, 95.1] |
| pipeline (gemma-4-e4b) | 89.1 [86.8, 91.2] | 89.7 [87.5, 91.7] | 89.4 [87.5, 91.2] | 91.5 [89.6, 93.3] | 92.2 [90.2, 93.9] | 91.8 [90.4, 93.2] |

Mapping: predictions `toponyms`, usage `all`, adjectival `False`, gold levels `toponym`. Source: Gritta et al. 2018, §4.3: buildings, POIs, street names and rivers are not annotated (rivers stay: our category holds other natural features too); Gritta et al. 2020, §4.6: no adjectival toponyms.


## trnews (test, 118 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 87.1 [84.3, 89.5] | 95.1 [93.5, 96.6] | 91.0 [89.0, 92.7] | 90.6 [88.1, 92.6] | 98.9 [98.3, 99.5] | 94.6 [93.2, 95.7] |
| pipeline (qwen3.8-27b) | 87.2 [84.4, 89.6] | 93.9 [92.0, 95.6] | 90.4 [88.3, 92.3] | 90.7 [88.2, 92.8] | 97.7 [96.5, 98.8] | 94.1 [92.6, 95.4] |
| pipeline (gemma-4-26b-a4b) | 87.8 [85.1, 90.1] | 92.6 [90.3, 94.5] | 90.1 [88.0, 92.0] | 91.8 [89.6, 93.6] | 96.7 [95.3, 98.0] | 94.2 [93.0, 95.2] |
| pipeline (gemma-4-e4b) | 83.1 [79.7, 86.1] | 86.6 [83.3, 89.7] | 84.8 [82.1, 87.4] | 89.4 [86.6, 92.0] | 93.2 [90.7, 95.5] | 91.3 [89.4, 93.0] |

Mapping: predictions `toponyms`, usage `all`, adjectival `True`, gold levels `toponym`. Source: Gritta et al. 2020, §2.1: adjectival toponyms, facilities and place names inside other names are annotated, and usage is not distinguished; demonyms and languages are not, but our output has one flag for all of them.


## geowebnews (test, 40 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 90.2 [84.4, 95.3] | 91.5 [87.4, 94.7] | 90.9 [86.5, 94.5] | 93.5 [87.9, 98.2] | 94.8 [91.7, 97.4] | 94.2 [90.4, 97.1] |
| pipeline (qwen3.8-27b) | 89.9 [84.1, 95.1] | 93.6 [90.4, 96.4] | 91.7 [87.7, 95.1] | 93.3 [87.9, 97.8] | 97.1 [95.5, 98.6] | 95.2 [92.3, 97.5] |
| pipeline (gemma-4-26b-a4b) | 89.9 [83.7, 95.1] | 87.6 [82.4, 91.4] | 88.7 [84.2, 92.4] | 93.4 [87.8, 98.2] | 91.1 [86.2, 94.9] | 92.3 [88.4, 95.3] |
| pipeline (gemma-4-e4b) | 86.1 [78.8, 92.5] | 79.4 [73.1, 85.9] | 82.6 [77.3, 87.7] | 91.1 [84.9, 96.5] | 83.9 [78.1, 90.0] | 87.3 [83.3, 91.4] |

Mapping: predictions `toponyms`, usage `all`, adjectival `True`, gold levels `toponym`. Source: GWN type → literal/associative mapping after Gritta et al. 2020 (GWN_TYPES).

- usage, pipeline (gemma-4-31b): accuracy 85.4, macro-F1 84.7, κ 0.70 on 444 matched toponyms
- usage, pipeline (qwen3.8-27b): accuracy 85.9, macro-F1 85.6, κ 0.71 on 454 matched toponyms
- usage, pipeline (gemma-4-26b-a4b): accuracy 80.0, macro-F1 77.8, κ 0.56 on 425 matched toponyms
- usage, pipeline (gemma-4-e4b): accuracy 72.5, macro-F1 63.5, κ 0.33 on 385 matched toponyms

Strict recall by gold category:

| category | gold | pipeline (gemma-4-31b) | pipeline (qwen3.8-27b) | pipeline (gemma-4-26b-a4b) | pipeline (gemma-4-e4b) |
|---|---:|---|---|---|---|
| Coercion | 34 | 70.6 | 67.6 | 67.6 | 73.5 |
| Demonym | 16 | 81.2 | 87.5 | 68.8 | 68.8 |
| Embedded_Literal | 1 | 100.0 | 100.0 | 0.0 | 0.0 |
| Embedded_Non_Lit | 61 | 60.7 | 73.8 | 52.5 | 42.6 |
| Homonym | 4 | 100.0 | 100.0 | 100.0 | 100.0 |
| Language | 1 | 0.0 | 0.0 | 0.0 | 0.0 |
| Literal | 160 | 100.0 | 100.0 | 99.4 | 96.9 |
| Literal_Modifier | 30 | 100.0 | 100.0 | 96.7 | 76.7 |
| Metonymic | 47 | 100.0 | 100.0 | 100.0 | 100.0 |
| Mixed | 41 | 97.6 | 100.0 | 97.6 | 90.2 |
| Non_Literal_Modifier | 90 | 97.8 | 98.9 | 88.9 | 63.3 |

## humset467 (test, 467 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 41.0 [39.1, 42.8] | 63.9 [62.2, 65.7] | 49.9 [48.1, 51.8] | 61.4 [59.6, 63.1] | 95.8 [94.8, 96.6] | 74.8 [73.5, 76.1] |
| pipeline (qwen3.8-27b) | 38.9 [36.9, 41.0] | 60.7 [58.6, 62.8] | 47.4 [45.4, 49.5] | 61.7 [60.1, 63.5] | 96.2 [95.5, 96.9] | 75.2 [73.9, 76.5] |
| pipeline (gemma-4-26b-a4b) | 39.7 [37.9, 41.6] | 64.1 [62.3, 66.0] | 49.1 [47.2, 50.9] | 60.2 [58.5, 61.9] | 97.1 [96.6, 97.6] | 74.3 [73.0, 75.6] |
| pipeline (gemma-4-e4b) | 39.7 [37.9, 41.5] | 65.7 [63.9, 67.5] | 49.5 [47.7, 51.3] | 59.3 [57.6, 60.9] | 98.1 [97.5, 98.6] | 73.9 [72.6, 75.1] |

Mapping: predictions `outermost`, usage `literal`, adjectival `False`, gold levels `reference`. Source: HumSet-467 spans include modifiers and lists ('central Mali'); scored against outermost literal references.

- usage, pipeline (gemma-4-31b): accuracy 100.0, macro-F1 100.0, κ nan on 4573 matched toponyms
- usage, pipeline (qwen3.8-27b): accuracy 100.0, macro-F1 100.0, κ nan on 4469 matched toponyms
- usage, pipeline (gemma-4-26b-a4b): accuracy 100.0, macro-F1 100.0, κ nan on 4638 matched toponyms
- usage, pipeline (gemma-4-e4b): accuracy 100.0, macro-F1 100.0, κ nan on 4912 matched toponyms

## harvey2017 (test, 200 articles) — **provisional split**

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 78.1 [73.7, 82.4] | 90.6 [86.8, 93.9] | 83.9 [80.1, 87.4] | 84.2 [80.7, 87.8] | 97.7 [95.9, 99.2] | 90.5 [88.1, 92.7] |
| pipeline (qwen3.8-27b) | 78.3 [73.3, 82.8] | 87.4 [83.5, 91.2] | 82.6 [78.4, 86.3] | 86.2 [82.3, 89.7] | 96.3 [94.1, 98.2] | 91.0 [88.6, 93.1] |
| pipeline (gemma-4-26b-a4b) | 78.4 [73.9, 82.8] | 89.4 [86.1, 92.6] | 83.6 [79.8, 87.1] | 85.2 [81.6, 88.7] | 97.1 [95.4, 98.8] | 90.8 [88.5, 92.9] |
| pipeline (gemma-4-e4b) | 64.4 [58.5, 70.3] | 73.4 [68.1, 78.6] | 68.6 [63.4, 73.7] | 77.2 [72.5, 81.8] | 88.0 [84.4, 91.4] | 82.2 [79.1, 85.3] |
| pipeline (gemma-4-31b) [unmapped: outermost] | 52.5 [46.7, 58.4] | 73.7 [68.6, 78.5] | 61.4 [55.8, 66.8] | 69.0 [64.4, 73.7] | 96.9 [94.7, 98.8] | 80.6 [77.3, 83.8] |
| pipeline (qwen3.8-27b) [unmapped: outermost] | 53.5 [47.3, 59.8] | 71.7 [66.2, 76.8] | 61.3 [55.4, 67.0] | 71.0 [66.3, 75.7] | 95.1 [92.6, 97.4] | 81.3 [78.0, 84.4] |
| pipeline (gemma-4-26b-a4b) [unmapped: outermost] | 52.7 [46.9, 58.8] | 72.0 [66.9, 76.8] | 60.9 [55.3, 66.3] | 70.5 [65.9, 75.1] | 96.3 [94.3, 98.1] | 81.4 [78.2, 84.6] |
| pipeline (gemma-4-e4b) [unmapped: outermost] | 49.9 [43.8, 56.1] | 65.1 [59.3, 70.5] | 56.5 [50.7, 62.1] | 67.6 [62.8, 72.6] | 88.3 [84.7, 91.7] | 76.6 [73.0, 80.0] |

Mapping: predictions `units`, usage `all`, adjectival `False`, gold levels `toponym, description`. Source: Hu et al. 2023, Table 1 (LOCREF.md decision 29): an address is one unit with its city, state and postal code (C1); intersections (C5), multiple areas (C10) and road segments (C11) are kept whole; everything else is a name without 'near', 'downtown' or 'area'. Final full stops are annotated inconsistently and do not count.

Rows marked [unmapped: outermost] score the same output without the unit mapping, to show its effect.


Strict recall by gold category:

| category | gold | pipeline (gemma-4-31b) | pipeline (qwen3.8-27b) | pipeline (gemma-4-26b-a4b) | pipeline (gemma-4-e4b) |
|---|---:|---|---|---|---|
| address | 62 | 90.3 | 90.3 | 91.9 | 62.9 |
| admin_unit | 132 | 94.7 | 92.4 | 90.9 | 81.1 |
| highway_exit | 1 | 0.0 | 0.0 | 100.0 | 0.0 |
| intersection | 15 | 53.3 | 33.3 | 40.0 | 6.7 |
| natural_feature | 15 | 93.3 | 93.3 | 100.0 | 80.0 |
| poi | 59 | 94.9 | 86.4 | 91.5 | 81.4 |
| road_segment | 1 | 100.0 | 0.0 | 0.0 | 0.0 |
| traffic_way | 65 | 87.7 | 89.2 | 92.3 | 76.9 |

## fgloctweet (test, 1868 articles) — **provisional split**

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| pipeline (gemma-4-31b) | 83.0 [80.7, 85.3] | 84.2 [81.8, 86.4] | 83.6 [81.5, 85.6] | 91.9 [90.1, 93.5] | 93.1 [91.6, 94.5] | 92.5 [91.3, 93.6] |
| pipeline (qwen3.8-27b) | 81.8 [79.3, 84.3] | 80.3 [77.9, 82.7] | 81.1 [78.8, 83.2] | 92.3 [90.5, 93.9] | 90.6 [88.8, 92.4] | 91.5 [90.1, 92.7] |
| pipeline (gemma-4-26b-a4b) | 83.2 [80.8, 85.5] | 81.2 [78.7, 83.6] | 82.2 [79.9, 84.3] | 92.3 [90.6, 93.9] | 90.1 [88.3, 91.8] | 91.2 [89.9, 92.4] |
| pipeline (gemma-4-e4b) | 80.4 [77.6, 83.2] | 69.3 [66.2, 72.4] | 74.4 [71.7, 77.1] | 92.1 [90.1, 94.0] | 79.3 [76.8, 81.9] | 85.2 [83.4, 87.0] |
| pipeline (gemma-4-31b) [unmapped: outermost] | 79.7 [77.2, 82.1] | 78.0 [75.0, 80.9] | 78.8 [76.4, 81.2] | 91.9 [90.2, 93.6] | 90.0 [87.9, 92.0] | 91.0 [89.5, 92.3] |
| pipeline (qwen3.8-27b) [unmapped: outermost] | 78.8 [76.1, 81.5] | 72.0 [68.2, 75.7] | 75.3 [72.2, 78.2] | 91.9 [90.0, 93.6] | 83.9 [80.7, 87.0] | 87.7 [85.7, 89.6] |
| pipeline (gemma-4-26b-a4b) [unmapped: outermost] | 80.3 [77.7, 82.9] | 76.1 [72.8, 79.2] | 78.1 [75.4, 80.8] | 92.3 [90.6, 93.9] | 87.4 [85.0, 89.7] | 89.8 [88.2, 91.2] |
| pipeline (gemma-4-e4b) [unmapped: outermost] | 79.3 [76.4, 82.2] | 67.3 [64.0, 70.7] | 72.8 [69.9, 75.7] | 92.1 [90.1, 94.0] | 78.1 [75.5, 80.8] | 84.5 [82.6, 86.4] |

Mapping: predictions `units`, usage `all`, adjectival `False`, gold levels `reference`. Source: FGLOCTweet's unit (Fernández-Martínez 2022, §3 and Fig. 1): one proper-noun reference with an optional distance, direction, movement or time marker ('16 KM ESE of Shimoda', 'south of Madrid'); lists, hierarchies and intersections are separate references (Table 1: '48 St' and '32 Ave NE'). So offset and direction descriptions are kept whole and every other description is scored through its toponyms, except a path or part-of description with one name and a marker inside FGLOCTweet's spans ('southbound I-91'). Gold is LORE output revised by hand, no agreement reported.

Rows marked [unmapped: outermost] score the same output without the unit mapping, to show its effect.


## gandr (test, 400 articles) — **provisional split**

| system | strict accuracy | relaxed accuracy |
|---|---|---|
| pipeline (gemma-4-31b) † | 98.5 [97.2, 99.5] | 99.7 [99.2, 100.0] |
| pipeline (qwen3.8-27b) | 93.0 [90.2, 95.4] | 98.5 [97.2, 99.5] |
| pipeline (gemma-4-26b-a4b) † | 96.2 [94.2, 98.0] | 99.7 [99.2, 100.0] |
| pipeline (gemma-4-e4b) † | 65.3 [60.6, 69.8] | 75.9 [71.7, 79.9] |

Mapping: predictions `descriptions`, usage `all`, adjectival `False`, gold levels `description` — accuracy: share of the one annotated description per article recognised; precision undefined

† GANDR was generated by Gemma 3 27B; Gemma-family results on it may be inflated (guide §8).


Strict recall by gold category:

| category | gold | pipeline (gemma-4-31b) | pipeline (qwen3.8-27b) | pipeline (gemma-4-26b-a4b) | pipeline (gemma-4-e4b) |
|---|---:|---|---|---|---|
| between | 38 | 97.4 | 89.5 | 100.0 | 0.0 |
| offset | 327 | 99.7 | 95.7 | 97.9 | 79.5 |
| proximity | 33 | 87.9 | 69.7 | 75.8 | 0.0 |

## Planned comparisons

Difference A − B in the metric with a paired bootstrap interval (same article resamples). Test: McNemar on mention-level decisions (guide §5, after Gritta et al. 2020), Holm-corrected over the 48 comparisons of this run, α = 0.01. Units are the gold mentions and every mention either system predicted; a system is correct on a gold unit it finds and on a non-gold unit it does not predict, so b counts units only A gets right and c units only B gets right. McNemar weighs a missed and a spurious mention equally, F1 does not: the two can point in different directions, and both are reported.

| comparison (A vs B) | metric | A − B [95% CI] | McNemar b / c | favours | p | p (Holm) | significant |
|---|---|---|---|---|---|---|---|
| lgl, strict, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | -0.2 [-1.1, +0.6] | 347 / 382 | B | 0.21 | 1 | no |
| lgl, relaxed, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | +1.1 [+0.5, +1.8] | 245 / 154 | A | 6.6e-06 | 0.00018 | yes |
| lgl, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +0.1 [-0.7, +0.9] | 340 / 362 | B | 0.43 | 1 | no |
| lgl, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +0.6 [-0.0, +1.1] | 251 / 248 | A | 0.93 | 1 | no |
| lgl, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +6.8 [+5.7, +7.9] | 1126 / 422 | A | 2.1e-71 | 1e-69 | yes |
| lgl, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +3.3 [+2.5, +4.2] | 606 / 269 | A | 6.7e-30 | 3.1e-28 | yes |
| geovirus, strict, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | +2.2 [+1.3, +3.3] | 167 / 77 | A | 1.2e-08 | 3.8e-07 | yes |
| geovirus, relaxed, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | +1.8 [+1.1, +2.7] | 131 / 57 | A | 1e-07 | 3e-06 | yes |
| geovirus, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +0.5 [-0.2, +1.3] | 95 / 74 | A | 0.12 | 1 | no |
| geovirus, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | -0.1 [-0.8, +0.6] | 67 / 71 | B | 0.8 | 1 | no |
| geovirus, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +3.2 [+1.9, +4.6] | 214 / 82 | A | 2.7e-14 | 9.6e-13 | yes |
| geovirus, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +2.0 [+0.9, +3.2] | 160 / 78 | A | 1.5e-07 | 4.4e-06 | yes |
| trnews, strict, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | +0.5 [-0.5, +1.6] | 63 / 50 | A | 0.26 | 1 | no |
| trnews, relaxed, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | +0.5 [-0.2, +1.2] | 37 / 28 | A | 0.32 | 1 | no |
| trnews, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +0.8 [-0.4, +2.1] | 76 / 58 | A | 0.14 | 1 | no |
| trnews, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +0.4 [-0.5, +1.2] | 41 / 36 | A | 0.65 | 1 | no |
| trnews, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +6.1 [+4.2, +8.3] | 217 / 58 | A | 1.6e-21 | 7.1e-20 | yes |
| trnews, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +3.3 [+1.9, +4.8] | 123 / 38 | A | 3.6e-11 | 1.2e-09 | yes |
| geowebnews, strict, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | -0.8 [-2.4, +0.5] | 14 / 21 | B | 0.31 | 1 | no |
| geowebnews, relaxed, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | -1.0 [-2.4, +0.2] | 10 / 16 | B | 0.33 | 1 | no |
| geowebnews, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +2.2 [-0.4, +5.2] | 35 / 16 | A | 0.012 | 0.26 | no |
| geowebnews, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +1.9 [-0.3, +4.6] | 28 / 9 | A | 0.0031 | 0.071 | no |
| geowebnews, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +8.3 [+4.1, +12.5] | 101 / 28 | A | 2.3e-10 | 7.6e-09 | yes |
| geowebnews, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +6.8 [+3.5, +10.3] | 74 / 17 | A | 4.3e-09 | 1.4e-07 | yes |
| humset467, strict, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | +2.5 [+1.5, +3.5] | 1903 / 1418 | A | 4.5e-17 | 1.9e-15 | yes |
| humset467, relaxed, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | -0.4 [-1.0, +0.2] | 484 / 652 | B | 7.2e-07 | 2e-05 | yes |
| humset467, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +0.9 [+0.1, +1.6] | 1492 / 1111 | A | 9.5e-14 | 3.3e-12 | yes |
| humset467, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +0.5 [-0.2, +1.1] | 676 / 421 | A | 1.7e-14 | 6.6e-13 | yes |
| humset467, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +0.4 [-0.4, +1.3] | 1983 / 1528 | A | 1.8e-14 | 6.8e-13 | yes |
| humset467, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +0.9 [+0.2, +1.6] | 910 / 609 | A | 1.4e-14 | 5.4e-13 | yes |
| harvey2017, strict, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | +1.3 [-1.8, +4.4] | 46 / 39 | A | 0.52 | 1 | no |
| harvey2017, relaxed, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | -0.5 [-2.2, +1.3] | 12 / 24 | B | 0.067 | 1 | no |
| harvey2017, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +0.3 [-2.8, +3.4] | 36 / 35 | A | 1 | 1 | no |
| harvey2017, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | -0.3 [-2.0, +1.4] | 12 / 19 | B | 0.28 | 1 | no |
| harvey2017, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +15.2 [+10.4, +20.3] | 150 / 37 | A | 2.6e-16 | 1.1e-14 | yes |
| harvey2017, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +8.2 [+5.4, +11.1] | 54 / 21 | A | 0.00022 | 0.0055 | yes |
| fgloctweet, strict, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | +2.5 [+0.9, +4.3] | 148 / 95 | A | 0.00085 | 0.02 | no |
| fgloctweet, relaxed, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | f1 | +1.0 [+0.1, +2.0] | 69 / 53 | A | 0.17 | 1 | no |
| fgloctweet, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +1.4 [-0.2, +3.1] | 137 / 111 | A | 0.11 | 1 | no |
| fgloctweet, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | f1 | +1.3 [+0.2, +2.3] | 83 / 69 | A | 0.29 | 1 | no |
| fgloctweet, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +9.2 [+6.9, +11.4] | 300 / 129 | A | 2.3e-16 | 9.5e-15 | yes |
| fgloctweet, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | f1 | +7.2 [+5.7, +8.8] | 197 / 69 | A | 6.9e-15 | 2.7e-13 | yes |
| gandr, strict, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | recall | +5.5 [+3.0, +8.1] | 25 / 3 | A | 7.2e-05 | 0.0019 | yes |
| gandr, relaxed, pipeline (gemma-4-31b) vs pipeline (qwen3.8-27b) | recall | +1.3 [+0.0, +2.5] | 6 / 1 | A | 0.12 | 1 | no |
| gandr, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | recall | +2.3 [+0.5, +4.3] | 12 / 3 | A | 0.035 | 0.74 | no |
| gandr, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-26b-a4b) | recall | +0.0 [-0.8, +0.8] | 1 / 1 | – | 1 | 1 | no |
| gandr, strict, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | recall | +33.2 [+28.6, +37.9] | 133 / 1 | A | 1.1e-29 | 5e-28 | yes |
| gandr, relaxed, pipeline (gemma-4-31b) vs pipeline (gemma-4-e4b) | recall | +23.9 [+19.7, +28.1] | 96 / 1 | A | 1.4e-21 | 6.2e-20 | yes |
