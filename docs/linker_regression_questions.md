# Linker after the meeting with Kai: open questions, draft answers

*Draft of 2026-11-24. We follow Kai's design: one logistic regression for the
episode (step 1), a softmax over the episode's tornadoes (step 2). It replaces the
binned $m/u$ weights of [linker_design.md](linker_design.md) §3.4–3.6. Blocking,
extraction, grounding and copies stay as described there. Notation follows Kai's
figure: $\delta$ stated-date distance, $\Delta = t_a - s_\varepsilon$ lag,
$\hat y_i$ stated and $y_i$ recorded attribute, $F_{mj}$ mention footprints,
$\omega_z$ the chance that a mention in zone $z$ is unrelated to the target.*

*"Measured" numbers come from the 1,575 Wikipedia-cited news articles with good
text in the silver set (stage 44, strengths strong/medium/episode; 330 linked at
episode level, 1,245 at tornado level), read with the stage-31 regexes. The regexes
are crude, so treat the numbers as orders of magnitude (checked 2026-11-24).*

## Short answers

1. **An episode has no name and no single place. It has sets.** Every step-1
   variable for an episode is the tornado variable applied to the set of its
   tornadoes. Which operator you use depends on what the text refers to. Use
   *exists* (closest member) for dates, places, names and ratings. Use *sum* (with
   several aggregation levels) for deaths, injuries and the number of tornadoes. §1.
2. **Outbreaks are not named in the days after; tornadoes are.** An "X tornado"
   phrase is in 16–19% of tornado-level headlines at every lag, but only 2–5% of
   episode-level ones. So the episode's name set is the union of its tornadoes'
   names. §1.3.
3. **One label scheme for both levels.** Each article is labelled describes /
   mentions / anticipates against episodes and against tornadoes. Step 1 learns
   from the episode labels, step 2 from the tornado labels. Step 2's softmax
   should get one extra term, "no tornado" ($\varnothing$, score 0), so that it
   can leave a link at the episode and can describe twins. §1.4.
4. **Feature forms: no bins.** Continuous evidence enters as a log-likelihood
   ratio with one coefficient. Ordinal evidence uses cumulative indicators.
   Categorical evidence uses match/contradict indicators. That makes about 19
   coefficients in step 1. §2.
5. **Degrees of freedom.** Only the parameters fitted on the hand-labelled set
   count against it. Push everything else onto cheap sources. Then about 25–30
   parameters remain, which needs about 300 linked articles (≈ 400 annotated). The
   separate $\tilde\beta$ for forecasts cannot be estimated, so share it. §3.
6. **Attribute models: a reporting model with contamination, no hard
   constraints.** "Record ≥ news" is false for deaths in most articles. §4.
7. **HeidelTime:** benchmark it on the silver set before adopting it. Much of the
   gap closes when one weekday rule in our regex is fixed. §6.

## 1. What the step-1 variables mean for an episode

### 1.1 What an episode is in our data

Stage 15 builds episodes bottom-up by single linkage of SPC tracks within 400 km
and 6 h. That gives 4,325 episodes for 2010–2025, and 53% of them hold one tornado.
For those, episode = tornado and step 2 is trivial. The 454 episodes with ten or
more tornadoes span a median of 5 WFOs, and 22% of them cross a convective-day
boundary. The 122 episodes behind the silver news have a median of 20 tornadoes
over 7.9 h, and 19% fall on two convective days.

So the hard cases are large, multi-state, sometimes two-day outbreaks. Nobody names
those while they are in the news.

### 1.2 Variable by variable

There are two operators. **Exists** asks whether *some* member fits. Use it for
what a text says about one part of the outbreak: a date, a place, a name, "an EF4
hit X". **Sum** uses aggregates. Use it for what a text says about the whole:
"storms killed 23", "more than 30 tornadoes". Sums come at several levels.

| variable | tornado $\tau$ | episode $\varepsilon$ | operator |
|---|---|---|---|
| stated date | $\delta = \mathrm{dist}(D, \text{date of }\tau)$ | $\delta = \min_{\tau\in\varepsilon} \mathrm{dist}(D, \text{date of }\tau)$, i.e. Kai's $I_\varepsilon$ | exists |
| lag | $t_a - s_\tau$ | $t_a - s_\varepsilon$ (first member) | — |
| attributes | $P(\hat y \mid y_\tau, \Delta)$ | extensive: mixture over aggregation levels; intensive: mixture over members (§4) | sum / exists |
| event name | "the X tornado", X = $\tau$'s town | X $\in N_\varepsilon = \bigcup_\tau N_\tau$ (§1.3) | exists |
| county | a named county crossed by $\tau$ | $\in \bigcup_\tau$ counties | exists |
| state | match / contradict with $\tau$'s states | with $\bigcup_\tau$ states; contradict only if *no* named state is in it | exists |
| dateline, publisher | the place's / outlet's state $\in$ states | $\in \bigcup_\tau$ states | exists |
| outside US, watch | same value for every candidate of the article | same | — |

Three details:

- **Dates.** Use local calendar dates, not convective days. A tornado at 1 a.m. on
  Monday is "Sunday night" in the text, so count a member between midnight and
  about 06 local under both dates. For a two-day outbreak, $I_\varepsilon$ is the
  union of its members' dates.
- **Lag.** Measure it from the first member. Only 4% of all episodes (19% of the
  silver ones) span two days, so the choice hardly matters. What matters is that
  $f_L$ and $f_{L0}$ are estimated with the same definition.
- **Article-level rows.** *Outside US* and *watch* have the same value for every
  candidate of an article. In a pairwise regression they shift all of that
  article's candidates together, so they act as the NIL prior
  ([linker_design.md](linker_design.md) §3.4, rule 3). That is fine, but they say
  nothing about *which* episode.

**How this enters the regression.** The regression itself does not change: one
row per (article, episode) pair, $p_{a\varepsilon} = \sigma(\beta_0 + \beta^\top x_{a\varepsilon})$.
The operators only say how each entry of $x_{a\varepsilon}$ is computed from the
members before the row goes in. Example article: *"An EF3 tornado destroyed homes
in Cave City on Sunday, killing 2. Storms killed 12 across Arkansas."* Episode:
$\tau_1$ (Cave City, Sunday, EF3, 2 deaths), $\tau_2$ (Batesville, Sunday, EF1, 0),
$\tau_3$ (Searcy, Sunday, EF2, 10).

| entry of $x_{a\varepsilon}$ | computed as | value |
|---|---|---|
| $\mathbb I[\delta = 0]$ | $\delta = \min(\delta_{\tau_1}, \delta_{\tau_2}, \delta_{\tau_3})$ | 1 |
| county | $\max$ of the members' matches | 1 ($\tau_1$) |
| attributes: "EF3" | $\log \sum_\tau w_\tau P(\text{EF3}\mid y_\tau) / P_0(\text{EF3})$, members weighted | high ($\tau_1$ is EF3) |
| attributes: "killed 12" | against the levels $\{2, 0, 10, 12\}$, mixture | high (sum = 12) |
| attributes: "killing 2" | same | high ($\tau_1$) |

Then $\beta$ is learned exactly as it would be for tornadoes. The choice of
operator is feature engineering upstream of the regression, not a change to it.

**Outbreak size: attribute and prior are two different things.** When the
article *states* a size ("more than 30 tornadoes"), that is an attribute, compared
with $n_\varepsilon$ like EF or wind (§4, "number of tornadoes"). That belongs in
the attribute LLR. Separately, I suggest $\log n_\varepsilon$ (and the maximum EF)
as covariates that compare nothing: they are properties of the candidate alone and
act even when the article states no size. There are two reasons. Big outbreaks get
more coverage (the prior). And with the union, a 5-state outbreak matches a named
state or county by chance far more often than a single tornado does. Without the
covariate, the state and county coefficients over-favour big outbreaks. Kai's
vector has neither. Whether the covariate is needed is checkable: on the dev set,
look at the residuals against $n_\varepsilon$.

### 1.3 Event names

Measured. The columns are the share with "X tornado/twister" in the headline, the
share with "the X tornado" in the body, the share using the word "outbreak", and
the share using "Super Outbreak":

| level | lag | name in headline | name in body | "outbreak" | "Super Outbreak" |
|---|---|---:|---:|---:|---:|
| episode | 0–1 d | 3% | 2% | 10% | 0% |
| episode | 2–7 d | 5% | 3% | 10% | 1% |
| episode | 8–30 d | 2% | 2% | 11% | 2% |
| tornado | 0–1 d | 16% | 7% | 15% | 1% |
| tornado | 2–7 d | 18% | 8% | 15% | 1% |
| tornado | 31–365 d | 18% | 10% | 7% | 1% |
| tornado | > 1 y | 19% | 9% | 17% | 2% |

So your suspicion holds for outbreaks: they have no name in the days after.
Wikipedia's titles ("Tornado outbreak of April 27–28, 2011") are dates, coined
later. Tornado names, by contrast, appear from day 0 and do not grow with the lag.

Proposal:

- **No canonical episode name.** $N_\varepsilon = \bigcup_{\tau\in\varepsilon} N_\tau$,
  where $N_\tau$ holds the populated places inside $\tau$'s track buffer (stage 16
  gazetteer; the town a tornado gets named after). Add the Wikidata labels and
  aliases of the tornado and outbreak items where they exist, because
  retrospective coverage uses them.
- **Feature:** $\mathbb I[\text{a naming pattern ("the X tornado/twister/storm", "X outbreak") with } X \in N_\varepsilon]$.
  An article about "the Mayfield tornado" passes step 1 through its episode, so the
  union makes the name work at both levels.
- **Names that are dates** ("the April 27 tornadoes", "the 2011 Super Outbreak")
  feed the *stated date* only. Otherwise they count twice.
- **Bias on the silver set:** every silver target has a Wikipedia name, but in the
  corpus only prominent events do. On silver the name feature will look stronger
  than it is, so report results with and without the Wikidata names.

### 1.4 "describes" at episode level vs tornado level

**One label scheme (decided 2026-11-24).** Annotators label each article as
*describes*, *mentions* or *anticipates* against its targets, which are episodes
and tornadoes alike. No separate "which tornado" label. The two steps read
different rows of the same labels:

| step | trained on | silver source |
|---|---|---|
| step 1 (episode) | the labels on episodes | outbreak overviews → describes $\varepsilon$ (330 articles) |
| step 2 (tornado) | the labels on the episode's tornadoes; no tornado labelled = "no tornado" ($\varnothing$ below) | tornado sections and articles → describes $\tau$ (1,245) |

Two things the codebook v2 needs:

- **A shortlist.** An outbreak of 20+ tornadoes cannot be shown tornado by
  tornado. Show the episode, its top few step-2 candidates, and "none of these".
- **One rule for an article about the outbreak that spends a paragraph on one
  tornado.** Either describes $\varepsilon$ + describes $\tau$, or describes
  $\varepsilon$ + mentions $\tau$. Pick one with Kai.

*anticipates* becomes its own label (the codebook v1 folds it into *mentions*).
The silver set has no *mentions* and no NIL, so those come only from the dev set.

**Step 2: why the softmax needs a "no tornado" term.** Kai's
$P(\tau\mid a,S) = \exp(\Lambda_a(\tau)/T) / \sum_{\tau'\in S} \exp(\Lambda_a(\tau')/T)$
compares the tornadoes *with each other*. It always sums to 1 over $S$, so it
cannot say "none of them fits". That causes two kinds of error (examples with
$T = 1$, $p_T = 0.7$, an episode of three tornadoes):

| case | $\Lambda(\tau_1), \Lambda(\tau_2), \Lambda(\tau_3)$ | softmax over $S$ | with $\varnothing$ (score 0) |
|---|---|---|---|
| A: "Storms across Arkansas kill 5", the only town (Little Rock) is 30 km from $\tau_1$ and 60 km from $\tau_2$, $\tau_3$ — far from all | −0.5, −2, −2 | $\tau_1$ **0.69** (just below $p_T$; with $\tau_3$ farther away it passes) | $\varnothing$ 0.53, $\tau_1$ 0.32 → stays at $\varepsilon$ ✔ |
| B: "Twin tornadoes hit Cave City and Batesville" | +6, +6, −3 | $\tau_1$ 0.50, $\tau_2$ 0.50 → **neither passes** | $\tau_1$ 0.50, $\tau_2$ 0.50, $\varnothing$ 0.001 |

In A the town is *not* near any track: every score is negative. The softmax only
sees that $\tau_1$ is less bad than the others, and promotes it. In B both
tornadoes are clearly described, but they split the mass. Lowering $p_T$ to 0.4
fixes B and breaks A. No single $p_T$ handles both.

**The fix: one more term in the denominator.** $\varnothing$ ("no tornado in
particular") gets the score 0, i.e. $+\exp(0) = +1$ in the denominator. The
score 0 is not arbitrary: $\lambda_m$ is a log-ratio against "this mention is
unrelated" ($\rho = f_r/f_0$), so a target that explains the article's places no
better than chance scores exactly 0. $\Lambda_a(\tau) > 0$ thus means "fits better
than no tornado". Decision: describe every $\tau$ with
$P(\tau) > c \cdot P(\varnothing)$, or equivalently $\Lambda_a(\tau) > T\log c$.
In B both pass, in A none does, and the link stays at the episode. This is the
per-tornado test of [linker_design.md](linker_design.md) §5.3, written in Kai's
notation. One detail: the attribute term must then be
$\log P(\hat y\mid y_\tau,\Delta)/P_0(\hat y)$. Over $S$ alone the $P_0$ cancels,
but against $\varnothing$ it does not.

The silver set has 32 passages that cite two or more tornadoes to test twins on.

**The rule "describes if δ = 0 or an exact tornado name, else mentions".**
$\delta$ and the name are *identification* evidence, not *salience*. Two cases
break the rule:

- An article on a 2024 tornado that recalls "the April 27, 2011 outbreak" has
  $\delta = 0$ for the 2011 episode, so it would *describe* it.
- A recovery piece a month later ("last month's storms") with no date and no name
  would only *mention* the event it is about.

The role should come from where $\varepsilon$'s evidence sits instead:

- *describes:* its dates, places or name are in the headline or lead, and it is
  the article's top-scoring linked episode;
- *anticipates:* $t_a < s_\varepsilon$;
- *mentions:* everything else.

As a model, this is a small logistic regression on four inputs: evidence in the
headline, evidence in the lead, the share of body sentences with $\varepsilon$'s
evidence, and the number of other linked episodes. That is 4–5 coefficients on the
dev set. Keep it apart from $p_R, p_L$: the review band means "not sure *whether*",
not *mentions*.

If the rule was meant as the gate into step 2, $\varnothing$ replaces it. Step 2
always runs, and returns $\varnothing$ when nothing singles out a tornado.

## 2. The feature vector: which features, in what form, how many

Three forms, and no bins:

1. **Log-likelihood-ratio features** for continuous evidence: lag, attributes, and
   the places in step 2. The density ratio is estimated on large, cheap data and
   enters the regression with **one** coefficient. $\beta \approx 1$ means the
   density is right and the evidence is new. $\beta < 1$ means the density is
   overconfident or the evidence overlaps with other rows. This is the Fellegi–Sunter
   weight with a calibration slope, and it costs one degree of freedom however
   detailed the density is.
2. **Cumulative indicators** for ordinal evidence: the stated date.
   Add $\mathbb I[\text{date stated}]$, so that "no date" is not the same as "a
   date far off". With cumulative coding every coefficient should come out
   $\ge 0$, which is a check.
3. **Match/contradict indicators** for categorical evidence, with "absent" as the
   baseline.

| row | coding | coefficients |
|---|---|---:|
| intercept | | 1 |
| stated date | $\mathbb I[\text{stated}], \mathbb I[\delta=0], \mathbb I[\delta\le1], \mathbb I[\delta\le7]$ | 4 |
| lag | $\log f_L(\Delta) - \log f_{L0}(\Delta)$ | 1 |
| attributes | $\sum_i$ LLR$_i$ (split into counts and intensity if the data allow) | 1–2 |
| event name | match | 1 |
| county | match | 1 |
| state | match, contradict | 2 |
| dateline | match, contradict | 2 |
| publisher | home state matches | 1 |
| outside US | in headline or lead | 1 |
| prominence (new) | $\log n_\varepsilon$, max EF | 2 |
| before-event pairs | offset, watch | 2 |
| **total** | | **≈ 19** |

**Forecast pairs ($\tilde\beta$).** A separate vector of about 10 coefficients
needs data we will not have. Of the Media Cloud-labelled silver citations, 15 of
611 (2.5%) are PROSPECTIVE. A 400-article dev set would hold about 10 forecast
pairs, which supports one coefficient, not ten. Proposal: one regression with
$\beta$ shared, plus an offset $\mathbb I[t_a < s_\varepsilon]$ and *watch* (and
perhaps their interaction with the stated date).

## 3. Degrees of freedom

**The bottleneck is the hand-labelled dev set, and it does not exist yet.** The
existing hand-check sheets are about matching references, not links. The silver
set cannot fit step 1: it has no NIL, no *mentions*, and leans to prominent events.

**The limiting count is the positive pairs.** That is roughly the number of
articles with a link; wrong pairs are plentiful. Use 10 positives per coefficient
as a floor (Peduzzi et al., 1996) and 20 as safer. Penalised fitting tolerates
less (Firth, 1993; weakly informative priors, Gelman et al., 2008). The better
criterion fixes the expected shrinkage at ≥ 0.9 (Riley et al., 2020; van Smeden et
al., 2019).

**Design rule: estimate everything you can on large, cheap data. The dev set only
calibrates.** In Kai's figure this is mostly the case already:

| parameters | source | dev-set cost |
|---|---|---:|
| $f_{L0}$ | year-shifted pairs | 0 |
| $f_L$ | silver + Media Cloud EVENT (dev set as a check) | 0 |
| $P(\hat y\mid y,\Delta)$, about 25 parameters (§4) | silver pairs: conditional on $y$, so selection on prominence does not bias it | 0 |
| … its "not stated" part | dev set or Media Cloud. Wikipedia editors cite articles that *state* facts, so silver overstates reporting | ≈ 2 |
| $P_0$ | reference set, within the block (Murray, 2016) | 0 |
| $\pi_0, \theta_0$ | random siblings | 0 |
| $u_0, u_1$ | reference set (§5) | 0 |
| $a_r, c_r, b, g, \nu, \kappa$ | official texts, plus a news shift $\eta$ (§5) | 0 (η: 1–2 on silver) |
| $\omega_z, T$ | silver tornado-level articles (the within-episode choice) | 0–4 |
| step 1 $\beta$ | dev set | ≈ 19 |
| role model | dev set | ≈ 5 |
| $p_R, p_L, p_T$ | set for error rates, not fitted; need held-out data or CV | — |

That leaves about 25 coefficients on the dev set, so about 250–300 linked
articles. The NIL share in a random Media Cloud/LexisNexis sample is unknown.
Estimate it from the first 100 annotated articles. At 30% NIL, that means about
**400 annotated articles** for development. The **test** set needs another 200–300,
held out by year as in Kai's figure. At 200 links and a precision of 0.9, the
Wilson half-width is ±4 pp.

Fit with L2 penalties or weak priors, and check the calibration slope by bootstrap.
It should be about 1; below 1 means overfitting (Steyerberg, 2019). Rare indicators
(*outside US*, *event name* at episode level: 2–5%) need about 10 occurrences among
the positives, or a prior.

## 4. One model per attribute

**Template.** For every numeric attribute $i$:

$$
P(\hat y\mid y,\Delta) = (1-\epsilon_i)\, g_i(\hat y\mid y,\Delta) + \epsilon_i\, P_0(\hat y),
$$

with "not stated" as an outcome of its own, $P(\text{silent}\mid y,\Delta)$, a
logit in $\log(1+y)$ and $\Delta$. The contamination term $\epsilon_i$ bounds the
log-ratio below by $\log\epsilon_i$, so **one wrong number cannot veto a link**.
That is what replaces hard constraints. "At least $N$" and "more than $N$" are
censored ($P(Y\ge N)$). Vague quantifiers ("dozens") become intervals.

**The example constraint "deaths in the record ≥ deaths in the news" does not
hold.** Measured on articles with a death number:

| tornado-level articles | stated toll above record | equal | below | n |
|---|---:|---:|---:|---:|
| 0–1 d | 67% | 15% | 18% | 143 |
| 2–7 d | 71% | 16% | 13% | 182 |
| > 30 d | 63% | 26–28% | 10–11% | 120 |

Part of this is regex noise: the largest number in the text may be another event's
toll, or an age. But the mechanism is real. In killer-tornado articles, the
tornado's own toll appears in 45% and the *episode's* toll in 20% (n = 453). Even
articles about tornadoes that killed no one carry the episode's toll in 21%
(n = 123). News reports system totals (straight-line wind, flooding, other
tornadoes), state totals and indirect deaths. NWS counts direct deaths only;
Storm Events has `DEATHS_INDIRECT` as well. The one directional effect is weak and
early: tolls rise in the first days ("below" 18% → 10%, "equal" 15% → 27%). So
deaths need a **mixture over aggregation levels** with a lag-dependent undercount,
not a constraint.

| attribute | scale | $g(\hat y\mid y,\Delta)$ | for an episode | params | step |
|---|---|---|---|---:|---|
| deaths | count | levels $k \in$ {tornado, state share of $\varepsilon$, $\varepsilon$, $\varepsilon$ with indirect}: $\sum_k w_k [\eta(\Delta)\,\mathbb 1(\hat y=y_k) + (1-\eta(\Delta))\,\text{NegBin}(y_k e^{\mu(\Delta)}, \phi)]$ | same levels without the tornado | ≈ 6 | 1, 2 |
| injuries | count | as deaths, wider, with vague quantifiers; or merged with deaths as casualties | as deaths | ≈ 4 | 1, 2 |
| intensity (EF + wind) | ordinal 0–5 | $P(\hat y = y) = p(\Delta)$, $\pm1$: $q$, else $\epsilon$; wind → EF interval, or against DAT `peak_wind_mph` | mixture over members, weights by prominence (on silver: whose rating gets reported) | ≈ 4 | 1, 2 |
| path length | $\log \hat y - \log y \sim t_\nu(\mu(\Delta), \sigma)$ | plus a component for one county segment (Storm Events) | mixture over members | ≈ 3 | 2 |
| path width | $\log$ ratio $\sim t_\nu$ ("mile-wide" = 1,760 yd) | | mixture over members | ≈ 2 | 2 |
| number of tornadoes | $\log$ ratio $\sim t_\nu$, early overcount from preliminary reports | | $\varepsilon$ only; our 400 km/6 h episodes may split what news calls one outbreak | ≈ 3 | 1 |
| time of day | circular difference, von Mises + uniform (time-zone and UTC slips) | | — | ≈ 2 | 2 |
| property damage | leave out | | | 0 | |

Rating and wind are one attribute, not two: they say the same thing, and the sum
of LLRs would count it twice.

**Estimation.** Use maximum likelihood on silver pairs (article × true target),
with $\hat y$ from the same extractor that runs in production, so extractor errors
end up in $\epsilon$. Take $P_0(\hat y)$ as the mean of $P(\hat y\mid y_c,\Delta)$
over the *blocked* wrong candidates, not over the whole reference set (Murray,
2016). That makes about 25 parameters, on thousands of pairs.

## 5. Step 2: where the parameters come from

**$u_0 + u_1 L_\tau$.** My reading is that this is the half-width of $R_\tau$
around a straight SPC line, meant to contain the true track ("source clear, but
which estimation?"). Estimate it on tornadoes that have both an SPC line and a DAT
line or polygon:

- Let $h_\tau$ be the directed Hausdorff distance from the DAT geometry to the SPC
  line, i.e. how far the surveyed track strays from it.
- Fit a quantile regression $h_\tau \sim u_0 + u_1 L_\tau$ at $q = 0.9$ (Koenker &
  Bassett, 1978). $R_\tau$ then contains the true track for 90% of SPC-only
  tornadoes.
- $q$ is a choice. Check it through step-2 recall on SPC-only tornadoes in the
  silver set (554 rows have only an SPC track).

**$a_r, c_r, b, g, \nu, \kappa$ from official texts.** Fit them by maximum
likelihood on located phrases ("5 mi N of X") in NWS surveys, Storm Events
narratives and DAT comments, where the track is known. Your note is right that
official authors locate far better than journalists, so do not copy the values.
Use them as priors: $\theta^{\text{news}}_r = \theta^{\text{official}}_r + \eta$
with one shared shift for the scale ($c_r$), and perhaps one for $a_r$, fitted on
silver news. That is 1–2 parameters instead of about 15. Check it against a free
per-relation fit on silver, by cross-validated likelihood. Fit on official texts,
evaluate on news only: Wikipedia passages paraphrase the surveys
([linker_design.md](linker_design.md) §4.2b).

## 6. HeidelTime: worth it?

**What it is.** A rule-based temporal tagger that normalises to TIMEX3
(Strötgen & Gertz, 2010, 2013). In *news* mode it resolves relative expressions
("Sunday night", "yesterday", "last week") against the document creation time. It
was the best system on value normalisation in TempEval-3 (value F1 ≈ 0.78;
UzZaman et al., 2013). It is written in Java, licensed GPL-3, and uses TreeTagger
for part-of-speech tags (TreeTagger has its own non-redistributable licence;
`-pos no` runs without it, at lower quality). Python wrappers exist. Development
has been quiet for years.

**What it would fix for us.** Measured with the current regex
(`stated_dates_typed`, weekday and month–day only):

| lag | any date | $\delta=0$ | $\delta\le1$ | $\delta\le7$ | n |
|---|---:|---:|---:|---:|---:|
| 0–1 d | 95% | 66% | 67% | 94% | 362 |
| 2–7 d | 93% | 84% | 87% | 93% | 456 |
| 8–30 d | 88% | 46% | 50% | 77% | 149 |
| 31–365 d | 81% | 54% | 55% | 57% | 166 |
| > 1 y | 79% | 47% | 47% | 47% | 187 |

The dip at 0–1 days is our bug, not the hard case. In 69 of the 366 fresh articles
(19%), the nearest stated date is 6–7 days off. Most likely this is the rule
"Friday on a Friday = last week" (`linking.py:422`): "early Sunday" in an article
published on Sunday becomes last Sunday. HeidelTime uses tense and context for
exactly this. The regex also has no "yesterday", "last night", "tonight" or
"overnight".

**What it would not fix.**

- **Which date belongs to the tornado.** The funeral, the press conference and
  FEMA's deadline are dates too, and HeidelTime does not link times to events.
- **The night after midnight** (§1.2).
- **Wrong document times.** Some Media Cloud dates are crawl dates.

**Recommendation: benchmark it, then decide.** The silver set gives the truth for
free (1,575 articles with known episode dates). Compare three extractors on the
headline and lead:

- (a) the regex with the same-weekday rule fixed, plus yesterday/last
  night/tonight/overnight;
- (b) HeidelTime in news mode with the publication date as document time;
- (c) the LLM on the vLLM server, given the publication date.

Measure the $\delta = 0$ rate and the share of articles whose only dates are
wrong. Adopt HeidelTime if it beats (a) by about 5 pp at an equal wrong-date rate.
My expectation: the fix in (a) recovers up to 19 pp at 0–1 days, which is most of
the gap. HeidelTime wins on the long tail of expressions, and the LLM is the only
one that can say *which* date is the tornado's. Downloading HeidelTime and
TreeTagger needs your go-ahead.

## 7. To settle with Kai

1. Union semantics per variable: *exists* vs *sum* (§1.2), and $\log n_\varepsilon$
   plus max EF in step 1.
2. $\varnothing$ in step 2, and twins: softmax on cumulative mass, or the
   per-tornado test (§1.4).
3. Role as its own small model. Codebook v2: describes / mentions / anticipates
   against episodes and tornadoes, a shortlist of tornadoes per episode, and the
   rule for an outbreak article that dwells on one tornado (§1.4).
4. $\tilde\beta$ shared with $\beta$, plus offsets (§2).
5. The dev set: about 400 articles, the NIL share measured from the first 100; a
   test set of 200–300, held out by year (§3).
6. Attribute models fitted on silver, with the "not stated" part on the dev set
   (§4).
7. $u_0, u_1$ by quantile regression; official-text parameters as priors with a
   news shift (§5).
8. HeidelTime: the benchmark first (§6).

## References

New here; the rest are in [linker_design.md](linker_design.md#references).

- Firth, D. (1993). Bias reduction of maximum likelihood estimates. *Biometrika* 80(1), 27–38.
- Gelman, A., Jakulin, A., Pittau, M. G. & Su, Y.-S. (2008). A weakly informative default prior distribution for logistic and other regression models. *Annals of Applied Statistics* 2(4), 1360–1383.
- Koenker, R. & Bassett, G. (1978). Regression quantiles. *Econometrica* 46(1), 33–50.
- Peduzzi, P., Concato, J., Kemper, E., Holford, T. R. & Feinstein, A. R. (1996). A simulation study of the number of events per variable in logistic regression analysis. *Journal of Clinical Epidemiology* 49(12), 1373–1379.
- Riley, R. D. et al. (2020). Calculating the sample size required for developing a clinical prediction model. *BMJ* 368, m441.
- Steyerberg, E. W. (2019). *Clinical Prediction Models*, 2nd ed. Springer.
- Strötgen, J. & Gertz, M. (2010). HeidelTime: high quality rule-based extraction and normalization of temporal expressions. *SemEval-2010*, 321–324.
- van Smeden, M., Moons, K. G. M., de Groot, J. A. H., Collins, G. S., Altman, D. G., Eijkemans, M. J. C. & Reitsma, J. B. (2019). Sample size for binary logistic prediction models: beyond events per variable criteria. *Statistical Methods in Medical Research* 28(8), 2455–2474.

*To verify before citing: the author list of van Smeden et al. (2019), the
TempEval-3 value F1 for HeidelTime, and HeidelTime's current release state. These
were written from memory.*
