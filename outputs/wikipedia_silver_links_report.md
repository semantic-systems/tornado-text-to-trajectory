# Silver links: Wikipedia text and cited news to tornadoes

Generated 2026-12-01T15:02:36+00:00 by `scripts/44_wikipedia_silver_links.py`.

Wikipedia passages about one tornado cite its NCEI Storm Events record; Storm Events chains county segments into tornadoes and stage 14 links them to DAT hazards. The news a passage cites inherits its tornado. These are **silver** labels — drawn by editors, checked automatically against Storm Events, not by a person — for evaluating the news → tornado linker. Written to `data/processed/wikipedia_silver_links.csv`.

Each link records three things apart (`text.silver`), not one grade:

- **`target`** — how its tornado was identified. `single`: the passage's NCEI ids name one tornado. `picked`: they name several, and exactly one is corroborated (or exactly one does not conflict); the others are comparisons, satellite tornadoes, wrong ids. `close`: several are corroborated, and the one more checks agree with is taken. `family`: the heading is about several tornadoes; the link is to the set (`link_level = tornado_set`). `episode`: an outbreak overview or yearly event.
- **The checks** against the Storm Events record: date (±1 day), state, a heading place (among the record's counties, Storm Data's begin and end towns, its narrative, or else stage 16's towns within 25 km of the path: `place_basis` `record` or `near`), rating. A town near the path corroborates a lone tornado but is near a neighbouring tornado's too, so only the rating or a record place decides between several. Date and state are *hard*: a disagreement means the id is about another tornado, and the link is `status = rejected` (kept for inspection, not for evaluation). Place and rating are *soft*: `corroborated` when one agrees, `soft_disagree` when one does not.
- **For news**, its own check: does its headline or intact text (`text_quality = good`, or LexisNexis) name a place of the tornado's (`article_place`)? One that names none is rejected — Wikipedia cites it for something else (a comparison, the whole outbreak). `timing` says when it was published (`before` the event, `within_60d`, `retrospective` after 60 days); it is recorded, not held against the link. A news article takes the least certain target among its citing passages, and is corroborated only when all of them are.

## Tornado-level links

| text_kind         |   single |   picked |   close |   rejected |   geometry: dat_polygon |   geometry: dat_line |   geometry: spc_track |   geometry: none |
|:------------------|---------:|---------:|--------:|-----------:|------------------------:|---------------------:|----------------------:|-----------------:|
| cited_news        |     1608 |      273 |      81 |         63 |                    1264 |                  400 |                   361 |                0 |
| lexisnexis        |       76 |       13 |       6 |          1 |                      69 |                   16 |                    11 |                0 |
| wikipedia_passage |      263 |       21 |       9 |          1 |                     176 |                   57 |                    61 |                0 |

- **294 Wikipedia passages** and **2121 news articles** (2025 cited articles outside LexisNexis, 96 in it) link to one tornado; 1723 of the news articles have text that checks out as the article (`text_quality = good`, or LexisNexis).
- 233 distinct tornadoes (rejected links left out); 136 of them have a DAT damage polygon, 45 a DAT track line only, 52 only SPC's straight track (no DAT survey), 0 none.
- DAT hazards found through the SPC track and not through Storm Events directly: 163 links.
- **Stage 45's pool** (`silver_slice.in_pool`: news with usable text, linked, target episode / family / picked / single, and a tornado-level link corroborated): 2,661 texts.

**Geometry** is the tornado's best: a DAT damage polygon, else DAT's track line, else SPC's start–end line (stage 15's SPC hazards), else none.

### The checks of the passages

| date state place rating   |   single |   picked |   close |   rejected |
|:--------------------------|---------:|---------:|--------:|-----------:|
| ✓ ✓ ✓ ✓                   |      255 |       20 |       9 |          0 |
| ✓ ✓ ✓ ✗                   |        4 |        0 |       0 |          0 |
| ✓ ✓ – ✓                   |        2 |        1 |       0 |          0 |
| ✓ ✓ ✗ ✗                   |        2 |        0 |       0 |          0 |
| ✗ ✗ ✗ ✗                   |        0 |        0 |       0 |          1 |

291 passages are corroborated; 7 have a soft check that disagrees (a place the record's vocabulary lacks, a rating revised since).

**Possibly one tornado split in Storm Events** (a segment of one record ends, across a county line, where and when the other record begins, and its own chain does not go on there; stage 14 did not chain them): Tornado outbreak of April 14–16, 2011 § Askewville–Bertie County, North Carolina (setor_304929 and setor_305351); Tornado outbreak of March 2–3, 2012 § New Pekin–Henryville–Chelsea, Indiana/Bedford, Kentucky (setor_359390 and setor_359389); Tornado outbreak of February 23–24, 2016 § Paincourtville–Convent, Louisiana (setor_617674 and setor_613449); Tornado outbreak of February 23–24, 2016 § Pensacola, Florida (setor_621845 and setor_621846); Tornado outbreak of February 23–24, 2016 § Chap–Evergreen–Hollywood, Virginia (setor_619440 and setor_620725); Tornado outbreak of February 23–24, 2016 § Dunbrooke–Tappahannock–Naylors Beach, Virginia/White Point Beach, Maryland (setor_621865 and setor_621696); Greenfield tornado (setor_1170270 and setor_1181078); Tornado outbreak of May 19–22, 2024 § Nodaway–Corning–Greenfield, Iowa (setor_1170270 and setor_1181078). The link goes to one of them; the other's geometry is missing from it.

### News: its own check and its timing

| text_kind   |   names a place |   names none (rejected) |   no intact text, headline names none |
|:------------|----------------:|------------------------:|--------------------------------------:|
| cited_news  |            1758 |                      63 |                                   204 |
| lexisnexis  |              95 |                       1 |                                     0 |

| text_kind   |   before |   within_60d |   retrospective |   unknown |
|:------------|---------:|-------------:|----------------:|----------:|
| cited_news  |       12 |         1146 |             484 |       320 |
| lexisnexis  |        0 |           87 |               8 |         0 |

### Rejected

| text_kind         | reject_reason                                 |   links |
|:------------------|:----------------------------------------------|--------:|
| cited_news        | names none of the tornado's places            |      63 |
| lexisnexis        | names none of the tornado's places            |       1 |
| wikipedia_passage | date and state disagree with the cited record |       1 |

### How a passage's tornado was found

| evidence                |   single |   picked |   close |   rejected |
|:------------------------|---------:|---------:|--------:|-----------:|
| infobox                 |        4 |        0 |       0 |          0 |
| infobox|table_row       |       20 |        0 |       1 |          0 |
| prose                   |       54 |        7 |       4 |          0 |
| prose|infobox           |        7 |        3 |       3 |          1 |
| prose|infobox|table_row |       30 |        1 |       0 |          0 |
| prose|table_row         |       91 |        4 |       1 |          0 |
| table_row               |       57 |        6 |       0 |          0 |

`prose`: an NCEI id the passage's own text cites; `infobox`: one its infobox cites; `table_row`: one its matched table row cites (stage 38).

## Tornado families

6 passages are about several tornadoes of one storm (April 2011 Iowa tornadoes (10); Tornado outbreak of April 9–11, 2011 § Northwest Iowa tornadoes (12); 2014 Pilger tornado family (6); Tornado outbreak of June 16–18, 2014 § Northeast Nebraska tornado family (4); 2024 Tallahassee tornadoes (2); 2025 South Kansas tornado family (7)) and link to the set; 69 news articles cited by them inherit it (1 rejected by their own place check).

## Episode-level links

133 outbreak overviews and yearly events link to the set of tornadoes their prose, tables and infobox cite (median 22); 1216 news articles cited only by one such passage inherit that set.

## Not linked

| reason                                                                              |   texts |
|:------------------------------------------------------------------------------------|--------:|
| news: no citing passage with a tornado or one outbreak                              |    1181 |
| episode: no NCEI id in Storm Events                                                 |     373 |
| tornado: no NCEI id in prose, infobox or matched row                                |      41 |
| news: citing passages name different tornadoes                                      |      32 |
| news: only rejected passages cite it                                                |      10 |
| tornado: its NCEI ids are not Storm Events tornadoes                                |       3 |
| tornado: several tornadoes fit equally                                              |       2 |
| tornado: several tornadoes fit equally (possibly one tornado split in Storm Events) |       1 |

## Hand check

`outputs/annotation/wikipedia_silver_handcheck.csv` holds 97 tornado-level links, stratified by kind and target (rejected links apart), **blind** (no target or checks shown; the key is in `data/interim/wikipedia_silver_handcheck_key.csv`). For each row, read the text (or open the URL) and the tornado's Storm Events summary, and put one label: `same_tornado`, `other_tornado`, `outbreak_only`, `not_about_a_tornado`, `unsure`. Save the labelled copy as `outputs/annotation/wikipedia_silver_handcheck_labels.csv` (tracked in git); the precision per target, and for corroborated and soft-disagreeing links, comes from it.

## Caveats

1. **A citation is not a label.** A news article cited in one tornado's section can be about the whole outbreak; the place check catches some, the hand check measures the rest.
2. **Wikipedia text is easier than news.** It is written after the survey and often from it; evaluate the linker on the news rows, and use the passages as a check.
3. **DAT is incomplete in early years** (stage 17): a tornado without a DAT hazard has SPC's straight start–end line at best — fine for which-tornado, not for where-exactly.
4. **Storm Events dates are local standard time**; the date check allows ±1 day.

## On Media Cloud

`data/processed/wikipedia_silver_mediacloud.csv`: the tornado-level news links as stories of our Media Cloud export — **499 distinct headlines** (Media Cloud's `dup_group`; 2,137 rows, since one wire story runs in many outlets — one cited article reaches up to 199) **linked to one of 101 tornadoes**, 404 of them labelled `EVENT` by stage 30 (the ones the linker is run on; `mc_representative` marks the row stage 30 labelled). A story is found through a cited article (stage 37: its URL, the same headline in its outlet, or wire copy in another); one story found through several cited articles takes its tornado only when they agree (0 dropped because they do not), the least certain of their targets, and is corroborated only when all of them are.

Distinct headlines, by how the first was found and the link's target:

| mc_tier          |   single |   picked |   close |
|:-----------------|---------:|---------:|--------:|
| title_outlet     |       87 |        5 |       5 |
| title_syndicated |       83 |       16 |       4 |
| url              |      259 |       31 |       9 |

With a DAT polygon: 375; only SPC's track: 43. Labels: EVENT 404, NOT_TORNADO_EVENT 72, UNCLEAR 20, PROSPECTIVE 3.

A story labelled anything but `EVENT` that a citation ties to a tornado is a filter miss worth reading — or a citation for context (a relief fund, a power outage); the checks and the hand check tell them apart.

