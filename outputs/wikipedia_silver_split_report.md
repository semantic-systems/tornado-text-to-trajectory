# Silver set: validation slice and held-out rest (stage 45)

Applied from the frozen list `outputs/annotation/wikipedia_silver_split.csv`, drawn 2026-12-01T10:00:57+00:00: seed 20261129, target share 10%, best of 5000 draws.

Imbalance 0.485 (sum of total variation distances over 6 variables). Pool: news with usable text, linked, target single/picked (corroborated), family or episode: 2661 texts in 2619 copy groups, 145 episode groups.

- **Validation:** 281 copy groups (10.7%), 288 texts, 21 episode groups, 37 episodes.
- **Held out:** 2338 copy groups. Do not read, count or tune on these. Checking the silver labels by hand (stage 44's sheet, the viewer) is not reading in this sense.

All silver rows (also close calls, rejected links, passages, texts without body) carry the split of their episodes: heldout 3439, validation 400.

This run, against the list as it stood: 0 new silver texts placed by their episodes and appended to the list; 0 frozen texts whose episodes now point elsewhere keep their frozen side; 0 listed texts moved into or out of the pool (their side unchanged).

Media Cloud silver headlines (by `mc_dup_group`): heldout 438, validation 61.

**Link level** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| episode | 103 | 37 | 904 | 39 |
| hazard | 178 | 63 | 1376 | 59 |
| tornado_set | 0 | 0 | 58 | 2 |

**Corpus** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| cited_news | 268 | 95 | 2224 | 95 |
| lexisnexis | 13 | 5 | 114 | 5 |

**Period** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| 2010–15 | 132 | 47 | 765 | 33 |
| 2016–20 | 38 | 14 | 561 | 24 |
| 2021–25 | 111 | 40 | 1012 | 43 |

**Geometry** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| dat_line | 81 | 29 | 291 | 12 |
| dat_polygon | 193 | 69 | 1739 | 74 |
| spc_track | 7 | 2 | 308 | 13 |

**Target** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| episode | 103 | 37 | 904 | 39 |
| family | 0 | 0 | 58 | 2 |
| picked | 51 | 18 | 192 | 8 |
| single | 127 | 45 | 1184 | 51 |

**Publication lag** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| 0–1 d | 57 | 20 | 538 | 23 |
| 2–7 d | 91 | 32 | 671 | 29 |
| 31–365 d | 22 | 8 | 214 | 9 |
| 8–30 d | 10 | 4 | 199 | 9 |
| > 1 y | 31 | 11 | 237 | 10 |
| no date | 70 | 25 | 479 | 20 |

Largest episode groups in the slice (copy groups): 46, 37, 33, 25, 22.
