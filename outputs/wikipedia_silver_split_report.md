# Silver set: validation slice and held-out rest (stage 45)

Applied from the frozen list `outputs/annotation/wikipedia_silver_split.csv`, drawn 2026-12-01T10:00:57+00:00: seed 20261129, target share 10%, best of 5000 draws.

Imbalance 0.260 (sum of total variation distances over 6 variables). Pool: news with usable text, strength strong/medium/episode: 2337 texts in 2301 copy groups, 140 episode groups.

- **Validation:** 231 copy groups (10.0%), 236 texts, 21 episode groups, 37 episodes.
- **Held out:** 2070 copy groups. Do not read, count or tune on these. Checking the silver labels by hand (stage 44's sheet, the viewer) is not reading in this sense.

All silver rows (also weak links, passages, texts without body) carry the split of their episodes: heldout 3394, validation 400.

Since the freeze: 0 new silver texts placed by their episodes and appended to the list; 0 frozen texts whose episodes now point elsewhere keep their frozen side.

Media Cloud silver headlines (by `mc_dup_group`): heldout 438, validation 61.

**Link level** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| episode | 104 | 45 | 905 | 44 |
| hazard | 127 | 55 | 1165 | 56 |

**Corpus** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| cited_news | 221 | 96 | 1970 | 95 |
| lexisnexis | 10 | 4 | 100 | 5 |

**Period** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| 2010–15 | 82 | 35 | 633 | 31 |
| 2016–20 | 38 | 16 | 511 | 25 |
| 2021–25 | 111 | 48 | 926 | 45 |

**Geometry** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| dat_line | 36 | 16 | 213 | 10 |
| dat_polygon | 188 | 81 | 1598 | 77 |
| spc_track | 7 | 3 | 259 | 13 |

**Strength** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| episode | 104 | 45 | 905 | 44 |
| medium | 30 | 13 | 313 | 15 |
| strong | 97 | 42 | 852 | 41 |

**Publication lag** (copy groups)

| value | validation | % | held out | % |
|---|---:|---:|---:|---:|
| 0–1 d | 53 | 23 | 495 | 24 |
| 2–7 d | 70 | 30 | 611 | 30 |
| 31–365 d | 18 | 8 | 160 | 8 |
| 8–30 d | 5 | 2 | 175 | 8 |
| > 1 y | 20 | 9 | 170 | 8 |
| no date | 65 | 28 | 459 | 22 |

Largest episode groups in the slice (copy groups): 33, 32, 25, 22, 21.
