# Trial of role schema v3 (22 Dec 2026)

32 location descriptions from 14 tornado narratives and 12 news pages, filled in by hand by Claude, who also designed the
schema (LOCREF decision 43). The trial shows that the form fits real texts. It is not gold data and says nothing about
agreement between annotators.

**Exclude the 26 texts at the end from the new test set:** they were read while the schema was developed.

Result: 35 relations, no failed check, no OTHER, 1 ambiguous. The rule baseline gives the same class in 35 of 35.

## Records

| Text | Description | Class | Copied words | Path role (trigger) |
| --- | --- | --- | --- | --- |
| N0 | near Tulsa | NEAR | indicator: near; landmarks: Tulsa | on_path (spotted) |
| N0 | parts of Oklahoma | IN | part: parts; landmarks: Oklahoma | none |
| N0 | near Moore, Inola and Westport | NEAR | indicator: near; landmarks: Moore; Inola; Westport | on_path (created tornadoes) |
| N9 | 1,400 miles west of here | OFFSET | indicator: west of; distance: 1,400 miles; direction: west; landmarks: here = Staten Island | none |
| N10 | south of Monroe | OFFSET | indicator: south of; direction: south; landmarks: Monroe | start (touched down) |
| N10 | near Jug Broome Road | NEAR | indicator: near; landmarks: Jug Broome Road | start (touched down) |
| N10 | along East Sandy Ridge Road | ALONG | indicator: along; landmarks: East Sandy Ridge Road | end (lifting) |
| N10 | the east side of the city | IN | part: east side; landmarks: city = Charlotte | start (touched down) |
| S0 | near County Road 150 South and County Road 200 East on the southeast side of Crawfordsville | NEAR | indicator: near; landmarks: County Road 150 South; County Road 200 East; junction; ambiguous; combine: all | start (began) |
|  |  | IN | indicator: on; part: southeast side; landmarks: Crawfordsville |  |
| S0 | near Darlington | NEAR | indicator: near; landmarks: Darlington | end (lifting) |
| S1 | 12 miles west southwest of Mullen | OFFSET | indicator: west southwest of; distance: 12 miles; direction: west southwest; landmarks: Mullen | start (touched down) |
| S1 | 9 miles southwest of Mullen | OFFSET | indicator: southwest of; distance: 9 miles; direction: southwest; landmarks: Mullen | end (dissipating) |
| S2 | the west side of Highway 69 | ALONG | part: west side; landmarks: Highway 69 | on_path (tore the roof off) |
| S4 | southwest of Burkburnett | OFFSET | indicator: southwest of; direction: southwest; landmarks: Burkburnett | on_path (observed a brief tornado) |
| S5 | the southeast corner of Aplington | IN | part: southeast corner; landmarks: Aplington | on_path (grazed) |
| S5 | the edge of town | IN | part: edge; landmarks: town = Aplington | on_path (hitting) |
| S6 | near the intersection of State Highway 27 and County Road 1 | NEAR | indicator: near; landmarks: State Highway 27; County Road 1; junction | end (dissipated) |
| S7 | west of Maitland | OFFSET | indicator: west of; direction: west; landmarks: Maitland | start (formed) |
| S8 | along U.S. Route 36, approximately two tenths of a mile northeast of the intersection with Yocom Road | ALONG | indicator: along; landmarks: U.S. Route 36; combine: all | start (touched down) |
|  |  | OFFSET | indicator: northeast of; distance: two tenths of a mile; direction: northeast; qualifiers: approximately; landmarks: (left out) = U.S. Route 36; Yocom Road; junction |  |
| S8 | the south side of U.S. Route 36 | ALONG | part: south side; landmarks: U.S. Route 36 | on_path (Damage) |
| S8 | the northwest side of the structure | IN | part: northwest side; landmarks: structure | on_path (lost half of its roof) |
| S8 | 60 feet southwest of the home | OFFSET | indicator: southwest of; distance: 60 feet; direction: southwest; landmarks: home | on_path (uprooted) |
| S8 | approximately 100 feet southeast of the home | OFFSET | indicator: southeast of; distance: 100 feet; direction: southeast; qualifiers: approximately; landmarks: home | on_path (were broken) |
| S9 | portions of Story, Marshall and Hardin counties | IN | part: portions; landmarks: Story; Marshall; Hardin counties | on_path (passed through) |
| S9 | about a mile and a half east of Zearing | OFFSET | indicator: east of; distance: a mile and a half; direction: east; qualifiers: about; landmarks: Zearing | start (formed) |
| S9 | just south of the track | OFFSET | indicator: south of; direction: south; qualifiers: just; landmarks: track | none |
| S10 | about 2.6 miles northwest of Oconee | OFFSET | indicator: northwest of; distance: 2.6 miles; direction: northwest; qualifiers: about; landmarks: Oconee | on_path (crossed) |
| S10 | 4.4 miles north-northeast of Oconee | OFFSET | indicator: north-northeast of; distance: 4.4 miles; direction: north-northeast; landmarks: Oconee | on_path (crossed) |
| S11 | 8 miles northwest of Griffin | OFFSET | indicator: northwest of; distance: 8 miles; direction: northwest; landmarks: Griffin | start (touched down) |
| S11 | along Highway 92 | ALONG | indicator: along; landmarks: Highway 92 | on_path (damage) |
| S11 | along Highway 92 near Bicycle Road | ALONG | indicator: along; landmarks: Highway 92; combine: all | on_path (downed trees) |
|  |  | NEAR | indicator: near; landmarks: Bicycle Road |  |
| S12 | 3 miles southeast of Gordon | OFFSET | indicator: southeast of; distance: 3 miles; direction: southeast; landmarks: Gordon | start (touched down) |

## Texts to exclude

News pages (N0 to N11):

- N0: http://www.msnbc.com/msnbc/extremely-dangerous-tornado-heading-tulsa-oklahoma-area
- N1: http://go.theregister.com/feed/www.theregister.co.uk/2012/11/21/australian_fire_tornado/
- N2: http://examiner-enterprise.com/news/local-news/local-crews-respond-after-tornado-kills-1-quapaw-16-arkansas
- N3: http://www.newstribune.com/news/2015/oct/14/joplin-schools-spent-about-222m-rebuild-after-torn/
- N4: http://hereandnow.wbur.org/2015/12/28/texas-tornado-flooding
- N5: http://www.mlive.com/business/mid-michigan/index.ssf/2013/06/acme_building_materials_in_fli.html
- N6: https://www.nypress.com/news/tornado-hit-queens-and-brooklyn-on-saturday-LENP1020120910309109999
- N7: http://www.newyorker.com/online/blogs/newsdesk/2013/05/oklahoma-tornado-billion-dollar-weather-disasters-science.html
- N8: http://feeds.jacksonville.com/~r/JacksonvillecomNews/~3/HiVUnaAaLvM/minor-tornado-damage-fernandina-seasons-first-tropical-storm-passes
- N9: http://www.silive.com/news/index.ssf/2013/05/staten_islanders_unite_to_send.html
- N10: http://www.charlotteobserver.com/news/local/article52035795.html#storylink=rss
- N11: http://examiner-enterprise.com/news/nation/rescuers-seek-survivors-devastating-tornado-arkansas-16-dead

Narratives (Storm Events `EVENT_ID`):

500306, 520701, 497549, 516719, 521862, 604831, 531979, 543442, 527840, 526790, 499891, 511191, 520373, 502219
