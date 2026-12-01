# Silver set: validation slice and held-out rest (stage 45)

Applied from the frozen list `outputs/annotation/wikipedia_silver_split.csv`, drawn 2026-12-01T10:00:57+00:00: seed 20261129, target share 10%, best of 5000 draws.

Imbalance 0.635 (sum of total variation distances over 6 variables). Pool: news with usable text, linked, target single/picked (corroborated), family or episode: 2661 texts in 2619 copy groups, 145 episode groups.

- **Validation:** 308 copy groups (11.8%), 316 texts, 21 episode groups, 38 episodes.
- **Held out:** 2311 copy groups. Do not read, count or tune on these. Checking the silver labels by hand (stage 44's sheet, the viewer) is not reading in this sense.

All silver rows (also close calls, rejected links, passages, texts without body) carry the split of their episodes: heldout 3403, validation 436.

This run, against the list as it stood: 0 new silver texts placed by their episodes and appended to the list; 36 frozen texts whose episodes now point elsewhere keep their frozen side; 0 listed texts moved into or out of the pool; 36 held-out texts joined validation to keep their group whole (36 so far, logged in `outputs/annotation/wikipedia_silver_split.json`).

Media Cloud silver headlines (by `mc_dup_group`): heldout 426, validation 73.

**Link level** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| episode | 103 | 33 | 904 | 39 |
| hazard | 205 | 67 | 1349 | 58 |
| tornado_set | 0 | 0 | 58 | 3 |

**Corpus** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| cited_news | 292 | 95 | 2200 | 95 |
| lexisnexis | 16 | 5 | 111 | 5 |

**Period** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| 2010–15 | 132 | 43 | 765 | 33 |
| 2016–20 | 38 | 12 | 561 | 24 |
| 2021–25 | 138 | 45 | 985 | 43 |

**Geometry** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| dat_line | 108 | 35 | 264 | 11 |
| dat_polygon | 193 | 63 | 1739 | 75 |
| spc_track | 7 | 2 | 308 | 13 |

**Target** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| episode | 103 | 33 | 904 | 39 |
| family | 0 | 0 | 58 | 3 |
| picked | 78 | 25 | 165 | 7 |
| single | 127 | 41 | 1184 | 51 |

**Publication lag** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| 0–1 d | 59 | 19 | 536 | 23 |
| 2–7 d | 99 | 32 | 663 | 29 |
| 31–365 d | 37 | 12 | 199 | 9 |
| 8–30 d | 10 | 3 | 199 | 9 |
| > 1 y | 31 | 10 | 237 | 10 |
| no date | 72 | 23 | 477 | 21 |

Largest episode groups in the slice (copy groups): 46, 37, 33, 31, 25.
