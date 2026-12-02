# Tasks from the meeting of 29 November 2026: results and decisions

*Prepared for the next meeting with Kai. Methods text: [methods_linking_v4.md](methods_linking_v4.md).
All counts come from the silver validation slice (Task 1). The held-out rest was not read.*

## Decisions this note builds on

| | decision | source |
|---|---|---|
| D1 | Roles: *reports*, *anticipates* (episode level only), or NIL. No *describes*/*mentions*. | meeting |
| D2 | Step 2 uses location language only. No attributes at tornado level, so sub-events (two tornadoes with different EF in one article) need not be told apart. | meeting |
| D3 | An article linked to an episode is linked to **every** tornado of that episode, each with a probability. The release gives a recommended threshold; there is no hard decision in Step 2. | meeting |
| D4 | An article reports a tornado if it contains location language that refers to that tornado's track. An article can report 0…n of an episode's n tornadoes. | meeting |
| D5 | For now the tornado probability is per tornado (does not sum to 1 over the episode). Softmax vs per tornado stays open (Open question 1). | meeting |
| D6 | "No finer than county" in Step 1 means: toponyms may be resolved with sub-county gazetteers, but Step 1 only sees the county and state of each reading. | default, not objected |

## Task 1: a validation slice of the silver set

**Done.** Stage 45 ([scripts/45_silver_validation_split.py](../scripts/45_silver_validation_split.py)),
report [outputs/wikipedia_silver_split_report.md](../outputs/wikipedia_silver_split_report.md). The frozen id list is
[outputs/annotation/wikipedia_silver_split.csv](../outputs/annotation/wikipedia_silver_split.csv) (ids only, in git).

- **Pool:** news with usable text (Wikipedia-cited news and their LexisNexis copies) at strength strong, medium or
  episode: 2,337 texts in 2,301 copy groups.
- **Unit: the episode group.** Episodes are joined when one article or one copy group links to several of them,
  which gives 140 groups (344 episodes). A group goes wholly to one side, so the slice and the held-out rest share no
  episode.
- **Draw:** the groups are lumpy (the largest holds 108 copy groups), and a plain random draw got one SPC-track
  article out of 283. So the slice is the best-balanced of 5,000 random draws (rerandomisation; Morgan & Rubin, 2012).
  The draws are balanced on level, corpus, period, geometry, strength and lag, with seed 20261129.
- **Result:** 231 copy groups (10.0%), 236 texts, 21 episode groups, 37 episodes. It holds 104 episode-level and
  127 tornado-level links; 166 of the 231 have a publication date.
- **Balance:** level, corpus, strength and lag are within 2 pp of the rest, except the 8–30 d lag band (2% vs 8%).
  Two gaps remain. SPC-track geometry is 3% vs 13% (those articles sit in a few large old episodes), and 2016–20
  is 16% vs 25%.
- **Every silver row** (weak links, passages, texts without a body, the Media Cloud headlines) carries the split of its
  episodes. That makes 400 rows and 61 Media Cloud headline groups in the slice.
- **Guard:** `text/silver_slice.load()` refuses the held-out side unless called with `allow_heldout=True`.

Caveat: the figures in `linker_regression_questions.md` (24 Nov) were computed on the whole pool before the split.
Those numbers are spent, but nothing was fitted on them.

## Task 2: "the X tornado" vs "a tornado hit X"

**Done (regex only).** A one-off check (stage 46, run on the slice of 2026-11-29); the script and its report were
dropped on 2026-12-02 once the shares below were known. X counts only if it is a place of
the linked target, as agreed: a populated place on or near a track, or a county it crosses.

| per article (231) | all | tornado-level (127) | episode-level (104) |
|---|---:|---:|---:|
| named only ("the X tornado", no locative use of X) | 2% | 3% | 0% |
| named and described | 15% | 20% | 9% |
| described only ("hit X", "near X", "north of X") | 57% | 65% | 47% |
| target place mentioned, neither | 21% | 11% | 33% |
| no target place at all | 6% | 1% | 12% |

- **Named at all: 17%. Written "the X tornado" with "the" directly before X: 4%.** Most names are headline style
  ("Winterset tornado victims"), and 10% of headlines carry one.
- **Described at all: 72%.**
- **Names grow with time since the event:** 9% at 0–1 d, 17% at 2–7 d, about 30% after a month or a year.
  Descriptions stay at 60–80%.
- **A name is almost never the only spatial evidence.** In 2% of articles X is named but never placed in a relation.
  Treating "the X tornado" as an ordinary *inclusion* mention of X (§2.4 of the methods) loses almost nothing.
- **Other kinds of name:** 15% of articles name a state or region ("Oklahoma tornadoes", "North Texas tornado"),
  which is state-level evidence only. 5% name a place outside the target, typically a comparison ("El Reno").
- **Places used as names** in the slice: Valley View, Sulphur, Andover, Ruston, Winterset, Madison County, Columbus,
  Boscobel, Kokomo and others.

These are regex counts. Title-case headlines and all-caps TV transcripts add noise to the non-place names. The
target-place names are reliable enough to read as orders of magnitude.

## Task 3: the circular event-name feature

**In one sentence:** we drop the event-name feature, and "the Joplin tornado" is treated exactly like "a tornado hit
Joplin": Joplin is a place mention, Step 1 sees only its county and state, and Step 2 sees its footprint.

### Why it was circular

The two steps have different jobs:

- **Step 1** decides *whether* an article is linked to an episode.
- **Step 2** only spreads probability over the tornadoes of an episode that Step 1 has already linked.

The automatic links are later used to evaluate (or train) a georelating method, one that turns location language
such as "hit Joplin" into small polygons and tracks. That method works *below* county level: towns, streets,
landmarks. Claim 2 of §2.11 says its evaluation on the automatic links is not biased, and that needs the selection of
links (Step 1) not to depend on sub-county location language.

v3 had an event-name feature in Step 1 and an event-name candidate condition (§2.5, condition 4). Both fire on
names like "the Mayfield tornado". Wherever the name comes from (survey headings, DAT ids, or the union of the
places along the tracks), it is a **town name**. So:

1. Step 1 would link articles that name a town more easily.
2. The georelating method would then be evaluated on exactly those articles, which were selected *because* they
   carry the town-level signal it reads.
3. Its scores would look better than they are.

Building the name from the places along the tracks makes this plainest: the "name feature" is then a sub-county
place match under an episode-level label. Restricting names to official ones does not help, because official names
are town names too.

### What we do instead (methods v4)

1. **No event-name feature in Step 1, and no condition 4 in candidate generation.**
2. **"The X tornado" is a mention of the place X**, like "in X" (an inclusion mention, §2.4). X is resolved like any
   other toponym, with sub-county gazetteers.
3. **Step 1 sees only the county and state of that reading** (D6).
4. **Step 2 sees the full footprint** and uses it to say which of the episode's tornadoes the article reports.
5. Names without a place ("Super Outbreak", "Quad-State", "Good Friday") get no class of their own. They are rare
   (Task 2), cover no geography, and would need a hand-made list.
6. Date names ("the April 27 tornadoes") are stated dates, as before.

**Example.** An article headed "The Joplin tornado, one year on":

| | sees | decides |
|---|---|---|
| Step 1 | Jasper / Newton County, MO; stated dates; publication lag | whether the article is linked to the 22 May 2011 episode |
| Step 2 | Joplin's footprint | the EF5 track gets a high probability, the episode's other tornadoes low ones |

So a town name never creates or removes an episode link; it only moves probability between tornadoes.

### What it costs

- **Evidence:** a name is the only spatial evidence in 2% of articles (Task 2), and even there its place still
  reaches Step 1 as a county.
- **Candidates:** without condition 4 an episode becomes a candidate through a stated date (condition 1) or a
  publication within $W$ days (condition 3). Old retrospectives with neither are lost. The candidate-recall metric
  (§2.10) will show how many.

### The caveat to state in the paper

Step 1 still depends on location language, but only through the county. That is coarser than what the georelating
method is evaluated on, and it is the level at which Claim 2 is argued. The dependence is reduced, not zero, and the
paper should say so.

## Task 4: HeidelTime vs regex vs LLM

**Done, all three arms.** Stage 47 ([scripts/47_temporal_benchmark.py](../scripts/47_temporal_benchmark.py)), report
[outputs/temporal_benchmark_report.md](../outputs/temporal_benchmark_report.md), install and procedure in
[temporal_benchmark.md](temporal_benchmark.md). The LLM is Qwen3-14B on vLLM (aix, one L40S), temperature 0.

Task-level test: on 166 dated slice articles, does the closest stated day hit the target's local dates?

| whole text | any day | δ = 0 | δ ≤ 1 | wrong only | days/article |
|---|---:|---:|---:|---:|---:|
| regex as in the linker now | 89% | 62% | 69% | 20% | 2.4 |
| regex, fixed (same weekday = that day; yesterday, last night, overnight, today, tonight) | 92% | 71% | 78% | 14% | 2.4 |
| HeidelTime 2.2.1 + TreeTagger, news mode | 94% | 72% | 81% | 13% | 2.8 |
| HeidelTime, no POS | 92% | 70% | 77% | 14% | 2.6 |
| LLM, plain prompt | 92% | 74% | 80% | 12% | 3.0 |
| LLM, plain prompt + calendar of the week | 89% | 72% | 78% | 10% | 3.0 |
| LLM, plain prompt, reasoning on | 93% | **77%** | **83%** | 10% | 2.5 |

Paired, δ = 0 (exact McNemar):

| | wins | losses | p |
|---|---:|---:|---:|
| HeidelTime vs fixed regex | 6 | 4 | 0.75 |
| LLM plain vs HeidelTime | 15 | 12 | 0.70 |
| LLM reasoning vs HeidelTime | 12 | 5 | 0.14 |
| LLM reasoning vs fixed regex | 14 | 5 | 0.06 |

**Findings**

- **The fix in the regex closes most of the gap to everything else.** At 0–1 d lag, δ = 0 rises from 48% to 74%.
  The current regex reads "Sunday" in a Sunday paper as last week, the bug suspected on 24 November.
- **HeidelTime and the fixed regex are equal within noise** (p = 0.75). HeidelTime gains a little on retrospectives.
- **The LLM is best only with reasoning on, and not significantly:** +5 points δ = 0 over HeidelTime, 12 vs 5
  discordant articles, p = 0.14. Without reasoning it ties with HeidelTime (p = 0.70).
- **The LLM's errors are different in kind from HeidelTime's**, which is worth a sentence in the paper:
  - *Weekday arithmetic.* Without reasoning it maps "Saturday" to a Sunday, or "Sunday" in a past-tense Thursday
    article to the Sunday after. The LLM gains on fresh news (0–1 d: 87–89% vs 74%) but loses at 2–7 d (70–74% vs
    81%), where the weekday is several days back.
  - *Wrong anchor.* Two articles carry a later update stamp ("March 23, 2016"); the model resolved every weekday
    against it rather than the publication date.
  - *Repetition loops.* Without reasoning it repeats "Sunday" on six of the longest articles until the token limit,
    and the JSON is cut off. With reasoning on, no call failed.
- **A calendar in the prompt did not help.** With two weeks listed, the model took the first matching weekday, a
  week too early (65% δ = 0, in an earlier run that the report no longer shows). With one week listed it was
  72%, no better than without.
- **HeidelTime needs straight apostrophes.** Its tokenisation drops "Saturday’s" with a curly apostrophe. All systems
  get the same normalised text.
- **Known HeidelTime errors:** "last night" goes to the publication day, not the evening before. "May 25th" in an
  August article goes to the next year. "February 23 of 2019" is not read as 2019.
- **Cost:** HeidelTime takes about 1.5 minutes for the 166 articles on a laptop. The LLM with reasoning needs a GPU
  server and took roughly ten minutes; without reasoning a few minutes.

**Caveat.** The calendar and reasoning variants were added after looking at the plain prompt's errors on this
slice. Their numbers are therefore slightly optimistic; the choice should be confirmed on the development set.

**For the reviewer question,** the argument is now empirical. On our task a 2013 rule-based tagger, a 40-line regex
and a 14B LLM are within a few points of each other. Only the LLM with reasoning is ahead, by 5 points and not
significantly. The LLM's prompt asks for exactly what HeidelTime does (every day-referring expression, normalised
against the publication date), so the comparison is like for like.

**Still to do:**

- Choose the tagger (Open question 5).
- A small expression-level gold set (TIMEX extent and value on about 80 articles) would answer "how good is the
  tagger" apart from "does it find the tornado's day". It is only needed if a reviewer asks.

## Task 5: distributions for the attributes

With D1–D3, **attributes enter Step 1 only and are compared with episode aggregates.** Tornado level uses geography
only (D2). "We don't tell sub-events apart" also holds at episode level: the article's one extracted value per
attribute is compared with one aggregate of the episode, not with a mixture over members.

**Template, the same for every attribute $i$:**

$$
\log \frac{P_i(\hat y \mid y_\varepsilon, \Delta)}{P_{0,i}(\hat y)},\qquad
P_i(\hat y \mid y, \Delta) = (1-\epsilon_i)\, g_i(\hat y \mid y, \Delta) + \epsilon_i\, P_{0,i}(\hat y).
$$

- **The contamination $\epsilon_i$** bounds the log-ratio below by $\log \epsilon_i$, so one wrong number cannot
  veto a link. This replaces the one-sided hard constraint of v3, which the data reject (below).
- **$P_{0,i}$** is the distribution of $\hat y$ over the *blocked wrong* candidates of the same article (Murray,
  2016), not over all episodes.
- **"At least N", "more than N"** are censored ($P(\hat Y \ge N)$). Vague quantifiers become intervals ("dozens"
  is 24–99, "hundreds" is 200–999).
- **Silence contributes 0** (no evidence). Whether silence is evidence is Open question 3.

**Measured on the slice** (regex extraction; the article's largest stated number against the episode total):

- **Deaths:** 51% of articles state a count. It equals the episode total in 21%, exceeds it in 51% (indirect deaths,
  other hazards, system totals across episodes) and falls short in 28% (early counts, one town's toll).
- **Rating:** 38% state one. It equals the episode maximum in 72%, is lower in 20% (a weaker member, a preliminary
  rating) and higher in 8%.
- **Number of tornadoes:** 13% state one. The ratio to $n_\varepsilon$ has a median of 0.45, and only 17% lie
  within ×1.5. News counts per state or per day, and our 400 km/6 h episodes do not match what news calls one
  outbreak.

| attribute | aggregate $y_\varepsilon$ | scale | $g_i(\hat y \mid y, \Delta)$ | depends on Δ? | params |
|---|---|---|---|---|---:|
| deaths | total direct deaths (SPC) | count | $y = 0$: $\hat y > 0$ only via $\epsilon$. $y > 0$: $\pi(\Delta)\,\mathbb 1[\hat y = y] + (1-\pi(\Delta))\,\mathrm{NegBin}(\hat y;\ \text{mean } y\,e^{\mu(\Delta)},\ \phi)$ | yes: $\pi$ and $\mu$ linear in $\log(1+\Delta)$ (tolls are revised in the first days) | 6 |
| injuries | total injuries (SPC) | count | $\mathrm{NegBin}(\hat y;\ y\,e^{\mu(\Delta)},\ \phi)$, no exact-match term (counts are rough), intervals for vague quantifiers | yes: $\mu$ | 4 |
| rating | highest EF of the episode; wind speed maps to its EF class | ordinal 0–5 | $P(\hat y = y) \propto p(\Delta)$; $P(\hat y = y - k) \propto (1-p(\Delta))\,q^{k}$ for $k \ge 1$; $\hat y > y$ only via $\epsilon$ | yes: $p$ (preliminary vs final rating) | 4 |
| number of tornadoes | $n_\varepsilon$ | count | $\log \hat y - \log y \sim t_3(\mu(\Delta), \sigma)$, discretised | yes: $\mu$ (preliminary overcount) | 4 |
| path length, width, time of day, damage | — | | **dropped.** They describe one tornado: for an episode, "which member?" is the sub-event question D2 rules out. | | 0 |

**Should each attribute be parametrised on its own? Yes:**

- Each has its own family (count, ordinal, log-ratio), its own $\epsilon_i$, and its own Δ terms. The families differ
  because the reporting errors differ (tolls grow, ratings get revised, counts get split).
- **Parameters are not split by episode size or region.** If size enters Step 1 at all, it should enter once, as
  the covariate $\log n_\varepsilon$ proposed in the 24-Nov note (prominence; not yet agreed). Splitting the
  attribute models by size as well would let them absorb that effect twice.
- **The attribute LLRs enter Step 1 as one feature each**, each with its own coefficient $\beta_i$ (4 coefficients,
  not 1 for the sum), so that a badly fitting attribute is down-weighted by the data.

**Total: 18 parameters in the $g_i$, plus 4 $\epsilon_i$, plus 4 coefficients in Step 1.** The $g_i$ and
$\epsilon_i$ are fitted by maximum likelihood on (article, true episode) pairs of the silver validation slice
(231 articles, about 120 stating deaths). The coefficients are fitted with the rest of Step 1 on the development set.
The number of tornadoes is the weakest attribute (13% stated, poor agreement). Fit it, and drop it if its
coefficient is not distinguishable from 0 (Open question 4).

## Open questions for the next meeting

1. **Tornado probability: softmax over the episode or per tornado?** Per tornado for now (D5): with a softmax, an
   episode of 100 tornadoes gives an even article 0.01 per tornado and one of 3 gives 0.33, so one recommended
   threshold cannot fit both. A softmax would need a size-dependent threshold or an extra "no tornado" term.
2. **The SPC-track gap in the slice** (3% vs 13%): accept it, or add SPC-track episode groups by hand from the
   held-out side? Doing so would break the random draw.
3. **Is silence evidence?** A deadly outbreak rarely gets an article without a death toll. A term for not stating
   an attribute needs the hand-labelled dev set, because Wikipedia editors cite articles that state facts.
4. **Number of tornadoes:** keep it as an attribute or drop it (Task 5)?
5. **Temporal tagger:** HeidelTime, the fixed regex, or the LLM with reasoning? The LLM is 5 points ahead of
   HeidelTime (p = 0.14) but needs a GPU server and is slower; HeidelTime is the citable standard. Proposal: HeidelTime
   in the release, and the LLM as a variant confirmed on the development set. The regex fix goes into the linker in
   any case.
6. **The extent of a report under D4:** how many of an episode's tornadoes does a typical outbreak article
   report? This decides what "recall at tornado level" means (methods v4 §2.10).

## References

- Morgan, K. L. & Rubin, D. B. (2012). Rerandomization to improve covariate balance in experiments. *Annals of
  Statistics* 40(2), 1263–1282.
- Murray, J. S. (2016). Probabilistic record linkage and deduplication after indexing, blocking, and filtering.
  *Journal of Privacy and Confidentiality* 7(1).
- Strötgen, J. & Gertz, M. (2013). Multilingual and cross-domain temporal tagging. *Language Resources and
  Evaluation* 47(2), 269–298.
