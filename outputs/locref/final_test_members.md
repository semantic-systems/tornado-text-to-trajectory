# Location reference recognition — test scores

Written 2026-12-21 11:26 UTC · configuration sha256 `1391f155be11` · recog-v1.1 · git `9d1eed2c62e6`

Micro-averaged over mentions; 95% intervals by bootstrap over articles (10000 resamples). Strict = identical span; relaxed = any overlap, one-to-one. Each dataset is scored under its own place definition (mapping below each table).

## Overview

Every dataset has its own definition of a place, so only systems are compared, never datasets, and scores of different datasets are not averaged.

### Place names in news articles: strict F1

| system | lgl | geovirus | trnews | geowebnews |
|---|---|---|---|---|
| without the adjudicator | 81.4 | 92.5 | 90.5 | 90.5 |
| without the adjudicator and stanza | 81.7 | 93.2 | 90.8 | 89.7 |
| without the adjudicator and flair_conll | 81.1 | 92.2 | 90.0 | 88.2 |
| without the adjudicator and gazpne2 | 81.5 | 93.2 | 90.4 | 91.7 |

### Location references in reports and tweets: strict F1

| system | humset467 | harvey2017 | fgloctweet |
|---|---|---|---|
| without the adjudicator | 49.9 | 84.0 | 83.1 |
| without the adjudicator and stanza | 50.6 | 84.0 | 82.1 |
| without the adjudicator and flair_conll | 50.7 | 84.6 | 81.2 |
| without the adjudicator and gazpne2 | 50.6 | 83.0 | 81.6 |

### Location descriptions, one annotated per article: share found exactly

| system | gandr |
|---|---|
| without the adjudicator | 98.5 |
| without the adjudicator and stanza | 98.5 |
| without the adjudicator and flair_conll | 98.5 |
| without the adjudicator and gazpne2 | 98.5 |

## lgl (test, 588 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| without the adjudicator | 74.7 [72.4, 76.9] | 89.5 [88.2, 90.7] | 81.4 [79.7, 83.1] | 82.2 [80.3, 84.2] | 98.5 [98.1, 98.9] | 89.7 [88.4, 90.8] |
| without the adjudicator and stanza | 75.3 [73.1, 77.5] | 89.2 [88.0, 90.5] | 81.7 [80.0, 83.3] | 82.8 [80.9, 84.8] | 98.2 [97.7, 98.6] | 89.8 [88.6, 91.0] |
| without the adjudicator and flair_conll | 74.7 [72.4, 76.9] | 88.7 [87.4, 90.0] | 81.1 [79.4, 82.8] | 82.5 [80.6, 84.5] | 98.0 [97.6, 98.5] | 89.6 [88.4, 90.8] |
| without the adjudicator and gazpne2 | 75.1 [72.8, 77.3] | 89.1 [87.9, 90.4] | 81.5 [79.8, 83.2] | 82.9 [81.0, 84.9] | 98.4 [98.0, 98.8] | 90.0 [88.8, 91.2] |

Mapping: predictions `toponyms`, usage `all`, adjectival `True`, gold levels `toponym`. Source: Gritta et al. 2020, §2.1: LGL has some adjectival forms and demonyms as ordinary toponyms and does not distinguish usage; guide §4.


## geovirus (test, 229 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| without the adjudicator | 90.0 [87.8, 92.2] | 95.1 [93.8, 96.2] | 92.5 [91.1, 93.8] | 91.3 [89.1, 93.3] | 96.4 [95.2, 97.4] | 93.7 [92.5, 94.9] |
| without the adjudicator and stanza | 91.6 [89.6, 93.4] | 94.9 [93.6, 96.1] | 93.2 [91.9, 94.4] | 92.8 [90.9, 94.5] | 96.2 [95.0, 97.2] | 94.5 [93.4, 95.5] |
| without the adjudicator and flair_conll | 89.9 [87.7, 92.0] | 94.6 [93.2, 95.8] | 92.2 [90.8, 93.5] | 91.5 [89.3, 93.4] | 96.2 [95.0, 97.2] | 93.8 [92.5, 94.9] |
| without the adjudicator and gazpne2 | 91.6 [89.6, 93.5] | 94.8 [93.5, 96.0] | 93.2 [91.9, 94.4] | 93.0 [91.1, 94.7] | 96.2 [95.0, 97.2] | 94.5 [93.4, 95.6] |

Mapping: predictions `toponyms`, usage `all`, adjectival `False`, gold levels `toponym`. Source: Gritta et al. 2018, §4.3: buildings, POIs, street names and rivers are not annotated (rivers stay: our category holds other natural features too); Gritta et al. 2020, §4.6: no adjectival toponyms.


## trnews (test, 118 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| without the adjudicator | 86.5 [83.6, 88.9] | 94.8 [93.2, 96.3] | 90.5 [88.4, 92.2] | 90.2 [87.7, 92.3] | 98.9 [98.3, 99.5] | 94.4 [92.9, 95.5] |
| without the adjudicator and stanza | 87.3 [84.3, 89.7] | 94.7 [93.0, 96.1] | 90.8 [88.7, 92.6] | 91.0 [88.5, 93.1] | 98.8 [98.1, 99.4] | 94.8 [93.3, 95.9] |
| without the adjudicator and flair_conll | 86.3 [83.5, 88.7] | 94.1 [92.4, 95.6] | 90.0 [88.0, 91.8] | 90.5 [87.9, 92.5] | 98.6 [97.8, 99.2] | 94.3 [92.9, 95.5] |
| without the adjudicator and gazpne2 | 86.7 [83.8, 89.1] | 94.3 [92.6, 95.7] | 90.4 [88.3, 92.1] | 90.9 [88.4, 92.9] | 98.9 [98.2, 99.4] | 94.7 [93.3, 95.8] |

Mapping: predictions `toponyms`, usage `all`, adjectival `True`, gold levels `toponym`. Source: Gritta et al. 2020, §2.1: adjectival toponyms, facilities and place names inside other names are annotated, and usage is not distinguished; demonyms and languages are not, but our output has one flag for all of them.


## geowebnews (test, 40 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| without the adjudicator | 89.7 [83.9, 94.8] | 91.3 [87.3, 94.6] | 90.5 [86.1, 94.2] | 93.1 [87.4, 97.9] | 94.8 [91.7, 97.4] | 94.0 [90.2, 96.9] |
| without the adjudicator and stanza | 91.1 [85.6, 95.7] | 88.5 [83.9, 92.6] | 89.7 [85.8, 93.2] | 95.5 [90.5, 99.2] | 92.8 [89.1, 96.0] | 94.1 [91.3, 96.5] |
| without the adjudicator and flair_conll | 88.4 [82.2, 93.9] | 88.0 [83.1, 92.4] | 88.2 [83.4, 92.6] | 93.0 [87.2, 97.9] | 92.6 [88.7, 95.9] | 92.8 [88.8, 96.0] |
| without the adjudicator and gazpne2 | 92.1 [87.0, 96.3] | 91.3 [87.1, 94.7] | 91.7 [88.0, 94.7] | 95.6 [90.7, 99.3] | 94.8 [91.7, 97.4] | 95.2 [92.4, 97.5] |

Mapping: predictions `toponyms`, usage `all`, adjectival `True`, gold levels `toponym`. Source: GWN type → literal/associative mapping after Gritta et al. 2020 (GWN_TYPES).

- usage, without the adjudicator: accuracy 85.3, macro-F1 84.7, κ 0.69 on 443 matched toponyms
- usage, without the adjudicator and stanza: accuracy 87.2, macro-F1 86.6, κ 0.73 on 429 matched toponyms
- usage, without the adjudicator and flair_conll: accuracy 87.1, macro-F1 86.6, κ 0.73 on 427 matched toponyms
- usage, without the adjudicator and gazpne2: accuracy 85.1, macro-F1 84.5, κ 0.69 on 443 matched toponyms

Strict recall by gold category:

| category | gold | without the adjudicator | without the adjudicator and stanza | without the adjudicator and flair_conll | without the adjudicator and gazpne2 |
|---|---:|---|---|---|---|
| Coercion | 34 | 70.6 | 64.7 | 61.8 | 67.6 |
| Demonym | 16 | 81.2 | 81.2 | 81.2 | 81.2 |
| Embedded_Literal | 1 | 100.0 | 100.0 | 100.0 | 100.0 |
| Embedded_Non_Lit | 61 | 60.7 | 59.0 | 59.0 | 62.3 |
| Homonym | 4 | 100.0 | 100.0 | 100.0 | 100.0 |
| Language | 1 | 0.0 | 0.0 | 0.0 | 0.0 |
| Literal | 160 | 99.4 | 98.8 | 98.8 | 99.4 |
| Literal_Modifier | 30 | 100.0 | 93.3 | 90.0 | 100.0 |
| Metonymic | 47 | 100.0 | 97.9 | 97.9 | 100.0 |
| Mixed | 41 | 97.6 | 97.6 | 97.6 | 97.6 |
| Non_Literal_Modifier | 90 | 97.8 | 90.0 | 90.0 | 97.8 |

## humset467 (test, 467 articles)

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| without the adjudicator | 40.9 [39.0, 42.8] | 63.8 [62.1, 65.6] | 49.9 [48.0, 51.7] | 61.3 [59.6, 63.1] | 95.7 [94.8, 96.6] | 74.8 [73.4, 76.1] |
| without the adjudicator and stanza | 41.7 [39.8, 43.6] | 64.5 [62.8, 66.2] | 50.6 [48.8, 52.5] | 61.8 [60.0, 63.5] | 95.5 [94.5, 96.3] | 75.0 [73.7, 76.3] |
| without the adjudicator and flair_conll | 41.7 [39.8, 43.7] | 64.6 [62.9, 66.3] | 50.7 [48.9, 52.6] | 61.6 [59.9, 63.4] | 95.5 [94.5, 96.3] | 74.9 [73.5, 76.2] |
| without the adjudicator and gazpne2 | 41.6 [39.7, 43.5] | 64.5 [62.8, 66.2] | 50.6 [48.7, 52.4] | 61.7 [60.0, 63.5] | 95.6 [94.6, 96.5] | 75.0 [73.7, 76.3] |

Mapping: predictions `outermost`, usage `literal`, adjectival `False`, gold levels `reference`. Source: HumSet-467 spans include modifiers and lists ('central Mali'); scored against outermost literal references.

- usage, without the adjudicator: accuracy 100.0, macro-F1 100.0, κ nan on 4579 matched toponyms
- usage, without the adjudicator and stanza: accuracy 100.0, macro-F1 100.0, κ nan on 4628 matched toponyms
- usage, without the adjudicator and flair_conll: accuracy 100.0, macro-F1 100.0, κ nan on 4655 matched toponyms
- usage, without the adjudicator and gazpne2: accuracy 100.0, macro-F1 100.0, κ nan on 4628 matched toponyms

## harvey2017 (test, 200 articles) — **provisional split**

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| without the adjudicator | 78.3 [73.8, 82.5] | 90.6 [86.9, 93.9] | 84.0 [80.2, 87.5] | 84.2 [80.5, 87.8] | 97.4 [95.5, 99.1] | 90.3 [87.9, 92.6] |
| without the adjudicator and stanza | 78.8 [74.0, 83.3] | 90.0 [86.1, 93.6] | 84.0 [79.9, 87.7] | 84.8 [81.0, 88.4] | 96.9 [94.8, 98.6] | 90.4 [87.9, 92.8] |
| without the adjudicator and flair_conll | 79.1 [74.7, 83.4] | 90.9 [87.3, 94.2] | 84.6 [80.8, 88.2] | 85.1 [81.4, 88.7] | 97.7 [95.8, 99.2] | 91.0 [88.5, 93.2] |
| without the adjudicator and gazpne2 | 77.9 [73.4, 82.3] | 88.9 [84.6, 92.6] | 83.0 [79.0, 86.8] | 85.0 [81.3, 88.6] | 96.9 [94.6, 98.6] | 90.5 [88.0, 92.8] |
| without the adjudicator [unmapped: outermost] | 52.3 [46.6, 58.2] | 73.4 [68.3, 78.2] | 61.1 [55.6, 66.5] | 68.8 [64.2, 73.5] | 96.6 [94.3, 98.5] | 80.4 [77.0, 83.6] |
| without the adjudicator and stanza [unmapped: outermost] | 52.4 [46.5, 58.4] | 72.6 [67.3, 77.6] | 60.8 [55.2, 66.3] | 69.3 [64.5, 74.0] | 96.0 [93.6, 98.1] | 80.5 [77.0, 83.7] |
| without the adjudicator and flair_conll [unmapped: outermost] | 52.6 [46.7, 58.6] | 73.4 [68.3, 78.2] | 61.3 [55.6, 66.7] | 69.3 [64.6, 74.1] | 96.9 [94.6, 98.8] | 80.8 [77.4, 84.1] |
| without the adjudicator and gazpne2 [unmapped: outermost] | 51.6 [45.7, 57.7] | 71.7 [66.3, 76.7] | 60.0 [54.3, 65.6] | 69.1 [64.4, 73.9] | 96.0 [93.5, 98.2] | 80.4 [76.9, 83.6] |

Mapping: predictions `units`, usage `all`, adjectival `False`, gold levels `toponym, description`. Source: Hu et al. 2023, Table 1 (LOCREF.md decision 29): an address is one unit with its city, state and postal code (C1); intersections (C5), multiple areas (C10) and road segments (C11) are kept whole; everything else is a name without 'near', 'downtown' or 'area'. Final full stops are annotated inconsistently and do not count.

Rows marked [unmapped: outermost] score the same output without the unit mapping, to show its effect.


Strict recall by gold category:

| category | gold | without the adjudicator | without the adjudicator and stanza | without the adjudicator and flair_conll | without the adjudicator and gazpne2 |
|---|---:|---|---|---|---|
| address | 62 | 91.9 | 93.5 | 93.5 | 93.5 |
| admin_unit | 132 | 93.9 | 91.7 | 94.7 | 87.9 |
| highway_exit | 1 | 0.0 | 0.0 | 0.0 | 0.0 |
| intersection | 15 | 53.3 | 53.3 | 53.3 | 53.3 |
| natural_feature | 15 | 93.3 | 93.3 | 93.3 | 100.0 |
| poi | 59 | 94.9 | 94.9 | 94.9 | 94.9 |
| road_segment | 1 | 100.0 | 100.0 | 100.0 | 100.0 |
| traffic_way | 65 | 87.7 | 87.7 | 86.2 | 87.7 |

## fgloctweet (test, 1868 articles) — **provisional split**

| system | strict P | strict R | strict F1 | relaxed P | relaxed R | relaxed F1 |
|---|---|---|---|---|---|---|
| without the adjudicator | 82.2 [79.9, 84.5] | 83.9 [81.6, 86.2] | 83.1 [80.9, 85.1] | 91.4 [89.6, 93.1] | 93.3 [91.8, 94.7] | 92.3 [91.1, 93.5] |
| without the adjudicator and stanza | 81.6 [79.2, 83.9] | 82.6 [80.2, 85.0] | 82.1 [79.9, 84.3] | 91.8 [90.1, 93.5] | 93.0 [91.5, 94.4] | 92.4 [91.2, 93.6] |
| without the adjudicator and flair_conll | 80.7 [78.1, 83.1] | 81.7 [79.2, 84.2] | 81.2 [78.9, 83.4] | 91.7 [89.9, 93.3] | 92.9 [91.3, 94.3] | 92.3 [91.1, 93.4] |
| without the adjudicator and gazpne2 | 81.2 [78.7, 83.5] | 82.1 [79.6, 84.5] | 81.6 [79.4, 83.8] | 91.8 [90.1, 93.5] | 92.9 [91.4, 94.4] | 92.4 [91.2, 93.5] |
| without the adjudicator [unmapped: outermost] | 79.3 [76.8, 81.7] | 78.8 [76.1, 81.5] | 79.1 [76.7, 81.4] | 91.5 [89.7, 93.2] | 90.9 [89.2, 92.5] | 91.2 [89.9, 92.4] |
| without the adjudicator and stanza [unmapped: outermost] | 78.8 [76.3, 81.3] | 77.8 [75.0, 80.5] | 78.3 [75.8, 80.7] | 91.9 [90.1, 93.6] | 90.7 [89.0, 92.4] | 91.3 [90.0, 92.5] |
| without the adjudicator and flair_conll [unmapped: outermost] | 77.9 [75.3, 80.4] | 76.9 [74.1, 79.6] | 77.4 [74.8, 79.8] | 91.8 [90.1, 93.4] | 90.6 [88.8, 92.2] | 91.2 [89.9, 92.4] |
| without the adjudicator and gazpne2 [unmapped: outermost] | 78.6 [76.1, 81.1] | 77.5 [74.8, 80.3] | 78.1 [75.6, 80.4] | 92.0 [90.2, 93.6] | 90.7 [89.0, 92.4] | 91.3 [90.1, 92.5] |

Mapping: predictions `units`, usage `all`, adjectival `False`, gold levels `reference`. Source: FGLOCTweet's unit (Fernández-Martínez 2022, §3 and Fig. 1): one proper-noun reference with an optional distance, direction, movement or time marker ('16 KM ESE of Shimoda', 'south of Madrid'); lists, hierarchies and intersections are separate references (Table 1: '48 St' and '32 Ave NE'). So offset and direction descriptions are kept whole and every other description is scored through its toponyms, except a path or part-of description with one name and a marker inside FGLOCTweet's spans ('southbound I-91'). Gold is LORE output revised by hand, no agreement reported.

Rows marked [unmapped: outermost] score the same output without the unit mapping, to show its effect.


## gandr (test, 400 articles) — **provisional split**

| system | strict accuracy | relaxed accuracy |
|---|---|---|
| without the adjudicator † | 98.5 [97.2, 99.5] | 99.7 [99.2, 100.0] |
| without the adjudicator and stanza † | 98.5 [97.2, 99.5] | 99.7 [99.2, 100.0] |
| without the adjudicator and flair_conll † | 98.5 [97.2, 99.5] | 99.7 [99.2, 100.0] |
| without the adjudicator and gazpne2 † | 98.5 [97.2, 99.5] | 99.7 [99.2, 100.0] |

Mapping: predictions `descriptions`, usage `all`, adjectival `False`, gold levels `description` — accuracy: share of the one annotated description per article recognised; precision undefined

† GANDR was generated by Gemma 3 27B; Gemma-family results on it may be inflated (guide §8).


Strict recall by gold category:

| category | gold | without the adjudicator | without the adjudicator and stanza | without the adjudicator and flair_conll | without the adjudicator and gazpne2 |
|---|---:|---|---|---|---|
| between | 38 | 97.4 | 97.4 | 97.4 | 97.4 |
| offset | 327 | 99.7 | 99.7 | 99.7 | 99.7 |
| proximity | 33 | 87.9 | 87.9 | 87.9 | 87.9 |

## Planned comparisons

Difference A − B in the metric with a paired bootstrap interval (same article resamples). Test: McNemar on mention-level decisions (guide §5, after Gritta et al. 2020), Holm-corrected over the 48 comparisons of this run, α = 0.01. Units are the gold mentions and every mention either system predicted; a system is correct on a gold unit it finds and on a non-gold unit it does not predict, so b counts units only A gets right and c units only B gets right. McNemar weighs a missed and a spurious mention equally, F1 does not: the two can point in different directions, and both are reported.

| comparison (A vs B) | metric | A − B [95% CI] | McNemar b / c | favours | p | p (Holm) | significant |
|---|---|---|---|---|---|---|---|
| lgl, strict, without the adjudicator vs without the adjudicator and stanza | f1 | -0.3 [-0.5, +0.0] | 64 / 106 | B | 0.0017 | 0.053 | no |
| lgl, relaxed, without the adjudicator vs without the adjudicator and stanza | f1 | -0.2 [-0.3, -0.0] | 19 / 45 | B | 0.0018 | 0.055 | no |
| lgl, strict, without the adjudicator vs without the adjudicator and flair_conll | f1 | +0.3 [-0.0, +0.6] | 100 / 76 | A | 0.083 | 1 | no |
| lgl, relaxed, without the adjudicator vs without the adjudicator and flair_conll | f1 | +0.0 [-0.1, +0.2] | 26 / 24 | A | 0.89 | 1 | no |
| lgl, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.1 [-0.4, +0.2] | 65 / 86 | B | 0.1 | 1 | no |
| lgl, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.4 [-0.5, -0.2] | 4 / 50 | B | 9.1e-10 | 3.9e-08 | yes |
| geovirus, strict, without the adjudicator vs without the adjudicator and stanza | f1 | -0.7 [-1.3, -0.2] | 12 / 46 | B | 1.5e-05 | 0.00054 | yes |
| geovirus, relaxed, without the adjudicator vs without the adjudicator and stanza | f1 | -0.7 [-1.2, -0.3] | 5 / 39 | B | 6.5e-07 | 2.5e-05 | yes |
| geovirus, strict, without the adjudicator vs without the adjudicator and flair_conll | f1 | +0.3 [-0.1, +0.7] | 28 / 15 | A | 0.067 | 1 | no |
| geovirus, relaxed, without the adjudicator vs without the adjudicator and flair_conll | f1 | -0.0 [-0.2, +0.2] | 6 / 7 | B | 1 | 1 | no |
| geovirus, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.7 [-1.3, -0.2] | 14 / 48 | B | 2.8e-05 | 0.001 | yes |
| geovirus, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.8 [-1.3, -0.4] | 4 / 42 | B | 4.9e-08 | 2e-06 | yes |
| trnews, strict, without the adjudicator vs without the adjudicator and stanza | f1 | -0.3 [-1.0, +0.2] | 9 / 20 | B | 0.063 | 1 | no |
| trnews, relaxed, without the adjudicator vs without the adjudicator and stanza | f1 | -0.4 [-0.7, -0.1] | 2 / 14 | B | 0.0042 | 0.13 | no |
| trnews, strict, without the adjudicator vs without the adjudicator and flair_conll | f1 | +0.4 [-0.3, +1.2] | 25 / 14 | A | 0.11 | 1 | no |
| trnews, relaxed, without the adjudicator vs without the adjudicator and flair_conll | f1 | +0.1 [-0.2, +0.3] | 5 / 5 | – | 1 | 1 | no |
| trnews, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | +0.1 [-0.4, +0.6] | 16 / 14 | A | 0.86 | 1 | no |
| trnews, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.3 [-0.6, -0.1] | 1 / 11 | B | 0.0063 | 0.18 | no |
| geowebnews, strict, without the adjudicator vs without the adjudicator and stanza | f1 | +0.8 [-1.6, +2.9] | 18 / 13 | A | 0.47 | 1 | no |
| geowebnews, relaxed, without the adjudicator vs without the adjudicator and stanza | f1 | -0.2 [-2.4, +1.6] | 10 / 13 | B | 0.68 | 1 | no |
| geowebnews, strict, without the adjudicator vs without the adjudicator and flair_conll | f1 | +2.3 [+0.8, +4.0] | 21 / 0 | A | 9.5e-07 | 3.6e-05 | yes |
| geowebnews, relaxed, without the adjudicator vs without the adjudicator and flair_conll | f1 | +1.2 [+0.2, +2.6] | 11 / 0 | A | 0.00098 | 0.032 | no |
| geowebnews, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -1.2 [-3.4, +0.6] | 4 / 17 | B | 0.0072 | 0.2 | no |
| geowebnews, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -1.3 [-3.3, -0.1] | 0 / 13 | B | 0.00024 | 0.0083 | yes |
| humset467, strict, without the adjudicator vs without the adjudicator and stanza | f1 | -0.8 [-1.0, -0.5] | 193 / 408 | B | 2.6e-18 | 1.2e-16 | yes |
| humset467, relaxed, without the adjudicator vs without the adjudicator and stanza | f1 | -0.2 [-0.3, -0.1] | 22 / 102 | B | 1.3e-12 | 5.8e-11 | yes |
| humset467, strict, without the adjudicator vs without the adjudicator and flair_conll | f1 | -0.9 [-1.1, -0.6] | 204 / 419 | B | 1e-17 | 4.7e-16 | yes |
| humset467, relaxed, without the adjudicator vs without the adjudicator and flair_conll | f1 | -0.1 [-0.2, -0.0] | 22 / 72 | B | 4.3e-07 | 1.7e-05 | yes |
| humset467, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.7 [-1.0, -0.5] | 185 / 376 | B | 1e-15 | 4.8e-14 | yes |
| humset467, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.2 [-0.3, -0.2] | 11 / 72 | B | 4.5e-11 | 2e-09 | yes |
| harvey2017, strict, without the adjudicator vs without the adjudicator and stanza | f1 | -0.0 [-1.7, +1.7] | 7 / 8 | B | 1 | 1 | no |
| harvey2017, relaxed, without the adjudicator vs without the adjudicator and stanza | f1 | -0.1 [-0.8, +0.6] | 3 / 3 | – | 1 | 1 | no |
| harvey2017, strict, without the adjudicator vs without the adjudicator and flair_conll | f1 | -0.6 [-2.1, +0.7] | 6 / 11 | B | 0.33 | 1 | no |
| harvey2017, relaxed, without the adjudicator vs without the adjudicator and flair_conll | f1 | -0.6 [-1.2, -0.1] | 1 / 5 | B | 0.22 | 1 | no |
| harvey2017, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | +0.9 [-0.8, +2.7] | 16 / 10 | A | 0.33 | 1 | no |
| harvey2017, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.2 [-0.8, +0.4] | 2 / 3 | B | 1 | 1 | no |
| fgloctweet, strict, without the adjudicator vs without the adjudicator and stanza | f1 | +1.0 [+0.1, +2.0] | 38 / 17 | A | 0.007 | 0.2 | no |
| fgloctweet, relaxed, without the adjudicator vs without the adjudicator and stanza | f1 | -0.1 [-0.5, +0.3] | 5 / 9 | B | 0.42 | 1 | no |
| fgloctweet, strict, without the adjudicator vs without the adjudicator and flair_conll | f1 | +1.9 [+0.9, +3.0] | 50 / 7 | A | 2.7e-08 | 1.1e-06 | yes |
| fgloctweet, relaxed, without the adjudicator vs without the adjudicator and flair_conll | f1 | +0.1 [-0.3, +0.4] | 5 / 7 | B | 0.77 | 1 | no |
| fgloctweet, strict, without the adjudicator vs without the adjudicator and gazpne2 | f1 | +1.4 [+0.4, +2.5] | 49 / 17 | A | 0.00014 | 0.0048 | yes |
| fgloctweet, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | f1 | -0.1 [-0.4, +0.3] | 6 / 10 | B | 0.45 | 1 | no |
| gandr, strict, without the adjudicator vs without the adjudicator and stanza | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, relaxed, without the adjudicator vs without the adjudicator and stanza | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, strict, without the adjudicator vs without the adjudicator and flair_conll | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, relaxed, without the adjudicator vs without the adjudicator and flair_conll | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, strict, without the adjudicator vs without the adjudicator and gazpne2 | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
| gandr, relaxed, without the adjudicator vs without the adjudicator and gazpne2 | recall | +0.0 [+0.0, +0.0] | 0 / 0 | – | 1 | 1 | no |
