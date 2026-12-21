# Codes of the HumSet-467 error sample (decision 38)

The 200 errors of `errors_humset467_sample.csv` (seed 20261221), coded by Claude from the span and 80 characters of context on each side, one coder, not checked by a person. The CSV holds article text and is not tracked; the row numbers here match it.

| error | code | n | rows |
|---|---|---|---|
| extra | ASSOC | 12 | 3, 10, 15, 17, 24, 43, 61, 62, 65, 77, 93, 96 |
| extra | METADATA | 26 | 1, 9, 27, 28, 35, 40, 42, 45, 49, 50, 58, 63, 66, 67, 69, 74, 75, 78, 79, 81, 82, 84, 87, 90, 95, 99 |
| extra | NOT_PLACE | 16 | 5, 14, 21, 22, 26, 29, 32, 33, 41, 46, 48, 71, 76, 83, 86, 89 |
| extra | UNANNOTATED | 30 | 2, 6, 7, 8, 11, 12, 16, 19, 20, 23, 30, 31, 34, 37, 38, 44, 51, 52, 57, 60, 64, 70, 72, 73, 80, 85, 88, 94, 97, 100 |
| extra | UNANNOTATED_VAGUE | 16 | 4, 13, 18, 25, 36, 39, 47, 53, 54, 55, 56, 59, 68, 91, 92, 98 |
| incomplete | GOLD_ODD | 2 | 130, 138 |
| incomplete | GOLD_WIDER | 7 | 101, 108, 117, 126, 135, 150, 157 |
| incomplete | LIST | 7 | 110, 120, 128, 142, 151, 152, 159 |
| incomplete | MODIFIER | 25 | 104, 105, 106, 107, 109, 114, 115, 116, 119, 121, 122, 123, 124, 125, 127, 131, 143, 144, 145, 146, 148, 154, 155, 156, 160 |
| incomplete | OTHER | 3 | 133, 141, 158 |
| incomplete | OURS_LONGER | 16 | 102, 103, 111, 112, 113, 118, 129, 132, 134, 136, 137, 139, 140, 147, 149, 153 |
| missed | DEBATABLE | 20 | 161, 162, 166, 170, 171, 174, 175, 176, 178, 179, 180, 182, 183, 184, 189, 191, 194, 197, 198, 199 |
| missed | GOLD_ODD | 3 | 168, 193, 196 |
| missed | MISSED | 3 | 167, 172, 173 |
| missed | OUR_LABEL_WRONG | 14 | 163, 164, 165, 169, 177, 181, 185, 186, 187, 188, 190, 192, 195, 200 |

Codes. *Extra* (no gold overlap): `UNANNOTATED` a literal place the gold leaves out; `UNANNOTATED_VAGUE` the same, a
direction or vague region ("the north", "northern governorates"); `METADATA` a report title, page header, URL,
citation or contact block; `NOT_PLACE` part of an organisation, event or programme name, or no place ("La Niña");
`ASSOC` a country used for its government or as a donor. *Incomplete*: `MODIFIER` the gold adds a type word
("Yobe state", "city of Goma"); `OURS_LONGER` our span adds words ("Al Hudaydah hub area", "40 km south of Misrata");
`LIST` the gold keeps a list as one span; `GOLD_WIDER` the gold adds a phrase or bracket ("routes to Libya",
"Ghanfuda (non-camp)"); `GOLD_ODD` the gold span looks wrong; `OTHER`. *Missed*: `OUR_LABEL_WRONG` a literal place
we labelled associative ("cases in Bangladesh"); `DEBATABLE` a use our associative label fits as well (country
headings "Chile: …", report titles, fund names, "Mayor of Benghazi"); `MISSED` the vote rejected a place; `GOLD_ODD`
no place ("Warao", a people).
