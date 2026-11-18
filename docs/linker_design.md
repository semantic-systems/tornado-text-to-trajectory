# Linker — conceptual design (draft)

*Draft of 2026-11-17, for discussion with Kai. Starts from the task definition we
agreed on; nothing here is built yet. The current linker (stage 31,
`text/linking.py`) is described in [PIPELINE.md](PIPELINE.md#linking-articles-to-events)
and [stage_c_plan.md](stage_c_plan.md); §7 maps it onto this design.*

## 1. The task, as agreed

$\mathcal T$ is the reference set of tornadoes, $\mathcal E$ the episodes, each
$\varepsilon \subseteq \mathcal T$. A tornado $\tau$ has a track geometry
$G_\tau$ (surveyed where one exists, else the straight line between the recorded
start and end points), a start time $s_\tau$ and attributes $\mathbf x_\tau$. For an
episode, $G_\varepsilon = \bigcup_{\tau\in\varepsilon} G_\tau$ and
$s_\varepsilon = \min_{\tau\in\varepsilon} s_\tau$. An article $a$ has a publication
time $t_a$, an outlet $o_a$ and a text split into headline, dateline, body and
captions. Linking assigns each article a set $L_a$ of pairs $(c, \rho)$ with
$c \in \mathcal E \cup \mathcal T$ and $\rho \in \{\textit{describes}, \textit{mentions}\}$;
$L_a = \emptyset$ is NIL.

### Small additions the definition needs

1. **Nesting.** Because $\tau \in \varepsilon$, a link to $\tau$ implies one to its
   episode. Require $L_a$ to be an antichain: no target in $L_a$ contains another
   target in $L_a$. A link then says "the most specific target the evidence
   supports" (see §5.3).
2. **Geometry quality** $q_c \in \{\text{polygon}, \text{surveyed line}, \text{straight line}\}$
   belongs in the definition: every spatial test in §4.2 needs a tolerance that
   depends on it. A straight SPC line cannot show that a track *crossed I-40* to
   within a few hundred metres.
3. **Attributes.** $\mathbf x_\tau$ = (rating, deaths, injuries, path length, path
   width, property damage); $\mathbf x_\varepsilon$ the sums and the maximum
   rating. DAT also records the surveyed peak wind (`peak_wind_mph`, 81% of DAT
   hazards; values such as 0 and 999 are placeholders to clean). SPC tornadoes
   have none, so for them the text's wind speed is compared through the EF
   scale (§4.3).
4. **Two kinds of NIL.** The codebook already separates them: an article about
   no specific event (*no_event*: explainers, outlooks, metaphor) and an article
   about an event outside $\mathcal T$ (Canada, before 2010). The decision is the
   same ($L_a=\emptyset$), but they should be counted apart in evaluation,
   because the second is a coverage gap, not a linker error.

## 2. Checking the probabilistic formulation

The sentence under review:

> *Candidates are scored by log-likelihood ratios against NIL and decided by the
> two-threshold rule of probabilistic record linkage (Fellegi & Sunter, 1969).*

**What Fellegi–Sunter actually says.** For a pair $(a,c)$ with comparison vector
$\gamma_{ac}$, let $m(\gamma) = P(\gamma \mid M)$ and $u(\gamma) = P(\gamma \mid U)$, where
$M$ is "the pair is a match" and $U$ "the pair is a non-match". Pairs are ranked by
$w_{ac} = \log m(\gamma_{ac}) / u(\gamma_{ac})$. The decision rule is: *link* if
$w \ge T_\mu$, *non-link* if $w \le T_\lambda$, *possible link* (clerical review)
in between. $T_\mu$ and $T_\lambda$ are fixed by the tolerated error rates
$\mu = P(\text{link} \mid U)$ and $\lambda = P(\text{non-link} \mid M)$, and for
given $\mu, \lambda$ the rule minimises the review region. Under conditional
independence of the fields, $w = \sum_k \log m_k(\gamma_k)/u_k(\gamma_k)$.

| Part of the sentence | Verdict |
|---|---|
| "scored by log-likelihood ratios" | ✔ correct: the FS match weight. |
| "against NIL" | ✘ **not as stated.** The denominator is $u$, the distribution under "this pair is a non-match", which is a property of the *pair*. NIL is a property of the *article* ($L_a=\emptyset$, i.e. every pair is a non-match). The two coincide only under extra assumptions, see below. |
| "two-threshold rule … (Fellegi & Sunter, 1969)" | ✔ correct, but the three outcomes must be stated, and the middle one ("possible link" = review) needs a meaning in our pipeline. |
| (implicit) how $m, u$ are obtained | Not in FS 1969. Usually EM under conditional independence (Winkler, 1988; Jaro, 1989) or labelled pairs. Say which. |

**When "against NIL" is right.** Suppose an article refers to *at most one*
target, with prior $\pi_c$ for target $c$ and $\pi_0$ for NIL, and the comparison
vectors of all non-matching candidates are independent draws from $u$. Then for
candidate set $C_a$:

$$
\frac{P(c \mid a)}{P(\text{NIL} \mid a)}
= \frac{\pi_c\, m(\gamma_{ac}) \prod_{c'\ne c} u(\gamma_{ac'})}{\pi_0 \prod_{c'} u(\gamma_{ac'})}
= \frac{\pi_c}{\pi_0}\cdot\frac{m(\gamma_{ac})}{u(\gamma_{ac})}.
$$

The other candidates cancel, so the FS ratio plus the log prior odds *is* the log
posterior odds of $c$ against NIL. This is a useful result, but our task breaks both
assumptions: an article may link to several targets (one *describes*, several
*mentions*), and candidates are nested (if $a$ is about $\tau$, the comparison
vector of $\tau$'s episode is not $u$-distributed). So "against NIL" should not be
the general claim.

**Two further points the methods section should carry.**

- **$u$ is conditional on blocking.** The date window and the spatial shortlist
  select non-matches that are close in time and space, so $u$ must be estimated on
  the blocked candidate pairs, not on random pairs (Murray, 2016). Otherwise time
  and place weights are inflated.
- **The review band is not a role.** It is tempting to map "possible link" to
  *mentions*. That conflates uncertainty about *whether* with the question of
  *how* an article refers to an event. Roles are a separate decision (§5.4).

**Proposed wording.**

> For each candidate pair $(a,c)$ we compute a comparison vector $\gamma_{ac}$ and
> score it by the log-likelihood ratio $w_{ac} = \log m(\gamma_{ac})/u(\gamma_{ac})$,
> where $m$ and $u$ are the distributions of $\gamma$ among matching and
> non-matching pairs (Fellegi & Sunter, 1969). A pair is linked if
> $w_{ac} \ge T_{\text{upper}}$, rejected if $w_{ac} \le T_{\text{lower}}$, and
> referred for review otherwise; an article with no linked pair is NIL. If an
> article refers to at most one target, $w_{ac}$ plus the log prior odds equals the
> log posterior odds of $c$ against NIL.

## 3. Architecture

![Linker overview](figures/linker_overview.png)

*Figure: the seven steps, each with what it produces for one (made-up) article about Cave City; which steps run once per article and which once per article–candidate pair. Below: how a name is resolved per candidate (3a → 3b), where a weight comes from (measured time row, §3.5), and the two comparison groups behind the episode and tornado scores (§3.6). Source: [`figures/linker_overview.svg`](figures/linker_overview.svg), drawn by [`scripts/figures_linker_overview.py`](../scripts/figures_linker_overview.py).*

```
article a
  │ 1 blocking ─ K1 date window on t_a (−14/+3 d) ∪ K2 dates stated in the text
  │              ∪ K3 prominent place (+ year, or a retrospective cue) ∪ K4 copies (§3.1)
  ▼
candidates C_a ⊂ E ∪ T
  │ 2 evidence extraction (reference-blind: reads the article only)
  │     time expressions · place names · spatial relations · facts · framing
  │ 3 grounding (§3.3)
  │     3a lookup, per article: every namesake and route candidate of each name, k(p)
  │     3b resolution + measurement, per pair: nearest namesake to G_c; distance, crossing, gap
  │ 4 comparison: raw values → bins (§3.4)
  ▼
comparison vectors γ_ac  (one block per evidence family, §4)
  │ 5 scoring  w_ac = Σ_k log m_k/u_k + log prior odds   (§3.5, §5.1)
  │ 6 decision episode level → descent to tornado level (§5.3) → NIL
  │ 7 role: describes / mentions (§5.4); wire copies and same-source edits share links (§5.6)
  ▼
L_a, with every weight recorded
```

Extraction is **reference-blind** on purpose: what the text says is recorded once,
independently of the candidates, so it can be audited and annotated on its own.
Grounding is **reference-aware** in its second half: the question is not "where
is Midway?" but "is there a Midway near this track?", which is what made the
current linker precise. Its first half, the lookup, still needs only the article.

### 3.1 Step 1: Blocking

**What it does.** Blocking chooses, per article, the candidates the later steps
see. It is *candidate generation* in entity linking and *blocking* or *indexing*
in record linkage (Christen, 2012; Papadakis et al., 2020).

**Why it matters.**

1. **Size.** 19,662 tornadoes against hundreds of thousands of articles is
   billions of pairs. The date window removes 99.5% of them.
2. **It sets the recall ceiling.** A true pair blocked out can never be linked.
   Blocking is therefore tuned for recall and leaves precision to the scorer. In
   entity linking, candidate generation matters about as much as
   disambiguation (Hachey et al., 2013).
3. **It conditions $u$.** The wrong candidates that survive are close in time by
   construction, so $u$ is estimated on the blocked pairs (Murray, 2016; §2).

**How it is judged.** *Pair completeness* (PC, the share of true pairs that
survive), *reduction ratio* (RR, the share of all pairs removed), and candidates
per article.

**Measured, 2026-11-18.** On the 1,315 strong and medium silver news pairs with a
date (cited news only, one row per article–tornado pair), and episodes from
stage 15:

| | value |
|---|---|
| PC of the −14/+3 d window alone | **0.664** |
| RR of the window | 0.995 |
| candidates per article in the window | median 15 episodes / 95 tornadoes; p90 34 / 261 |
| lag, article − tornado | median 4 d, p75 71 d, p90 740 d |

| lag band | share of silver pairs |
|---|---|
| more than 3 days before | 0.8% |
| 0–3 d | 47% |
| 4–14 d | 20% |
| 15–365 d | 18% |
| more than a year | 14% |

Wikipedia editors cite retrospectives and follow-ups more than the corpus
contains them (corpus *describes* coverage has a median lag of 2 d,
[news_time_report](../outputs/news_time_report.md)), so 0.664 is pessimistic for
the corpus. The tail itself is real.

**Design: a disjunction of keys.** A candidate is admitted if any key admits it
("indexing by disjunctions", Murray 2016):

| key | admits | catches |
|---|---|---|
| **K1** publication window | episodes whose time span overlaps $[t_a - 14\,\text{d},\ t_a + 3\,\text{d}]$ | ordinary coverage |
| **K2** stated dates | episodes on a full date in the text (±1 d); month + year or "N years ago" only together with a place of the tornado | dated anniversaries and retrospectives |
| **K3** prominent place | tornadoes whose places or counties occur in the headline, dateline or first 100 words, **if** the text states the tornado's year **or** carries a retrospective cue (*anniversary*, *years/months ago/after/later*, *rebuild*, *recover*, *remember*, *memorial*) | follow-ups and anniversaries without a date |
| **K4** copies | each verbatim or syndicated copy gets the union of its group's candidates | consistency across wire copies |

Rules: K1 uses the episode's span, since some episodes run over several days, with
times from `hazard_episodes`, not DAT. Blocking works on episodes, which are then
expanded to tornadoes. Toponyms never *remove* candidates here; they are evidence
for the scorer. Each pair records the keys that admitted it (`block_keys`), and
$m$ and $u$ are estimated per key. An empty block is NIL with reason
`empty_block`, apart from NIL decided by the scorer.

**What the keys add** on the 442 silver pairs outside the window (386 with ≥ 50
words of body text):

| key | caught | with body | headline only |
|---|---|---|---|
| K2: full date ±1 d | 46% | 51% | 9% |
| K2 incl. month/year + place | 60% | 66% | 14% |
| K3 with stated year | 47% | 51% | 14% |
| K2 ∪ K3 with year | 64% | 71% | 18% |
| … ∪ K3 with a retrospective cue | 79% | | |
| … ∪ K3 always | 92% | 96% | 61% |

| blocking | PC | extra cost |
|---|---|---|
| K1 | 0.664 | — |
| K1 ∪ K2 ∪ K3 with year | 0.881 | K3 with year: median 14, p90 62 tornadoes |
| **K1 ∪ K2 ∪ K3 with year or cue (proposed)** | **0.930** | median 131, p90 447 tornadoes, for cued articles only |
| K1 ∪ K2 ∪ K3 always | 0.973 | median 131, p90 447 tornadoes, for nearly every article |

K3 without a condition would roughly triple every article's candidate list with
old namesake tornadoes; conditioning it on a year or a cue keeps most of its gain
(0.93 against 0.97) and puts the cost only where an article looks back.

**What remains uncaught** is mostly silver noise: articles Wikipedia cites for a
side fact rather than about the tornado ("Weather Channel rolls out its winter
storm names", "The year in weather 2022", "Two New Plywood Mills Planned"). These
should end up NIL or *mentions*, so the true PC is higher. Real misses: a place
only deep in the body ("Victim dies 73 days after tornado") and texts naming none
of the tornado's places. Headline-only articles (56 of 442) are the weak spot,
a text-retrieval gap rather than a blocking one.

**Caveats.** K3 was approximated with each tornado's `places_matching` plus
counties, not yet with the namesake/distance lookup of §4.2a; for the question
"does the true tornado get in" the two should agree closely. The check is
`blocking_keys.py`, a scratch script, not yet a stage.

### 3.2 Step 2: Extraction

**What it does.** Extraction reads one article and records, in a fixed schema,
what the text says about *when*, *where* and *how bad*, without looking at any
candidate. The result is the article's **evidence record**. Everything after it
works on that record, never on the raw text again.

**Event frames, not a bag of facts.** Many articles speak of more than one
tornado ("Sunday's tornado killed 2 … the 2011 tornado that hit the same town
killed 158"). In one flat bag, "2", "158", "Sunday" and "2011" mix. So the record
is a list of **frames**, one per tornado or outbreak the article refers to, each
with its own time, places, relations and facts. This is template filling as in
the MUC evaluations (Grishman & Sundheim, 1996), and it matches $L_a$ being a
*set*: each frame can link on its own.

| part of a frame | extracted | used in |
|---|---|---|
| time | time expressions normalised against $t_a$ (TIMEX3-style): "Sunday night", "March 14", "10 years ago", "around 7 p.m." | `date`, `clock`, `lag` levels; key K2 |
| places | every place name, with its surface (headline, dateline, lede, body, caption) and whether it names the tornado ("the Mayfield tornado") | `place`, `state`; key K3 |
| relations | figure – spatial indicator – ground, with ISO-Space role (source, midpoint, goal, path), distance and direction | the geometric tests (§4.2b) |
| facts | numbers with qualifier ("at least", "about"), scope (this tornado, the storm system, a state) and status ("preliminary EF-2") | `deaths`, `injuries`, `rating`, `wind`, `length`, `width` |
| salience | headline presence, share of the text, order of frames | the role decision (§5.4) |

Per article, on top of the frames: **framing**, one of event report, follow-up or
anniversary, forecast or outlook, explainer, not about a tornado (sport,
metaphor). Every extracted value keeps its **span** (character offsets) and the
**extractor version**, so it can be checked against the text.

**Why a separate, reference-blind step.**

1. **Reading errors and matching errors become separable.** A small annotated
   sample measures extraction on its own; without it, a wrong link cannot be
   blamed on either.
2. **Contradiction needs open-world reading.** Stage 31 only asks whether a
   candidate's own place names occur in the text. That can confirm a candidate,
   never count against it: a headline town 300 km from the track is invisible to
   it. An extraction that records every place makes "a prominent place far from
   the track" evidence.
3. **The comparisons need qualifiers.** The yes/no checks of today
   (`fatalities_match`) cannot separate "at least 2", "2 across the state" and
   "2 in 2011"; the levels of §4.3 can, if extraction supplies them.
4. **Relations do not exist otherwise.** "Crossed Highway 167 and lifted 3 miles
   NE of Y" has to be parsed into roles before it can be tested on a track.
5. **Cost.** Once per article, not once per pair (hundreds per article), which
   matters where an LLM does part of the work. Cached by text hash and
   extractor version.
6. **NIL starts here.** An explainer or an outlook has no event frame; telling
   them apart is reading, not matching.

*Reference-blind* means no knowledge of **this article's candidates**, not no
knowledge at all: recognising place names against the whole US gazetteer is
fine.

**How to build it.**

- **Rules** for frequent, safe patterns. Most exist in `text/linking.py` (dates,
  weekdays, "N years ago", EF ratings, death counts) and gain qualifiers and
  scope.
- **Gazetteer place recognition** over all GNIS names with the capitalisation
  rule of today, applied to the article alone. The lede is defined by word count,
  since many bodies have no blank-line breaks (§7).
- **An LLM** on the local vLLM server for what rules do badly: splitting the text
  into frames, relations, scope and qualifiers, framing. It fills the schema and
  must quote its spans; a quote not found in the text is rejected. Prompts read
  like an annotation guideline, the approach GoLLIE showed to work (Sainz et al.,
  2024).
- **Evaluation** on about 100 hand-annotated articles, per field, together with
  the codebook v2 work (same annotators, same viewer).

**Literature by part.**

| part | key work |
|---|---|
| time | TimeML / TIMEX3 (Pustejovsky et al., 2003); HeidelTime (Strötgen & Gertz, 2013); TempEval-3 (UzZaman et al., 2013) |
| places | Leidner (2007); Gritta et al. (2018, 2020); survey and benchmark of 27 methods: Hu et al. (2023) |
| relations | Talmy (1983); Kordjamshidi et al. (2011); SpaceEval / ISO-Space (Pustejovsky et al., 2015); Stock et al. (2022) |
| facts from crisis news | Tanev, Piskorski & Atkinson (2008): victim counts from news, aggregated over reports; Wang & Stewart (2015) |
| frames | MUC template filling (Grishman & Sundheim, 1996) |
| certainty, forecasts | FactBank: events presented as happened, possible or not (Saurí & Pustejovsky, 2009) |
| LLM extraction | GoLLIE (Sainz et al., 2024) |

**Read first:** Gritta, Pilehvar & Collier (2020), which also defines what counts
as a place mention (metonymy such as "Moore rebuilt", places used as adjectives)
and is a template for our annotation guideline; SpaceEval (Pustejovsky et al.,
2015) for relations; Strötgen & Gertz (2013) for normalising time against the
publication date. Fourth, closest to our domain: Tanev et al. (2008).

### 3.3 Step 3: Grounding

**What it does.** Grounding ties the evidence record to the world. It has two
halves, and only the second one looks at the candidate.

**3a Lookup — once per article, candidate-independent.** For each name in the
evidence record, list everything it *could* mean:

- every gazetteer namesake of a place name, restricted to the stated state if
  the text gives one ("Midway, Ky."), with their count $k(p)$;
- every route a road name could be ("Hwy 9" → US-9, SH-9, county roads 9), and
  likewise for rivers, lakes and landmarks;
- names with no entry at all, recorded as such.

The result is cached with the evidence record and can be audited like it. Dates
need no lookup: they are already normalised against $t_a$ in step 2.

**3b Resolution and measurement — once per pair** of an event frame and a
candidate $c$:

- **Resolution:** which of the looked-up readings does each name mean *if $c$
  is the event*? Which Midway, which "Highway 167", which county.
- **Measurement:** given that referent and the candidate's track $G_c$, what is
  the raw value? A distance, whether the track crosses the road, a time gap.

The split keeps the cost low: the gazetteer is searched once per article, and per
pair only a nearest-neighbour query among the $k$ looked-up readings remains
(median 95 tornadoes per article, §3.1). Step 4 bins the raw values into levels;
grounding only measures.

**Why it is needed.**

1. **Most places share their name.** GNIS (our cached file, checked 2026-11-18)
   has 190,921 populated places under 104,954 distinct names. One name in five
   is shared, but **56% of places carry a shared name**, and 15% share it with
   another place in the same state. Most shared: *Midway* (236), *Fairview*
   (235), *Oak Grove* (183).
2. **Text and reference are in different terms.** "3 miles northeast of Y" has
   to become a test on a line in coordinates.
3. **Vagueness and data quality are handled here.** How close counts as "near",
   and how much slack a straight SPC line gets against a surveyed polygon, are
   tolerances of this step.
4. **"Untestable" stays apart from "fail".** No such road near the candidate, or
   a polygon without direction, is *untestable*, not *fail*; otherwise gaps in
   our data count against a candidate.

**Resolution depends on the candidate.** A general geoparser resolves each name
once, from the text: it would have to pick one of 236 Midways before knowing
which tornado the article is about. Here the lookup is per text, but the choice
is made per candidate, to the nearest
namesake in the stated state. The candidate is the strongest context available,
and general resolvers are weakest on small, ambiguous local places (Gritta et
al., 2018), which tornado coverage is full of.

This is optimistic by design: the nearest of $k$ namesakes lands near *some*
track by chance when $k$ is large. Grounding does not correct for that; it
records $k(p)$, and $u$ is estimated per commonness band (§4.2a), so closeness
of *Midway* counts for little and closeness of a rare name for much.

Two consistency rules from the toponym-resolution literature:

- **One sense per discourse** (Gale, Church & Yarowsky, 1992): within a
  candidate, every mention of a name resolves to the same referent.
- **Spatial minimality** (Leidner, 2007): when several names are ambiguous
  together, prefer the reading that keeps them close. Resolving all of them near
  the same track does this automatically.

**What is looked up (3a) and measured (3b).**

| item | 3a lookup (per article): footprint and source | 3b raw value (per pair) | tolerance |
|---|---|---|---|
| town | all namesakes: point with radius $\sqrt{\text{land area}/\pi}$ (Census gazetteer), or a Census place polygon | nearest namesake: distance to track minus radius minus half path width | — (binned in step 4) |
| county, state | IEM county polygons (cached), state polygons | intersects / distance | — |
| road | TIGER/Line, matched on a normalised route ("I-40", "US 412"; "Hwy 9" → every route numbered 9) | nearest route: intersects / share of the track along it | half path width + geometry quality |
| river, lake | GNIS points, NHD lines | as road | as road |
| landmark | OSM (GNIS no longer holds schools, churches, parks) | distance | as town |
| relation | — (built from the grounds above) | pass / near-miss / fail / untestable | the relation's vagueness, widened by geometry quality |
| time of day | — (normalised in step 2) | track's local time: gap to $[s_\tau, e_\tau]$ | — |
| outlet | outlet's home location | same state / distance to track | — |

The tolerance for "near" starts from empirical work on nearness (Worboys, 2001;
Hall & Jones, 2008) and is then calibrated on the silver set.

**Output per article (3a):** for each name its readings and $k$. **Output per
pair (3b):** for each item the chosen referent (GNIS or TIGER id), the raw
value, the test result, the tolerance used and $k$. The chosen referent makes
every placement checkable.

**Literature by part.**

| part | key work |
|---|---|
| resolving place names | Leidner (2007): heuristics (population, spatial minimality, one sense per discourse); Gritta et al. (2018): resolvers compared, and where they fail; Speriosu & Baldridge (2013); Gritta, Pilehvar & Collier (2018): maps as context ("Which Melbourne?") |
| local news, local names | Lieberman, Samet & Sankaranarayanan (2010): local lexicons, the places a local paper's readers know |
| one sense per discourse | Gale, Church & Yarowsky (1992) |
| vague relations | Worboys (2001); Hall & Jones (2008); Hall, Smart & Jones (2011) |
| what to test | the ISO-Space roles of step 2 (Pustejovsky et al., 2015) |

**Read first:** Gritta et al. (2018), *What's missing in geographical parsing?*,
the case for resolving per candidate; Lieberman et al. (2010), local news and
local names, i.e. our outlet-locality idea worked out; Worboys (2001), what
"near" means empirically. Leidner (2007) is the reference for the heuristics.

### 3.4 Step 4: Comparison

**What it does.** Comparison puts each raw measurement from step 3 into one of a
few **bins** (the "levels" of record linkage). The bins of one pair, in a fixed
order, are its comparison vector $\gamma_{ac}$. Nothing else happens here; the
weights come in step 5.

**An example** (made up). Published Tuesday, March 16:

> *Tornado tears through Cave City.* The tornado touched down Sunday night,
> crossed Highway 167 and killed two people.

Two candidates from the same outbreak survived blocking:

- **τ₁:** March 14, track right past Cave City, crosses Hwy 167, 2 deaths;
- **τ₂:** March 14, track 40 km away, does not cross Hwy 167, 0 deaths.

Step 3 measured:

| | τ₁ | τ₂ |
|---|---|---|
| days between tornado and article | 2 | 2 |
| Cave City → track | 0.5 km | 40 km |
| track crosses Hwy 167? | yes | no |
| deaths: article says 2, record says | 2 | 0 |

The bins, fixed in advance:

| row | bins |
|---|---|
| time | 0–3 days · 4–14 days · later |
| town | on the track · within 5 km · within 25 km · farther |
| road | crosses · misses |
| deaths | match · close · contradict · not stated |

So the two candidates become:

- **τ₁ →** (0–3 days, on the track, crosses, match)
- **τ₂ →** (0–3 days, farther, misses, contradict)

Time does not tell them apart (same day); town, road and deaths do.

**Why bins, not raw numbers.** Step 5 learns one weight per bin from labelled
pairs. With three or four bins per row, the roughly 1,300 silver pairs give
enough examples for every bin; with raw kilometres they would not. Bins also give
"not stated" a place of its own. Cut points are chosen once on a development
split, never on the evaluation set.

**Two kinds of "nothing".**

- **The article is silent** (no death toll): a bin of its own, *not stated*. It
  carries information, because articles about killer tornadoes mention deaths
  more often.
- **Our data is silent** (no road data near the track, no DAT wind): the row is
  *skipped* for that pair. It adds nothing, so gaps in our reference data never
  count against a candidate. This is how fastLink treats missing values
  (Enamorado et al., 2019).

**The rules that make it work on real articles.**

1. **Many names, fixed rows.** An article names anything from 1 to 30 places,
   but the vector has a fixed length. So names are summarised into fixed rows:
   the best bin of the headline or "the X tornado" name, the best bin in the
   lede, how many body names lie near the track (0 / 1 / 2+), how many lie far
   from it (0 / 1+). Relations become counts of pass / near-miss / fail. Each
   name is first resolved to its best reading, then summarised (the pattern of
   Monge & Elkan, 1996).
2. **Some bins depend on context.** A bin can be paired with what it depends on:
   the rating bin with the publication lag (ratings are preliminary until the
   survey), "deaths not stated" with the record's death count, a relation's bin
   with geometry quality $q$, the town bin with the name's commonness $k(p)$.
3. **Article-only features are not compared.** Whether the article is an
   explainer, a forecast or a sports report is the same for all its candidates.
   It goes into the NIL prior $\pi_0(a)$ (§5), not into $\gamma$.
4. **Episodes and tornadoes use the same rows.** For an episode the reference
   values are combined: all its tracks, the sum of its deaths, its date range.
   The descent to a tornado (§5.3) adds a few rows that compare a tornado with
   its siblings ("the only one that crosses Hwy 167").

**A check on "silence".** In the 1,327 silver news articles with body text,
deaths are mentioned in 49% of articles about tornadoes that killed no one
(n = 609), 65% for 1–4 deaths (350) and 66% for 5 or more (368). The ratings
are mentioned more often the later the article: 36% on day 0–1, 54% after 30
days. So *not stated* is real but weak evidence, and the death bins must
compare numbers ("2 killed", "no one was killed"), not just the word. These are
crude regex counts on Wikipedia-cited articles.

**Literature.**

| part | key work |
|---|---|
| the comparison vector and its agreement patterns | Fellegi & Sunter (1969) |
| bins between "agree" and "disagree" | Winkler (1990) |
| bins, missing values, estimation at scale | Enamorado, Fifield & Imai (2019), fastLink |
| modelling *how* true matches disagree | Copas & Hilton (1990) |
| fields with many values: best match per value, then summarise | Monge & Elkan (1996) |
| rows that depend on each other | Larsen & Rubin (2001) |

**Read first:** Enamorado et al. (2019), for how bins and missing values work in a
modern system; Copas & Hilton (1990), who treat disagreement as the result of how
records (for us: reports) are made, which is our view of facts.

### 3.5 Step 5: Scoring

**What it does.** Scoring gives every bin a **weight** and adds up the weights of
a pair's bins. A bin's weight says how much more often it occurs among correct
pairs than among wrong ones:

$$
\text{weight} = \log \frac{m}{u}, \qquad
m = P(\text{bin} \mid \text{correct pair}), \quad
u = P(\text{bin} \mid \text{wrong pair}).
$$

Common for correct pairs and rare for wrong ones gives a positive weight;
the reverse, negative; equally common, about 0. This is the Fellegi–Sunter
weight (§2).

**A measured example: the time row.** 873 silver news articles, each against all
episodes of its −14/+3 day window (873 correct pairs, 15,594 wrong ones; checked
2026-11-18). Weights in log₂, so +1 means "twice as likely to be correct".

| time bin | m (correct) | u (wrong) | m / u | weight |
|---|---:|---:|---:|---:|
| 0–1 days | 42% | 11% | 3.8× | +1.9 |
| 2–3 days | 28% | 13% | 2.3× | +1.2 |
| 4–7 days | 19% | 25% | 0.8× | −0.3 |
| 8–14 days | 10% | 35% | 0.3× | −1.8 |
| before the event (−3…−1 d) | 0.2% | 17% | — | too few |

An article published the day after is 3.8 times more likely to belong to that
episode than to another in its window. The last row holds 2 of 873 correct pairs:
too few to trust, so such bins are smoothed with a pseudo-count or merged with a
neighbour. The table covers the date window only; pairs found by the stated-date
and place keys (K2, K3) have longer lags and get their own *later* bins.

**Where $m$ and $u$ come from.**

- **$m$ from the silver links:** for these articles we know the tornado, so we
  count where the correct pairs fall.
- **$u$ from all other candidates in the block:** almost every candidate is
  wrong (one right against a median of 15 episodes per article), so $u$ needs no
  labels.
- **The trap:** $u$ must be measured on the *blocked* candidates, not on random
  tornadoes. A random tornado is usually years away from the article, and time
  would look far stronger than it is (Murray, 2016).
- **Without labels**, $m$ can be estimated by EM, which treats all blocked pairs
  as a mixture of two groups (Winkler, 1988; Jaro, 1989). We have labels, so EM
  is a cross-check (§5.2).

**Adding up.** The score of a pair is the sum of its row weights,
$w_{ac} = \sum_k \log m_k/u_k$. Then the **prior** is added: how likely a
candidate is to be correct before the article is read (killer tornadoes are
covered more, §4.3). Score plus log prior odds gives log odds, which step 6
turns into link, review or reject. Every row's weight is stored with the pair,
so a link can be explained row by row.

**One catch: rows that say the same thing.** Adding is right only if the rows are
independent evidence. "Cave City on the track" and "crossed the highway in Cave
City" partly say the same, and adding both counts it twice. Such rows are merged
into one combined row with its own $m$ and $u$. As a check, a logistic
regression on the same bins should give similar weights; where it does not, rows
are double-counting (§5.1).

**Literature.**

| part | key work |
|---|---|
| the weight $\log m/u$ and why it is optimal | Fellegi & Sunter (1969) |
| $u$ measured inside the block | Murray (2016) |
| $m$ and $u$ without labels (EM) | Winkler (1988); Jaro (1989) |
| everything in one working system | Enamorado, Fifield & Imai (2019), fastLink |

**Read first:** Enamorado et al. (2019), the clearest modern account of $m$, $u$
and EM; Murray (2016), short, and the source of the blocking trap.

### 3.6 Step 6: Decision

**What it does.** Step 5 gave every candidate a score; step 6 turns the scores
into the article's links $L_a$, or NIL. It does so in two moves: first decide on
the **episode**, then **descend** to a tornado if the evidence singles one out.

Both moves use the recipe of step 5 (bin each row, look up the bin's weight, add
up). What differs is what the article is compared with, and which wrong pairs
the weights are learned from.

**Move 1: the episode score — "is this the right outbreak?"** The article is
compared with the episode's combined values. Continuing the Cave City example
(§3.4), with τ₁ and τ₂ in an episode ε of 12 tornadoes:

| row | article says | compared with the episode's … |
|---|---|---|
| time | published Tue, Mar 16 | first day (Mar 14) → 2 days |
| town | Cave City | nearest of its 12 tracks → 0.5 km |
| road | crossed Hwy 167 | does *any* track cross it? → yes |
| deaths | 2 killed | total of 5 → consistent lower bound |

Weights: $m$ from silver articles against their own episode; $u$ from the same
articles against the other episodes of their block (§3.5). Those wrong pairs are
other outbreaks, usually far away, so "a town on a track" is rare among them and
weighs a lot.

| row | bin | weight |
|---|---|---:|
| time | 2–3 days | +1.2 (measured, §3.5) |
| town | on a track | +4.0 |
| road | crosses | +3.0 |
| deaths | lower bound | +1.0 |
| **episode score** | | **+9.2** |

The score is compared with two thresholds:

```
   reject          review          link
───────────┼───────────────────┼───────────►  score
        T_lower             T_upper
```

Above $T_{\text{upper}}$ (say +6): link to ε. Below $T_{\text{lower}}$: reject.
In between: review (the annotation viewer, or an LLM adjudicator whose verdicts
are themselves checked).

**Move 2: the tornado score — "which tornado in this outbreak?"** Only inside a
linked episode, once per tornado, against that tornado's own values:

| row | τ₁ | τ₂ | τ₅ |
|---|---|---|---|
| Cave City → its track | 0.5 km | 40 km | 3 km |
| crosses Hwy 167 | yes | no | no |
| deaths (article: 2) | 2 | 0 | 0 |
| "around 7 p.m." | 6:52 p.m. | 4:10 p.m. | 7:20 p.m. |

Lag and state are gone: they are the same for all siblings. Weights: $m$ from
silver articles against their true tornado; $u$ from the same articles against
the **siblings** of their true tornado. Those wrong pairs are neighbours, often
nearby, so "town within 5 km" is common among them and earns less than at the
episode level, while "crosses the road" and "deaths match" separate siblings.
**The same bin gets a different weight at each level, because the comparison
group differs.**

| row | τ₁ | τ₂ | τ₅ |
|---|---:|---:|---:|
| town | +2.5 | −1.5 | +0.5 |
| road | +3.0 | −1.0 | −1.0 |
| deaths | +2.0 | −2.0 | −2.0 |
| time of day | +1.0 | −1.0 | +1.0 |
| **tornado score** | **+8.5** | **−5.5** | **−1.5** |

With $T_{\text{descend}}$ = +4 only τ₁ passes, and the link moves from ε to τ₁.
Weights other than time are made up for the example.

**The outcomes.**

- **One tornado passes:** link to it (Cave City → τ₁).
- **None passes:** the link stays at the episode ("Storms across Arkansas kill
  5" names no town or road that singles out a tornado).
- **Several pass:** link to each ("twin tornadoes hit Cave City and
  Batesville"). Each tornado is tested on its own against its siblings, so twins
  do not split the evidence (§5.3).
- **Never a tornado and its own episode together:** when a tornado is linked,
  its episode is dropped, since the tornado says more ($L_a$ is an antichain).
- **No episode linked:** the article is **NIL**.

**How the thresholds are set.** On the silver links, and later the annotated
sample, for the error rates we accept: $T_{\text{upper}}$ so that, say, at most
5% of links are wrong; $T_{\text{lower}}$ so that at most 5% of correct pairs are
rejected (Fellegi & Sunter, 1969; error rates at a threshold as in Belin &
Rubin, 1995). What falls between is the review band; stricter rates mean more
review, and the report states how many pairs went there. The review band is the
"reject option" of classification, which is optimal when the evidence is in
between (Chow, 1970). $T_{\text{descend}}$ is set the same way, on silver
articles whose tornado is known.

**Why episode first.**

- **Many articles are about the outbreak, not one tornado.** Episode first gives
  them a correct place to land instead of forcing a guess.
- **The strong evidence works at episode level.** Time and the main town find the
  outbreak; telling siblings apart needs the finer evidence: relations, time of
  day, facts. That is where the relational cues should pay off (§4.4).
- **How hard the descent is varies.** 53% of all episodes hold one tornado, so
  the descent is trivial for them. The silver articles' episodes hold a median
  of 29 tornadoes (p90 131), and only 3% hold one: the silver set is biased to
  large outbreaks and tests the hard case (checked 2026-11-18).

**What it replaces.** The rule `LINK_HAZARD_MARGIN = 1.4` ("the best tornado
must score 1.4× the second") becomes the tornado score against a threshold set
on labels.

**Literature.**

| part | key work |
|---|---|
| link / review / reject, thresholds from error rates | Fellegi & Sunter (1969) |
| estimating error rates at a threshold | Belin & Rubin (1995) |
| the review band as a reject option | Chow (1970) |
| descend only with enough evidence | Silla & Freitas (2011), hierarchical classification |
| NIL in entity linking | Hachey et al. (2013) |

**Read first:** Belin & Rubin (1995), how to know the error rate at a threshold,
which setting $T_{\text{upper}}$ needs; Chow (1970), six pages, why "review" is
the optimal answer for evidence in between.

### 3.7 Step 7: Role and copies

**What it does.** Step 6 decided *which* targets an article is linked to. Step 7
does two small jobs after that: give each link a **role** (does the article
*describe* the event, or only *mention* it?), and let **copies** of the same
story share their links.

#### 7a Role: describes or mentions

**An example** (made up):

> **One month after Cave City, families still wait for FEMA aid**
> *A month after the March 14 tornado killed two people in Cave City, …
> [eight paragraphs on Cave City] … Meanwhile, storms brought tornadoes to North
> Texas again on Tuesday night.*

| link | where it appears | role |
|---|---|---|
| τ₁ Cave City | headline, lede, 8 of 9 paragraphs | **describes** |
| Texas episode (last Tuesday) | one sentence at the end | **mentions** |

Both links are certain, and still their roles differ. That is why the role is
decided apart from the link: the review band means "not sure *whether*", the
role means "how much the article is *about* it" (§2).

**How the role is decided.** Rules first, from the codebook:

1. **Salience:** is the target in the headline or lede, and what share of the
   text is about it? Headline or lede plus most of the text → *describes*; a
   passing sentence → *mentions*.
2. **Framing:** a forecast published before the tornado → *mentions* (damage
   that has not happened cannot be described); an anniversary piece *describes*
   its original event.
3. **Competition:** with several linked targets, usually at most one is the main
   subject. An article on several tornadoes of one outbreak *describes* the
   episode (codebook).

Once the annotated sample exists, a small classifier on the same signals
replaces or checks the rules.

**Why it is needed.** Users want different sets: "articles *about* the Cave City
tornado" (describes) or "every article that *touches* it" (plus mentions).
Coverage counts that include mentions inflate small events name-checked in big
stories.

#### 7b Copies share links

**An example.** One AP story, *"Tornadoes rake 2 Oklahoma cities, killing 2 and
injuring 29"*, is printed by 108 outlets. Steps 1–7 run **once**, on a
representative copy; the others get the same links and roles.

**How common copies are.** Media Cloud event stories (checked 2026-11-18):
110,438 stories under 48,741 distinct headlines, 2.3 prints per headline, and
66% of stories have at least one identical-headline copy.

**Why it is needed.**

- **Consistency:** copies of one text must not get different links by chance.
- **Fair counts:** counted per print, one AP story would weigh a hundredfold in
  evaluation and statistics. We count distinct stories.
- **Work:** fewer than half the articles need linking.

**The catch: the same headline is not always the same story.** 3.6% of the copy
groups span more than 30 days (4,682 stories). *"Trump surveys tornado damage…"*
spans 1,902 days and *"Tornadoes rake 2 Oklahoma cities…"* 1,529 days: old wire
stories re-dated by websites. One group is the boilerplate headline
*"chevron-right"* (96 stories). Hence the rule:

- share links only among copies published **within ±3 days** of the
  representative (95% of the groups fit);
- where bodies exist, also require text overlap (the shingle containment used
  to match cited news against LexisNexis, [methods_wikipedia.md](methods_wikipedia.md));
- copies outside the window are linked on their own.

**Partial copies.** A local paper runs the AP text and adds a local paragraph
(stage 25 edit groups). It inherits the shared links, and its own paragraph may
add a *mentions* link.

**Literature.**

| part | key work |
|---|---|
| is this event the article's main subject? | Liu, Xiong, Mitamura & Hovy (2018), event salience |
| the same question for entities | Dunietz & Gillick (2014) |
| forecasts and hypotheticals are not facts | Saurí & Pustejovsky (2009), FactBank |
| finding copies by shingles | Broder (1997) |
| how newspapers reuse wire copy | Clough, Gaizauskas, Piao & Wilks (2002), METER |

**Read first:** Liu et al. (2018), whose salience signals (position, frequency,
relation to other events) are close to our rules; Clough et al. (2002), on what
"copy" means in news, from verbatim to rewritten to partly derived.

## 4. Evidence families

Each family yields one block of $\gamma_{ac}$. The table at the end of the section
says which decision each family is expected to help.

### 4.1 Time

| feature | comparison | notes |
|---|---|---|
| publication lag $t_a - s_c$ | density, not a window | $m$: sharp peak at 0–3 d (median 2 d for *describes*, [news_time_report](../outputs/news_time_report.md)), long tail, anniversary bumps at 1, 5, 10 y. $u$: roughly flat over the block. |
| stated date | resolved against $t_a$ ("Sunday night", "March 14", "last week") | TimeML/TIMEX3 normalisation (Pustejovsky et al., 2003; HeidelTime, Strötgen & Gertz, 2013). Levels: same convective day / ±1 d / contradicts / none. |
| stated time of day | "shortly after 7 p.m." vs $s_\tau$ | weak at episode level, strong *within* an episode: tornadoes of one outbreak are hours apart. |
| retrospective framing | "one year after", "years ago" | changes the lag model, not a separate link type. |

### 4.2 Place

Place evidence comes at three levels of precision, and they need different machinery.

#### (a) Toponyms

Tornadoes are named after the town they hit hardest (*the Joplin tornado*, *the
Mayfield tornado*), and news headlines follow that convention. Two consequences:

- **The naming pattern is its own feature.** "the ⟨Place⟩ tornado", "⟨Place⟩
  twister", a dateline place: these name the *subject*, not context. Levels:
  named-as-tornado-name / headline / dateline / lede / body. That generalises the
  current position weights.
- **Turn place matching into distance.** For each place name $p$ in the article and
  candidate $c$, take $d_c(p) = \min$ over $p$'s homonyms (in the stated state, if
  any) of the distance to $G_c$. Then $m(d)$ is concentrated within the damage
  width plus a few km, and $u(d)$ is the chance that *some* place called $p$ lies
  that close to an unrelated track in the block. **The IDF weight becomes the $u$
  probability:** *Midway* (172 hazards) has a high $u$, *Cushman* a tiny one,
  estimated from the gazetteer, not tuned. It also handles the town that lies
  26 km off the track, which the present 25 km list drops or keeps all-or-nothing.

Counties and states are coarser grounds of the same kind; a *contradicting*
state (the article says Arkansas, the track is in Oklahoma) is strong negative
evidence and should have its own level.

Literature: toponym recognition and resolution (Leidner, 2007; Gritta et al.,
2018, 2020). Our candidate-restricted variant sidesteps open-world resolution,
which is why it works with a gazetteer and no NER model.

#### (b) Spatial relations (the "location-relational cues")

In the literature these are **spatial relations** or **relative location
descriptions**: a *figure* (trajector) is located relative to a *ground*
(landmark) through a *spatial indicator* (Talmy, 1983; Kordjamshidi et al.,
2011; Stock et al., 2022 detect them in text). A tornado is a moving figure, so the
relevant framework is the *motion event* of ISO-Space, annotated in SpaceEval as a
MOVELINK with mover, trigger, source, midpoints, goal, path and landmark
(Pustejovsky et al., 2015). That maps one-to-one onto how tornado reports talk:

| relation | example | ISO-Space role | geometric test against $G_c$ |
|---|---|---|---|
| touchdown / lift | "touched down near X", "lifted east of Y" | source / goal | start (end) of $G_c$ within $r$ of ground |
| from–to | "from X to Y", "tracked 80 miles from X into Y" | source + goal | both, in this order along $G_c$ |
| crossing | "crossed I-40", "crossed the Tennessee River" | midpoint | $G_c$ intersects buffered ground line |
| along | "moved along Highway 9", "parallel to the interstate" | path | Hausdorff-type distance between $G_c$ segment and the line |
| between | "between X and Y" | — (region) | $G_c$ intersects the region between the two grounds |
| offset | "3 miles northeast of X" | landmark + distance + direction | point at offset, with an angular and distance tolerance, within $r$ of $G_c$ |
| heading | "moved northeast", "headed toward Z" | path direction | bearing of $G_c$ within ±45°; Z ahead of the track |
| containment | "hit downtown X", "in the X subdivision" | landmark | $G_c$ (with width) intersects the ground's footprint |

The vagueness of each relation ("near", "between") is not a nuisance to remove but
part of the model: its tolerance is a *field of applicability* (Hall & Jones,
2008; Hall, Smart & Jones, 2011), widened by geometry quality $q_c$. With a
straight SPC line, "crossed I-40" can still test whether the line crosses I-40 at
all, not where.

**What this needs that we do not have yet.**

- **Line and landmark grounds.** The gazetteer holds GNIS *Populated Place* only.
  Crossing/along tests need roads (Census TIGER/Line: carries route numbers, so
  "Highway 9" can be resolved among US-9, SH-9, county roads near the candidate),
  rivers and lakes (GNIS Stream, Lake as points; NHD for lines), and named
  landmarks. The current GNIS Domestic Names file no longer holds schools,
  churches, hospitals, parks, airports or cemeteries (0 rows each; checked
  2026-11-18), so landmarks come from OSM (or NCES for schools).
- **An extractor** (§3.2). Rule patterns get far for "crossed ⟨road⟩" and "N miles
  ⟨dir⟩ of ⟨place⟩" (Wang & Stewart, 2015 use this style for hazard news); the
  rest (from–to with ellipsis, coreference of "the storm") suits an LLM that
  fills an ISO-Space-like schema `{relation, ground, ground_type, distance,
  direction, order}` on the local vLLM server. Either way it needs a small
  hand-annotated sample to measure extraction on its own.

**Expected value, stated as a hypothesis to test.** Episode-level linking is
mostly settled by time and toponyms. Relations should matter most where those run
out: choosing *which tornado* within an outbreak when two tracks pass the same
town, and keeping articles about a town's *second* tornado apart from its first.
The ablation in §6 tests this; if it holds, it is the paper's main finding about
relational cues.

**A leakage trap.** NWS survey text uses the same vocabulary ("crossed Highway 9
just south of …"), and Wikipedia tornado sections often paraphrase it. Matching
road names between article text and survey text is a cheap proxy for the
geometric test, but on the Wikipedia evaluation set it would measure paraphrase,
not linking. Keep text-to-survey overlap out of the scorer, or report it
separately.

#### (c) Outlet location

$o_a$ has a home market. A local outlet reporting a tornado 600 km away is
possible (wire copy) but less likely. A feature in its own right, coarse.

### 4.3 Facts

The facts in an article are **reports**, not measurements, so the comparison has
to model how they are reported.

| fact | how it is reported | comparison levels |
|---|---|---|
| deaths, injuries | rise over the first days; "at least N"; often totals for the whole storm system (incl. straight-line wind, flooding) or per state | exact / consistent lower bound (stated ≤ true, "at least") / within ±k / contradicts / not stated. Compare against $\tau$, against $\varepsilon$'s sum and against the state subtotal, and keep the best level with its reference. |
| rating | preliminary until the survey is done; "EF-3" can be upgraded | exact / ±1 / contradicts / not stated; $m$ depends on the lag (a rating stated before the survey is less reliable). |
| wind speed | "winds up to 165 mph" | against DAT's `peak_wind_mph` where recorded (ratio levels); otherwise map to EF interval (EF3: 136–165 mph, EF4: 166–200 mph) and compare as rating. |
| path length, width | "on the ground for 80 miles", "a mile wide" | ratio in log space; widths in yards in SPC. |
| property damage | estimates vary wildly, often system-wide | weak; possibly leave out. |

**Silence is evidence, if weak.** Articles about killer tornadoes mention deaths
more often, but not always: 66% for five or more deaths against 49% for none, in
the silver news (§3.4). So "deaths not stated" is its own level, with $m$
depending on the reference value. Treating it as missing at random (the
fastLink default; Enamorado et al., 2019) would throw this away.

**Prominence is a prior, not a comparison.** Killer and high-rated tornadoes
near large towns get far more coverage (news values; Galtung & Ruge, 1965). That
belongs in $\pi_c$ — estimable from the corpus — not in $m/u$, or it is counted
twice.

### 4.4 Which family should help which decision

| family | episode vs other episodes | tornado within episode | NIL |
|---|---|---|---|
| publication lag | ●●● | – | ● |
| stated dates | ●●● (and anniversaries) | ● (time of day) | ● |
| toponyms | ●●● | ●● | ●● |
| spatial relations | ● | ●●● (hypothesis) | – |
| facts | ●● | ●● | ● |
| framing (explainer, outlook, sport) | – | – | ●●● |

## 5. Scoring and decisions

### 5.1 The score

$w_{ac} = \sum_k \log m_k(\gamma_{ac,k}) / u_k(\gamma_{ac,k})$ over the families of
§4, continuous comparisons discretised into levels as in fastLink. Recorded per
pair: every level and every partial weight, so a link can always be explained.

**Conditional independence will not hold** within the place family (a named town
and a relation grounded on the same town are not independent evidence). Two
remedies, in order of preference: (i) make each family one joint block with its
own $m/u$ (few levels per family keeps this estimable); (ii) fit a logistic
regression on the same features as a check: Naive-Bayes-style FS and logistic
regression share the linear form, and where their weights differ strongly, the
independence assumption is doing work.

### 5.2 Estimating $m$ and $u$

- $u$: from the blocked non-matching pairs. Almost every blocked pair is a
  non-match, so $u$ is well estimated from all blocked pairs even without labels
  (Murray, 2016).
- $m$: from labelled matches — the Wikipedia silver set (§6) — or by EM on all
  blocked pairs, initialised from the silver set (Winkler, 1988). EM on its own
  can converge to "same episode" rather than "same tornado"; the labels anchor it.
- $\pi_c/\pi_0$: from the share of NIL in an annotated random sample, with
  prominence per §4.3.

### 5.3 Episode, then tornado

The current margin rule (`LINK_HAZARD_MARGIN = 1.4`) becomes a likelihood ratio.
Within a linked episode $\varepsilon$, each tornado $\tau \in \varepsilon$ gets a
**within-episode score**

$$
w'_{a\tau} = \sum_k \log \frac{m'_k(\gamma'_{a\tau,k})}{u'_k(\gamma'_{a\tau,k})},
\qquad
m'_k = P(\cdot \mid \tau \text{ is the article's tornado}),\;
u'_k = P(\cdot \mid \tau \text{ is a sibling of it}),
$$

and the link descends to every $\tau$ with $w'_{a\tau} \ge T_{\text{descend}}$.
The rows $\gamma'$ are those that differ between siblings: the tornado's own
distance to the named towns, relations, time of day and per-tornado facts. Lag
and state are the same for all siblings and drop out. $m'$ and $u'$ are
estimated on the silver articles, against their true tornado and against its
siblings (median 28 per article).

Each tornado is tested **on its own** against the sibling distribution $u'$.
An earlier draft used $\log P(\tau \mid a)/P(\varepsilon\setminus\tau \mid a)$,
which normalises over the siblings: with twin tornadoes each gets about half the
probability and neither passes. The pairwise test lets several tornadoes pass
(an article about two tornadoes); none passing leaves the link at the episode.
This is the hierarchical-classification idea of "the deepest node with enough
evidence" (Silla & Freitas, 2011), and it is what makes $L_a$ an antichain.
Worked example in §3.6.

### 5.4 Roles

*describes* vs *mentions* is a question about the article's subject, not about
the match: salience (headline, lede, share of the text), framing (forecast before
$s_c$ → *mentions*, per the codebook; anniversary piece → *describes* its event),
and how many other targets are linked. A small classifier, or rules first, after
the link decision. Worked example and rules in §3.7.

### 5.5 Thresholds and the review band

$T_{\text{upper}}$ and $T_{\text{lower}}$ are set on labelled data for target error
rates, exactly as FS intend. The review band is real: those pairs go to the
annotation viewer (or an LLM adjudicator whose verdicts are themselves checked),
and the report says how many there are.

### 5.6 Copies

Not a one-to-one problem: an event has many articles and an article may have
several events, so there is no assignment constraint as in census linkage
(Jaro, 1989). What does hold: verbatim and syndicated copies (stage 23
`dup_group`, Media Cloud `mc_dup_group`, stage 25 edit groups) describe the same
events, so they are linked once and the link is shared, but only among copies
published within ±3 days of the representative: identical headlines can be
re-dated wire stories years apart or boilerplate (§3.7).

## 6. Evaluation

| set | what it measures | caveat |
|---|---|---|
| Wikipedia silver links (stage 44; cited news with an NCEI id on the passage) | tornado-level precision and recall | biased to prominent, deadly tornadoes, so facts and prominence look better than on the corpus; stratify by deaths and rating. Contains no NIL. |
| random Media Cloud / LexisNexis sample, annotated with the codebook | NIL rate, precision on ordinary coverage | needs annotation; codebook v2 first (it still forbids opening the full text) |
| extraction sample (time, places, relations) | the extractor on its own | small (≈100 articles), but separates extraction errors from linking errors |

Report precision/recall per target level (episode, tornado), NIL precision/recall
split by NIL kind, and an **ablation by evidence family** (time → +toponyms →
+facts → +relations), each with Wilson intervals. The ablation is what answers
"what do relational cues add?".

## 7. From the current linker to this one

| stage 31 now | here |
|---|---|
| −14/+3 d window, plus a pass on stated dates | keys K1–K4 (§3.1), PC 0.66 → 0.93 on the silver set; the lag becomes a density inside the block |
| IDF of names over hazard place lists | $u$ of "a place of this name within $d$ km of an unrelated track" |
| position weights 1.5 / 1.2 / 1.0 | levels of the toponym block, weights estimated |
| corroboration (EF, deaths, stated dates, locality) | facts block with reporting-aware levels, time block, outlet feature |
| `0.6·toponym + 0.4·corroboration`, `LINK_MIN_SCORE` | $\sum \log m/u$, thresholds from labels |
| `LINK_HAZARD_MARGIN = 1.4` | within-episode likelihood ratio (§5.3) |
| — | spatial relations, informative silence, review band, shared links for copies |

**A bug in stage 31 found on the way.** `ArticleText` takes the lede as the first
two paragraphs split on blank lines, but the cited-news texts carry single line
breaks only, so the lede is the whole body and every place in them gets the lede
weight (1.2). Whether LexisNexis and Media Cloud bodies have the same problem has
not been checked.

## 8. Decisions open for us

1. **Wording of §2** for the task definition — adopt the proposed sentence?
2. **Roles inside or after the linker?** Proposed: after (§5.4).
3. **$m$ by labels or EM?** Proposed: silver labels, EM as a check.
4. **Ground data for relations:** TIGER/Line roads + GNIS water features + NHD
   lines as a first step; landmarks need OSM, since GNIS dropped them.
5. **Relation extractor:** rules for the frequent patterns first, then an LLM
   schema, both measured on the same extraction sample.
6. **Survey-text overlap** in the scorer or not (the leakage trap in §4.2b).
7. **How loose K3 is** (§3.1): with a year or a retrospective cue (PC 0.93,
   proposed), or always (0.97, about three times the candidates per article).

## References

- Belin, T. R. & Rubin, D. B. (1995). A method for calibrating false-match rates in record linkage. *JASA* 90(430), 694–707.
- Broder, A. Z. (1997). On the resemblance and containment of documents. *Compression and Complexity of Sequences 1997*, IEEE, 21–29.
- Chow, C. K. (1970). On optimum recognition error and reject tradeoff. *IEEE Transactions on Information Theory* 16(1), 41–46.
- Christen, P. (2012). A survey of indexing techniques for scalable record linkage and deduplication. *IEEE Transactions on Knowledge and Data Engineering* 24(9), 1537–1555.
- Clough, P., Gaizauskas, R., Piao, S. S. L. & Wilks, Y. (2002). METER: MEasuring TExt Reuse. *ACL 2002*, 152–159.
- Copas, J. B. & Hilton, F. J. (1990). Record linkage: statistical models for matching computer records. *Journal of the Royal Statistical Society, Series A* 153(3), 287–312.
- Dunietz, J. & Gillick, D. (2014). A new entity salience task with millions of training examples. *EACL 2014* (short papers), 205–209.
- Enamorado, T., Fifield, B. & Imai, K. (2019). Using a probabilistic model to assist merging of large-scale administrative records. *American Political Science Review* 113(2), 353–371.
- Fellegi, I. P. & Sunter, A. B. (1969). A theory for record linkage. *Journal of the American Statistical Association* 64(328), 1183–1210.
- Gale, W. A., Church, K. W. & Yarowsky, D. (1992). One sense per discourse. *Speech and Natural Language: Proceedings of a Workshop*, Harriman, NY, 233–237.
- Galtung, J. & Ruge, M. H. (1965). The structure of foreign news. *Journal of Peace Research* 2(1), 64–91.
- Grishman, R. & Sundheim, B. (1996). Message Understanding Conference-6: a brief history. *COLING 1996*.
- Gritta, M., Pilehvar, M. T. & Collier, N. (2018). Which Melbourne? Augmenting geocoding with maps. *ACL 2018*, 1285–1296.
- Gritta, M., Pilehvar, M. T. & Collier, N. (2020). A pragmatic guide to geoparsing evaluation. *Language Resources and Evaluation* 54, 683–712.
- Gritta, M., Pilehvar, M. T., Limsopatham, N. & Collier, N. (2018). What's missing in geographical parsing? *Language Resources and Evaluation* 52, 603–623.
- Hachey, B., Radford, W., Nothman, J., Honnibal, M. & Curran, J. R. (2013). Evaluating entity linking with Wikipedia. *Artificial Intelligence* 194, 130–150.
- Hall, M. M. & Jones, C. B. (2008). Evaluating field crisping methods for representing spatial prepositions. *Workshop on Geographic Information Retrieval (GIR'08)*.
- Hall, M. M., Smart, P. D. & Jones, C. B. (2011). Interpreting spatial language in image captions. *Cognitive Processing* 12(1), 67–94.
- Hu, X., Zhou, Z., Li, H., Hu, Y., Gu, F., Kersten, J., Fan, H. & Klan, F. (2023). Location reference recognition from texts: a survey and comparison. *ACM Computing Surveys* 56(5), 112.
- Jaro, M. A. (1989). Advances in record-linkage methodology as applied to matching the 1985 census of Tampa, Florida. *JASA* 84(406), 414–420.
- Kordjamshidi, P., van Otterlo, M. & Moens, M.-F. (2011). Spatial role labeling: towards extraction of spatial relations from natural language. *ACM Transactions on Speech and Language Processing* 8(3).
- Larsen, M. D. & Rubin, D. B. (2001). Iterative automated record linkage using mixture models. *JASA* 96(453), 32–41.
- Leidner, J. L. (2007). *Toponym resolution in text*. PhD thesis, University of Edinburgh.
- Lieberman, M. D., Samet, H. & Sankaranarayanan, J. (2010). Geotagging with local lexicons to build indexes for textually-specified spatial data. *ICDE 2010*, 201–212.
- Liu, Z., Xiong, C., Mitamura, T. & Hovy, E. (2018). Automatic event salience identification. *EMNLP 2018*, 1226–1236.
- Monge, A. E. & Elkan, C. P. (1996). The field matching problem: algorithms and applications. *KDD-96*, 267–270.
- Murray, J. S. (2016). Probabilistic record linkage and deduplication after indexing, blocking, and filtering. *Journal of Privacy and Confidentiality* 7(1), 3–24.
- Nothman, J., Honnibal, M., Hachey, B. & Curran, J. R. (2012). Event linking: grounding event reference in a news archive. *ACL 2012* (short papers), 228–232.
- Papadakis, G., Skoutas, D., Thanos, E. & Palpanas, T. (2020). Blocking and filtering techniques for entity resolution: a survey. *ACM Computing Surveys* 53(2), 31.
- Pustejovsky, J. et al. (2003). TimeML: robust specification of event and temporal expressions in text. *New Directions in Question Answering*.
- Pustejovsky, J., Kordjamshidi, P., Moens, M.-F., Levine, A., Dworman, S. & Yocum, Z. (2015). SemEval-2015 Task 8: SpaceEval. *SemEval 2015*.
- Sainz, O., García-Ferrero, I., Agerri, R., Lopez de Lacalle, O., Rigau, G. & Agirre, E. (2024). GoLLIE: annotation guidelines improve zero-shot information-extraction. *ICLR 2024*.
- Saurí, R. & Pustejovsky, J. (2009). FactBank: a corpus annotated with event factuality. *Language Resources and Evaluation* 43(3), 227–268.
- Shen, W., Wang, J. & Han, J. (2015). Entity linking with a knowledge base: issues, techniques, and solutions. *IEEE TKDE* 27(2), 443–460.
- Silla, C. N. Jr. & Freitas, A. A. (2011). A survey of hierarchical classification across different application domains. *Data Mining and Knowledge Discovery* 22, 31–72.
- Speriosu, M. & Baldridge, J. (2013). Text-driven toponym resolution using indirect supervision. *ACL 2013*, 1466–1476.
- Stock, K., Jones, C. B., Russell, S., Radke, M., Das, P. & Aflaki, N. (2022). Detecting geospatial location descriptions in natural language text. *IJGIS* 36(3).
- Strötgen, J. & Gertz, M. (2013). Multilingual and cross-domain temporal tagging. *Language Resources and Evaluation* 47, 269–298.
- Talmy, L. (1983). How language structures space. In Pick & Acredolo (eds.), *Spatial Orientation*.
- Tanev, H., Piskorski, J. & Atkinson, M. (2008). Real-time news event extraction for global crisis monitoring. *NLDB 2008*, LNCS 5039, 207–218.
- UzZaman, N., Llorens, H., Derczynski, L., Allen, J., Verhagen, M. & Pustejovsky, J. (2013). SemEval-2013 Task 1: TempEval-3: evaluating time expressions, events, and temporal relations. *SemEval 2013*, 1–9.
- Wang, W. & Stewart, K. (2015). Spatiotemporal and semantic information extraction from Web news reports about natural hazards. *Computers, Environment and Urban Systems* 50, 30–40.
- Winkler, W. E. (1988). Using the EM algorithm for weight computation in the Fellegi–Sunter model of record linkage. *Proceedings of the Section on Survey Research Methods, ASA*.
- Winkler, W. E. (1990). String comparator metrics and enhanced decision rules in the Fellegi–Sunter model of record linkage. *Proceedings of the Section on Survey Research Methods, ASA*.
- Worboys, M. F. (2001). Nearness relations in environmental space. *International Journal of Geographical Information Science* 15(7), 633–651.
- Yu, X., Yin, W., Gupta, N. & Roth, D. (2023). Event linking: grounding event mentions to Wikipedia. *EACL 2023*.

*To verify before citing: page ranges and author lists of Stock et al. (2022),
Wang & Stewart (2015), Hall et al. (2011), Christen (2012), Hachey et al. (2013),
Papadakis et al. (2020), Grishman & Sundheim (1996), the GoLLIE author list and
the last page of Gale et al. (1992), the pages of Winkler (1990) and of Silla & Freitas (2011) were taken from memory or search snippets, not the papers.*
