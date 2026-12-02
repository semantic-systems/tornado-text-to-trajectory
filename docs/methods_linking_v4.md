# 2 Methods

*Draft v4 (29 November 2026), revised from v3 after the meeting of 29 November; the changes are listed at the end. Figures quoted from the repository are those of the stage reports of November 2026 and change with reruns. ⟨Angle brackets⟩ mark values or rules still to be set.*

## 2.1 Task and targets

The reference set has two levels. A *tornado* $\tau \in \mathcal{T}$ is one whole track. An *episode* $\varepsilon \in \mathcal{E}$ is a set of tornadoes close in space and time (Section 2.2); episodes partition $\mathcal{T}$. An episode is an operational grouping for linking, not a meteorological entity. Every target $c \in \mathcal{E} \cup \mathcal{T}$ has a geometry $G_c$, a time interval $I_c = [s_c, e_c]$ and attributes $\mathbf{y}_c$ (rating, deaths, injuries, path length, time of day). For an episode, $G_c$ is the union of the member geometries, $I_c$ spans the member intervals, and counts are totals.

A news article $a$ has a publication date $t_a$, a publisher, and a text divided into headline, dateline, lead and body.

Linking assigns to each article a set $L_a$ of triples $(c, \rho, p)$ with a target $c$, a role $\rho$ and a probability $p$. The roles are

- *reports*: the article reports on $c$: that it happened, its damage, casualties or aftermath, or a later look back. It need not be the article's main subject;
- *anticipates*: the article was published before $c$ and forecasts it. This role exists at episode level only.

$L_a = \emptyset$ (NIL) denotes an article that refers to no event in the reference set. The task is event linking with a NIL option (Shen et al., 2015; Yu et al., 2023).

An article *reports a tornado* $\tau$ if it contains location language that refers to the track of $\tau$. An article that reports an episode of $n$ tornadoes can thus report any number of them, from none (a state-wide summary) to all $n$.

Linking proceeds in two steps.

- **Step 1** gives each candidate episode a probability $p_{a\varepsilon}$ that the article reports or anticipates it. It uses time, attributes and location at county and state resolution only.
- **Step 2** gives each tornado of a reported episode a probability that the article reports it. It uses the location language of the article at full resolution, and nothing else. Attributes stay at episode level, so an article that describes two tornadoes of different rating need not be split into sub-events.

Every tornado of a reported episode is linked, with its probability. The data set is released with recommended thresholds (Section 2.8), not with hard decisions.

This separation is a design constraint: fine-grained location language sets the probabilities of the tornadoes of an episode that is already linked, but it can neither create nor remove an episode link. Section 2.11 tests whether the resulting links are an unbiased sample for evaluating methods that locate events from text.

![Figure 1](figures/linking_method_v4.svg)

**Figure 1.** The linking procedure (Sections 2.1 and 2.4–2.10). **a**, An episode $\varepsilon$ holds one or more tornadoes $\tau$. An article $a$ *reports* an episode with probability $p_{a\varepsilon}$, and then every tornado of the episode is linked with its own probability $p_{a\tau}$. Here two of the three tornadoes are reported. An article $a'$ published before an episode $\varepsilon'$ *anticipates* it; an article without links is NIL. **b**, Each location mention keeps its zone $z_m$ and relation class $r_m$. The readings of a place name $X$ are kept from the first non-empty tier, here the state of the dateline, the $k$ most populous with equal weights $q_{mj}$. Step 1 sees each reading only through its county and state, Step 2 through its footprint $F_{mj}$ (orange; north up). "The X tornado" is an inclusion mention of X. **c**, An episode is a candidate if it starts between $W$ days before and one day after publication $t_a$, starts up to eight days after it (forecasts, dotted), or lies within one day of a stated date $D$. **d**, Step 1: the features $\mathbf{x}_{a\varepsilon}$ of an article–episode pair, which of them have coefficients in $\boldsymbol{\beta}$ and, for forecast pairs (dotted), in $\tilde{\boldsymbol{\beta}}$, and the formulas of three kinds of feature. Each attribute is compared with an aggregate of the episode. Location enters no finer than a county, and there is no event-name feature. Every pair keeps its probability; $p_R$ and $p_L$ are recommended thresholds. **e**, Step 2 scores each tornado of a reported episode by location language alone. A straight SPC line has an extra buffer $u_0 + u_1 L_\tau$. The distance from a footprint $F_{mj}$ of area $A_{mj}$ to a tornado's track or report points $R$ has a point mass at zero and a heavy tail, for related ($f_r$) and unrelated ($f_0$) mentions. Their ratio $\rho_r$ gives the evidence $\lambda_m$ of the mention for each tornado, which cannot fall below $\log \omega_{z_m,n_m}$. Each tornado gets its own probability $\sigma(\alpha + \Lambda_a(\tau)/T)$; the probabilities need not sum to one, so $\tau_2$ and $\tau_3$ both pass the recommended threshold $p_T$. **f**, The data set each parameter is estimated from (filled), takes its prior or first estimate from (open), or is checked on (diamond), and the split into development and test years; the test years shown are illustrative. Blue marks tornado geometry, orange footprints derived from text. Curves in **e** are computed from the model with illustrative parameters ([scripts/figures_linking_method_v4.py](../scripts/figures_linking_method_v4.py)).

## 2.2 Reference data

**Population.** The population is the reviewed whole-track tornado list of the Storm Prediction Center (SPC) for 2010–2025: 20,164 tornadoes. Surveyed geometry comes from the NWS Damage Assessment Toolkit (DAT). NCEI Storm Events supplies narratives and a cross-check: its county segments are chained into whole tornadoes and matched to SPC tracks (98.3% of chains match one track).

**Tornadoes.** A tornado is

- a *DAT tornado*: a DAT survey matched to an SPC track by space and time (10,959), or
- an *SPC tornado*: an SPC track that no DAT survey covers (8,346).

The 357 DAT surveys without an SPC track belong to no episode and are not linking targets. DAT coverage rises from 2% of SPC tornadoes in 2010 to 89% in 2025 and is not random within a period: in 2020–2025 it covers 64% of tracks under one mile against 97% of tracks of 15 miles or more, and about 25% of tornadoes in the Mountain and Pacific divisions against 99% in the East South Central division.

**Geometry.** $G_\tau$ depends on the geometry type, which is stored with each tornado and reported in all results:

| Type | Tornadoes | $G_\tau$ |
| --- | ---: | --- |
| DAT line with polygon | 2,873 | the damage polygon |
| DAT line | 6,968 | the surveyed line, buffered by half the recorded width |
| DAT polygon only | 1,475 | the damage polygon |
| SPC line | 6,816 | the straight start–end line, buffered by half the recorded width plus $u(L_\tau) = u_0 + u_1 L_\tau$ |
| SPC point | 1,530 | the start point, buffered by ⟨$u_p$⟩ |

Counts include the 357 DAT surveys without an SPC track. The allowance $u$ grows with path length $L_\tau$ and is estimated from the tornadoes that have both a surveyed and a straight line (Section 2.8).

**Report points.** NWS Local Storm Reports (LSRs) give the time and coordinates of individual reports. Only reports from storm surveys are used: they record damage the survey confirmed, whereas reports from spotters, the public or the media precede the survey and partly share a source with the news. Each survey LSR is assigned to the one tornado it is about; 59% of DAT tornadoes and 27% of SPC tornadoes have at least one. The report points $R_\tau$ of a tornado mark where damage was found, which a straight track line does not show. They are given as a distance and direction from a place, so each point carries the point-radius uncertainty of that description (Wieczorek et al., 2004).

**Episodes** are formed by single linkage on SPC tracks: two tornadoes are joined if their tracks lie within 400 km and their time intervals within 6 h of each other. The rule was chosen among 21 candidate groupings (convective day, time gap after Fuhrmann et al., 2014, space–time linkage, ST-DBSCAN after Birant & Kut, 2007, kernel density after Shafer & Doswell, 2011). It keeps together 98% of the tornado pairs that a forecast office recorded in one Storm Events episode and splits 4.2% of those episodes. Against SPC watches, the only reference that spans offices, 99% of the pairs it groups lie within one watch system, and it keeps 98% of the pairs of one watch sequence together. There are 4,325 episodes. 53% hold one tornado; 196 episodes of 20 or more tornadoes hold 40% of all tornadoes; the largest holds 291; no episode lasts longer than 50 h or extends beyond 2,537 km. Single linkage can chain distinct systems; the watch-system score bounds how often it does. The comparison is given in ⟨Supplement⟩.

**Time.** Start and end times are those of the SPC track where DAT's entry is wrong or missing (1,164 tornadoes). All times are in UTC; the *local date* of a tornado is its start in local civil time.

**Attributes.** Rating, deaths and injuries are SPC's where a tornado has an SPC track. DAT and SPC agree on the rating for 98.3% and on deaths for 99.5% of tornadoes; differences are flagged.

**Administrative geography.** Each tornado has the counties it crosses, from the NWS county polygons of its year, and the populated places near it, from GNIS with 2024 Census populations.

**Event names.** No official database has a name field. Name candidates are the headings of survey-statement sections and DAT's free-text event identifier, cleaned and checked against nearby places; 8,492 tornadoes have one. They are local labels. Names coined by the media (for example for the Joplin tornado of 2011, which has no label and no DAT survey) are not covered. The names are kept in the reference set but are not used for linking: a name such as "the Mayfield tornado" is a town name, and a name feature would let sub-county location language create links (Section 2.6). In news, a name enters as a location mention (Section 2.4).

**Official texts.** Four kinds of text describe a tornado in the forecast office's own words: survey statements (a section matched by its stated coordinates for 6,257 tornadoes), Storm Events narratives (18,966 tornadoes), DAT comments (7,850) and LSR remarks. Texts of one tornado often copy each other; texts that share tornado-specific wording are grouped into one *account* (for tornadoes with two or more texts, 63,016 texts form 44,855 accounts). Official texts are not linking targets. They serve three purposes: estimating the location model (Section 2.8), measuring copied wording in news (Section 2.10), and a reference point for downstream methods (Section 2.11).

**Watches.** SPC tornado and severe-thunderstorm watches with their counties and times are linked to tornadoes; 74% of tornadoes occurred in a watch.

## 2.3 News corpus

**Sources.** Two corpora supply article bodies.

- *LexisNexis*: 24,917 articles from 1,487 sources, one query's complete export, with full text. It includes wire services, press-release wires and non-US outlets. 20,138 bodies are distinct.
- *Media Cloud*: 491,432 index rows (266,258 distinct headlines) from US national, state and local collections. Bodies were retrieved from the live page or the Internet Archive for the 48,741 stories whose headline reports a tornado event; 32,272 bodies pass checks that the page is the article its headline names.

A third index, GDELT, gives links without text and is not linked until bodies are retrieved. The two corpora overlap little (under 2% of Media Cloud stories have a LexisNexis counterpart). Bodies are held for text and data mining and released as ⟨links and derived annotations / on request⟩.

**Relevance labels.** A locally hosted language model ⟨model, version⟩ labels each distinct body as `EVENT` (a tornado occurred), `PROSPECTIVE` (forecast or warning only), `NOT_TORNADO_EVENT` or `UNCLEAR`, with flags for passing mention, round-up, retrospective, press release and other hazard. Three draws per text give a self-consistency score. The labels do not gate linking; they enter Step 1 as features, so their errors are measured with the links (Section 2.9).

**Scope.** The linked population is every article with a usable body. For Media Cloud this is conditional on the headline label, whose recall is measured on a separate sample of ⟨n⟩ stories with other headline labels.

**Publication date.** Both corpora give a date without a time for most articles. Lags are therefore in whole days, and an article dated on the local date of an event may precede or follow it.

**Publisher and dateline.** The publisher's state is taken from ⟨outlet table⟩ where the outlet is local or regional; wire services and national outlets have none. A dateline is present in 29% of LexisNexis articles. It is not treated as a location mention: for wire copy it usually names the place of the event, for other articles the place of writing.

## 2.4 Pre-processing

**Copies of one story.** Articles are compared by the resemblance of their $w$-shingle sets (Broder, 1997), within and across corpora. A *copy group* is a set of articles in which every pair has resemblance of at least $\theta_{\text{dup}}$. Containment alone does not merge articles, so a brief quoted inside a round-up stays separate. Each copy group is linked once, through its longest member, with $t_a$ set to the earliest publication date in the group.

**Temporal expressions** are extracted and normalised relative to $t_a$ with ⟨HeidelTime 2.2.1 in news mode (Strötgen & Gertz, 2013) / the language model / the rule set⟩, after curly apostrophes are made straight. The choice rests on a benchmark on the silver validation slice (Section 2.9). Among 166 dated articles, the closest stated day falls on the target's dates for 72% with HeidelTime, 71% with a rule set of weekday, month–day and relative-day patterns, and 62% with the linker's first rule set, which read a weekday named on the same weekday as a week earlier. A language model (Qwen3-14B, temperature 0, asked for the same normalised day expressions) reaches 74%, and 77% with its reasoning turned on. None of the differences between HeidelTime, the rule set and the language model is significant (exact McNemar tests: HeidelTime vs rule set p = 0.75; reasoning model vs HeidelTime p = 0.14). The language model's errors differ in kind: weekday arithmetic, anchoring on a later update stamp instead of the publication date, and repetition on long articles.

**Location mentions.** Toponyms are recognised by named-entity recognition combined with gazetteer matching (Hu, X. et al., 2023). Complex and compositional descriptions are parsed by the language model into a structured form (Hu, Y. et al., 2023; Laparra & Bethard, 2020; Masis & O'Connor, 2026). The model returns spans and labels only; it resolves nothing and supplies no coordinates. Prompt and decoding settings are given in ⟨Appendix⟩.

Each mention $m$ has a text span, a zone $z_m$ (headline, lead, body), one or two anchor toponyms, a relation class $r_m$ and, where stated, a distance and a compass direction. A larger place named with a toponym ("Moore, Oklahoma") belongs to the same mention. Place names used non-literally (Gritta et al., 2017) are excluded. A place name that modifies an event noun ("the Joplin tornado") is a literal mention of class *inclusion* (Gritta et al., 2020). This is the only way an event name enters linking. In the silver validation slice, 17% of articles name the tornado after one of its places, mostly in headline style ("Winterset tornado victims"); 4% write "the X tornado". In 2% the name is the only spatial relation the article gives for X.

**Toponym resolution** is deterministic and uses only the article, never the candidate events. It uses sub-county gazetteers; Step 1 receives only the county and state of each reading (Section 2.6). Gazetteers are:

- states and the NWS county polygons of the publication year;
- GNIS populated places with Census populations;
- ⟨named roads and structures: source to be added; see the pilot count in Section 2.9⟩;
- GeoNames at country and first-order level, to recognise places outside the United States.

For an anchor, the *readings* are all gazetteer features bearing the name. Readings are filtered by the first of these tiers that is not empty:

1. features inside the larger place named with it;
2. features in the state of the dateline or of the publisher (Lieberman et al., 2010);
3. features in a state named elsewhere in the article;
4. all features.

Within the tier, the $k$ most populous readings are kept (Amitay et al., 2004; Kamalloo & Rafiei, 2018), with equal weights $q_{mj} = 1/k_m$.

**Footprints.** Each reading $j$ of a mention has a footprint $F_{mj}$ built according to its relation class (spatial role labelling; Kordjamshidi et al., 2011):

| Relation class | Example | Footprint |
| --- | --- | --- |
| inclusion | *in*, *hit*, *through* X | X |
| proximity | *near*, *outside* X | X |
| none | bare mention of X | X |
| direction | *north of* X | X, with a direction term (Section 2.7; Frank, 1992) |
| sub-region | *northern* X | the part of X in the stated compass sector from its centroid |
| offset | *5 miles north of* X | X displaced by the stated distance within the stated compass sector, with point-radius uncertainty for rounded distances (Wieczorek et al., 2004; Guo et al., 2008) |
| betweenness | *between* X *and* Y | the segment joining X and Y |
| ⟨route, intersection⟩ | *along* road X; X *and* Y | ⟨the road clipped to the article's counties; the intersection points⟩ |

## 2.5 Candidate generation

Candidates are episodes. Dates are local dates. The candidate set $C_a$ contains every episode $\varepsilon$ that meets one of three conditions:

1. **After the event:** the start date of $\varepsilon$ lies in $[t_a - W,\; t_a + 1\,\mathrm{d}]$, with $W = $ ⟨30 d⟩. The one day absorbs differences between the outlet's and the event's calendar date. $W$ is fixed at the ⟨99th⟩ percentile of the lag observed in the development set.
2. **Before the event:** the start date lies in $[t_a,\; t_a + 8\,\mathrm{d}]$, the horizon of the SPC convective outlooks. These candidates are eligible for the role *anticipates*.
3. **Stated date:** the article states a date $D$ with $s_\varepsilon - 1\,\mathrm{d} \le D \le e_\varepsilon + 1\,\mathrm{d}$.

v3 had a fourth condition, an event name of a tornado of $\varepsilon$ found in the article. It is dropped for the reason given in Section 2.6. Old retrospective articles that state neither a date nor a recent lag are the cost; candidate recall (Section 2.10) measures it.

An episode that starts on $t_a$ or the day after meets conditions 1 and 2; its role is decided in Section 2.6.

## 2.6 Step 1: linking to episodes

Each article–episode pair is classified as link or non-link, as in probabilistic record linkage (Fellegi & Sunter, 1969) in its supervised form (Binette & Steorts, 2022).

**Features.** A pair $(a, \varepsilon)$ has the feature vector $\mathbf{x}_{a\varepsilon}$:

- **Stated date.** Let $\delta$ be the distance in days from the closest stated date to $I_\varepsilon$. Three indicators: $\delta = 0$, $\delta \le 1$ and $\delta \le 7$. A fourth marks articles that state no date.
- **Publication lag.** $\log f_L(\Delta) - \log f_{L0}(\Delta)$, with $\Delta$ the days from the start date of $\varepsilon$ to $t_a$, and $f_L$, $f_{L0}$ its distributions for linked and non-linked pairs.
- **Attributes.** One feature per attribute $i$ stated in the article, $\log P_i(\hat{y}_i \mid y_{\varepsilon i}, \Delta) - \log P_{0,i}(\hat{y}_i)$, and 0 if the article does not state it. The article's one value per attribute is compared with one aggregate of the episode, never with its members, so the article need not be split into sub-events. Each attribute has its own error model of the form
  $$P_i(\hat y \mid y, \Delta) = (1-\epsilon_i)\, g_i(\hat y \mid y, \Delta) + \epsilon_i\, P_{0,i}(\hat y),$$
  where the contamination $\epsilon_i$ bounds the log-ratio below, so that one wrong number cannot veto a link. $P_{0,i}$ is the distribution of $\hat y$ over the wrong candidates of the same article (Murray, 2016). Stated bounds ("at least 20") are censored, and vague quantifiers ("dozens") are intervals. The models are:
  - deaths, against the total direct deaths of $\varepsilon$: if the total is 0, a stated death count has probability $\epsilon_i P_{0,i}$. Otherwise it is either exact, with probability $\pi(\Delta)$, or negative binomial with mean $y\, e^{\mu(\Delta)}$ and dispersion $\phi$; $\pi$ and $\mu$ are linear in $\log(1 + \Delta)$. In the silver validation slice, a stated count equals the episode total in 21% of articles, exceeds it in 51% and falls short in 28%, so the model is not one-sided;
  - injuries, against the total: negative binomial with mean $y\, e^{\mu(\Delta)}$;
  - rating, against the highest rating in $\varepsilon$, with wind speeds mapped to EF classes: the stated rating equals it with a weight $p(\Delta)$ and lies $k \ge 1$ classes below it with weight $(1 - p(\Delta))\, q^k$; a higher rating has probability only through $\epsilon_i$;
  - number of tornadoes, against $n_\varepsilon$: $\log \hat y - \log n_\varepsilon$ follows a discretised $t_3(\mu(\Delta), \sigma)$. ⟨Kept if its coefficient is distinguishable from 0.⟩

  Path length, width, time of day and damage describe one tornado, not an episode, and are not used.
- **County and state.** The expected share of the article's located mentions whose county, and whose state, is crossed by a tornado of $\varepsilon$, taken over readings with weights $q_{mj}$.
- **Dateline and publisher.** Indicators that the county and the state of the dateline place, and the publisher's state, are crossed by a tornado of $\varepsilon$; indicators that each is unknown.
- **Foreign share.** The share of toponyms that resolve outside the United States.
- **Relevance.** The relevance label, its flags and its self-consistency.
- **Watch** (pairs from condition 2 only). The share of the article's counties and states that lie in a watch linked to a tornado of $\varepsilon$.

No feature uses a location finer than a county. Toponyms are resolved with sub-county gazetteers (Section 2.4), but only the county and state of each reading enter Step 1. v3 also had an event-name feature. It is dropped: every name candidate is a town name, so the feature would let sub-county location language create links, and an evaluation of georelating on the automatic links would be selected on that language (Section 2.11).

**Model.** The link probability is

$$
p_{a\varepsilon} = \sigma\big(\beta_0 + \boldsymbol{\beta}^{\top} \mathbf{x}_{a\varepsilon}\big),
$$

with $\sigma$ the logistic function. The intercept carries the base rate of links. The weights absorb dependence between features, so no independence assumption is needed. Pairs from condition 2 use separate coefficients $\tilde{\beta}_0$ and $\tilde{\boldsymbol{\beta}}$, on the features publication lag, state, publisher, relevance and watch only.

**Recommended thresholds.** Every candidate pair keeps its probability $p_{a\varepsilon}$ in the release (pairs below ⟨0.01⟩ are dropped for size). The release recommends a threshold: a pair is

- a link if $p_{a\varepsilon} \ge p_L$;
- in the review band if $p_R \le p_{a\varepsilon} < p_L$;
- not a link otherwise.

An article with no pair at or above $p_L$ is NIL.

**Roles.** A link made by the condition-2 model has the role *anticipates*. For an episode that meets conditions 1 and 2, the model with the higher probability decides. All other links have the role *reports*.

## 2.7 Step 2: tornadoes within the episode

Every tornado of an episode with a *reports* link gets a probability that the article reports it. The candidates are the siblings $S$, the tornadoes of $\varepsilon$. An *anticipates* link is not refined. In an episode of one tornado, the tornado's probability is $p_{a\varepsilon}$.

**Mention evidence.** For a mention $m$ and a sibling $c$, let $d_{mj}(c)$ be the distance between $F_{mj}$ and $G_c \cup R_c$, the track and the report points of $c$, with $d = 0$ if they intersect, and $A_{mj}$ the area of $F_{mj}$. The distance has a hurdle distribution, one part for touching and one for the distance otherwise:

$$
f_r(d \mid A) = \pi_r(A)\,\mathbb{I}[d = 0] + \big(1 - \pi_r(A)\big)\,\mathbb{I}[d > 0]\; t^{+}\!\big(d;\, \theta_r(A), \nu\big),
$$

$$
\operatorname{logit} \pi_r(A) = a_r + b \log A, \qquad \log \theta_r(A) = c_r + g \log A,
$$

where $t^{+}$ is a half-Student-$t$ density with scale $\theta$ and $\nu$ degrees of freedom. Both the chance of touching and the typical distance thus depend on the relation class and on the size of the anchor, as studies of vague spatial language require (Carlson & Covey, 2005; Hall et al., 2011; Derungs & Purves, 2016; Stock & Yousaf, 2018; Aflaki et al., 2022). $f_0$ has the same form, with its own $\pi_0(A)$ and $\theta_0(A)$, and describes the distance between a mention and a sibling it does not refer to. The kernel is their ratio,

$$
\rho_r(d, A) = \frac{f_r(d \mid A)}{f_0(d \mid A)} .
$$

For the class *direction*, $\rho_r$ is multiplied by $\pi\, v(\varphi; \kappa)$, where $v$ is a von Mises density on $[0, \pi]$ and $\varphi$ is the smallest angle between the stated compass sector and the bearings from the anchor to points of $G_c$; $\varphi = 0$ if any part of $G_c$ lies in the sector.

Mentions with identical footprints are merged into one mention $m$, which takes the zone and relation class of its first occurrence and records the number $n_m$ of occurrences. Its distance evidence is counted once, since repeated names are not independent measurements of where the tornado was. Repetition instead makes it less likely that a mention is unrelated to the event: with probability $\omega_{z,n}$, depending on the zone $z$ and on $n \in \{1, 2, \ge 3\}$, it is; its contribution is then the same for all siblings. The log-likelihood of mention $m$ under sibling $c$ is

$$
\lambda_m(c) = \log\Big[(1 - \omega_{z_m,n_m}) \sum_{j} q_{mj}\, \rho_{r_m}\!\big(d_{mj}(c), A_{mj}\big) + \omega_{z_m,n_m}\Big] \;\ge\; \log \omega_{z_m,n_m}.
$$

The lower bound limits the weight of any single mention.

**Score.** The score of sibling $c$ is

$$
\Lambda_a(c) = \sum_{m} \lambda_m(c).
$$

It has no attribute term: attributes describe the episode (Section 2.6), and comparing them with single tornadoes would require splitting the article into sub-events. Each $\lambda_m$ is a log-ratio against an unrelated mention, so $\Lambda_a(c) = 0$ means that the article's places fit $c$ no better than chance.

**Probability.** Each sibling gets its own probability,

$$
P(a \text{ reports } c \mid a \text{ reports } \varepsilon) = \sigma\big(\alpha + \Lambda_a(c)/T\big),
$$

with an intercept $\alpha$, the base rate of reported tornadoes within a reported episode, and a temperature $T$ that corrects over-confidence from residual dependence between mentions (Guo et al., 2017). The probabilities do not sum to one over $S$. An article can report two tornadoes (twins) as confidently as one, and a state-wide summary can report none in particular. The link probability is $p_{ac} = p_{a\varepsilon} \cdot P(a \text{ reports } c \mid a \text{ reports } \varepsilon)$, and the release recommends a threshold $p_T$ on it.

⟨Open: a softmax over the siblings, $\exp(\Lambda_a(c)/T) / \sum_{c' \in S} \exp(\Lambda_a(c')/T)$, distributes one unit of mass over the episode and reads as "which tornado, if one". It makes a probability depend on the size of the episode, though: an article that covers all tornadoes evenly gets $1/n$ for each, so one threshold cannot serve episodes of 3 and of 100 tornadoes. Per-tornado probabilities are used until this is settled.⟩

The verbatim overlap between an article and the official texts of a linked target is recorded with each link and enters no score. It is measured as the share of the article's tokens that lie in word runs shared with those texts and rare in the texts of other tornadoes (Clough et al., 2002), the measure that defines accounts in Section 2.2.

## 2.8 Parameter estimation

**From the reference set alone.**

- $u_0, u_1$: from the DAT tornadoes, which have both a surveyed geometry and a straight SPC line.
- $P_0$: the attribute distributions over all episodes.

**From pairs that are non-links by construction.** $f_{L0}$ is estimated from *year-shifted* pairs: each article's publication date is moved by $-2$, $-1$ and $+1$ years and paired with the episodes in the window of condition 1 around the shifted date. Such an episode cannot be the one a current report is about, and the pairs keep the season and the clustering of tornadoes in time. Anniversary coverage is the exception, so a pair is dropped if the article contains a name candidate of the episode, states a date within one day of $I_\varepsilon$, or is flagged as retrospective. The estimate is checked against the annotated non-links of the development set. $f_0$ is estimated from mentions paired with random siblings.

**From official texts.** For an official text, the tornado it describes is known. This gives a large labelled set for Step 2 without annotation: for each account of a tornado in an episode of two or more tornadoes, its representative text, with stated coordinates removed, is processed as in Section 2.4, and the kernel parameters $a_r, c_r, b, g, \nu, \kappa$ are fitted by maximum likelihood so that the text selects its own tornado among its siblings. Tornadoes are split by episode as in Section 2.9. Official texts are written by surveyors from the survey, so their location language is more exact than that of news; the estimates serve as priors, not as final values (distant supervision; Mintz et al., 2009).

**From the silver validation slice** (Section 2.9), by maximum likelihood:

- the attribute error models $g_i$ and $\epsilon_i$, from (article, true episode) pairs, with $\hat y$ from the extractor used in production, so that extraction errors end up in $\epsilon_i$. They are conditional on the recorded value, so the slice's lean towards prominent events does not bias them;
- a first estimate of $f_L$, checked against the development set;
- a common shift of the official-text kernel scales towards news.

**From the development set** (Section 2.9), by maximum likelihood with design weights:

- $f_L$, from linked pairs;
- $\beta_0, \boldsymbol{\beta}$ and $\tilde{\beta}_0, \tilde{\boldsymbol{\beta}}$, with an $L_2$ penalty;
- the kernel parameters, from annotated mention–target pairs, with priors centred on the official-text estimates. Classes with fewer than ⟨$n_{\min}$⟩ annotated mentions share the parameters of *proximity*;
- $\omega_{z,n}$, $\alpha$ and $T$.

**Recommended thresholds.** $p_R$, $p_L$ and $p_T$ are set on out-of-fold predictions from cross-validation grouped by episode. Each of $p_L$ and $p_T$ is the lowest value at which the lower 95% confidence bound of precision reaches the target ⟨$\pi^{*}$⟩. $p_R$ is the value below which ⟨1%⟩ of true links fall.

**Fixed in advance:** $w$, $\theta_{\text{dup}}$, $k$, the lead length, the one-day and eight-day margins.

**Protocol.** The analysis plan, including this section and Sections 2.9 to 2.11, is registered at ⟨OSF⟩ before the test set is used. The test set is used once (Kaufman et al., 2012).

## 2.9 Gold standard

**Sample.** Copy groups are drawn at random from the whole linked population, whatever their relevance label, separately within cells defined by corpus, period (2010–2015, 2016–2020, 2021–2025), outlet type and relevance label. `UNCLEAR` labels and low self-consistency are over-sampled. The cells do not depend on any linking output. Inclusion probabilities are recorded and used as design weights (Olofsson et al., 2014). The sample size is set so that precision near ⟨0.90⟩ is estimated to within ⟨±0.05⟩ in the smallest reported cell, which needs about 140 evaluated links per cell before allowing for clustering.

**Silver set.** The news that Wikipedia articles cite, linked through the passages that cite them (2,337 texts in 2,301 copy groups), is split by episode group. Episodes are joined when one article or copy group links to several of them. The split puts 10% of the copy groups into a *validation slice* (231 copy groups, 37 episodes) and holds out the rest. Groups are few and of very unequal size, so the slice is the best-balanced of 5,000 random draws (rerandomisation; Morgan & Rubin, 2012), balanced on link level, corpus, period, geometry, strength and lag. The held-out rest is not read before ⟨its registered use⟩. The silver set has no NIL and no *anticipates*, and it leans towards prominent events; it is used only where Section 2.8 says so.

**Split.** Development and test sets share no episode. The test set consists of whole years, with episodes within ⟨7 d⟩ of a boundary removed (Roberts et al., 2017). ⟨Test years are chosen to include years with high and with low DAT coverage.⟩

**Annotation.** Annotators follow a written codebook ⟨v2⟩. They read the full body and search the full reference set through a map and query interface. They see no candidate list, no relevance label and no system score. They record:

- whether the article reports a tornado event, forecasts one, or neither. This also measures the relevance labels;
- the episodes the article reports or anticipates, and for each reported episode the tornadoes whose track the article's location language refers to. Annotators see the episode, its tornadoes ranked by the location model, and "none of these";
- for each reported tornado, the *extent*: whether the article describes the whole track, part of it, or this is unclear;
- for NIL, the subtype: event outside the United States or the period, tornado not in the SPC list, damage later attributed to non-tornadic wind, forecast with no matching episode, preparedness piece, press release, non-literal use;
- in the development set, for each location mention, the linked tornado it refers to, or none.

**Pilot.** Before the main annotation, ⟨100⟩ articles are annotated to count road, intersection and structure mentions, which decides whether those gazetteers and relation classes are built, and to check the codebook.

**Agreement.** ⟨20%⟩ of copy groups are annotated twice and disagreements adjudicated by a third annotator. Agreement on link sets is reported as Krippendorff's $\alpha$ with the MASI distance (Passonneau, 2006), and on NIL as Cohen's $\kappa$ (Artstein & Poesio, 2008).

## 2.10 Evaluation

**Link metrics.** Precision, recall and $F_1$ are computed per level at the recommended thresholds. Average precision is reported over all thresholds. At tornado level, the pairs are all tornadoes of the gold-reported episodes, and a pair is positive if the annotators marked the tornado as reported. Links in the review band count as non-links; the review rate is reported, and a second set of results treats reviewed links as corrected. Results are micro-averaged with design weights.

**Further metrics.**

- role accuracy among correct links;
- precision per NIL subtype;
- recall of the candidate set;
- the number of tornadoes per reported episode at or above $p_T$, against the gold number, by episode size;
- for tornado-level links, the distance between the linked and the gold track, summarised by its median and by the area under the cumulative error-distance curve (Gritta et al., 2020);
- Brier score and reliability diagrams (Dimitriadis et al., 2021).

**Uncertainty.** Intervals are 95% percentile intervals from a bootstrap that resamples episodes. News coverage is concentrated on few, deadly episodes, so the number of episodes behind each estimate is reported with it. Systems are compared by paired bootstrap (Dror et al., 2018).

**Baselines,** scored on the same test set:

- *rule*: an off-the-shelf geoparser (Halterman, 2023), then the nearest track on the stated or publication date;
- *text*: BM25 and a bi-encoder with cross-encoder re-ranking between article and official texts (Wu et al., 2020);
- *LLM*: a model given the article and the candidate records (Peeters et al., 2025);
- *Step 1 only*.

**Ablations.** Step 1 without each feature group, and with the event-name feature of v3, to show what the constraint of Section 2.1 costs. Step 2 with a binary intersection test, without report points, without the size terms $b$ and $g$, without the hurdle, with equal $\omega_{z,n}$, with $k = 1$, with kernel parameters from official texts only, and with a softmax over the siblings instead of per-tornado probabilities.

**Component checks.** Per-class precision and recall of the location parser; accuracy of temporal normalisation (Section 2.4: the benchmark of the taggers) and of toponym resolution on annotated samples; the share of unresolved mentions by feature type; accuracy of Step 2 on held-out official texts, by kind of text.

**Breakdowns.** All results are reported by corpus, period, geometry type, rating, deaths (none, 1–9, 10 or more), episode size, census division, publication lag, and whether the article precedes the first survey text of its tornado (Liu et al., 2022).

**Source dependence.** Forecast offices take reports from the press, and the press copies survey statements. Results are reported separately for tornadoes with an LSR sourced from broadcast media or a newspaper, and, for those, without attribute features. The precision of links with a verbatim overlap of at least ⟨$n$⟩ tokens is reported separately for articles published before and after the first survey text.

## 2.11 Validity for downstream use

The links pair news text with event geometry and support the development and evaluation of methods that locate events from text (georelating; Moltzen, Huang & Usbeck, 2025; Moltzen & Usbeck, 2025).

**Benchmark.** The benchmark is the human-linked test set, restricted to tornadoes with surveyed (DAT) geometry that the annotators marked as reported. Tornadoes with only a straight SPC line or a point are linking targets, so that their articles are not forced onto a neighbour, but they are not ground truth for locating. The benchmark therefore inherits DAT's coverage: it under-represents early years, short tracks and the western United States (Section 2.2), and results are reported separately for these groups. The automatic links are silver data for training and development. Their use rests on three claims, tested in this order.

**Claim 1: the labels are correct.** This is the precision of the automatic links at episode and at tornado level on the test set (Section 2.10). It requires no downstream system.

**Claim 2: the sample is not selected on location language.** An evaluation on the automatic links is biased if the chance that a link is produced depends on how the article describes the location. Step 1 excludes this by construction for episode-level links, down to county resolution: it has no event-name feature and sees toponyms only through their county and state. Step 2 sets tornado probabilities from location language alone, so any set of tornado links cut at $p_T$ is selected on it. This is tested.

- *Condition.* Let $K_a = 1$ if the pipeline produces the correct link for a gold-linked article $a$ at a given level. Let $\mathbf{h}_a$ describe its location language: relation classes present, number of mentions, presence of offsets, distance of the mentions from the gold track, zones. Let $\mathbf{v}_a$ hold covariates unrelated to that language: number of siblings, lag, corpus, outlet type, geometry type. Selection is ignorable if $K_a$ is independent of $\mathbf{h}_a$ given $\mathbf{v}_a$ (Little & Rubin, 2019).
- *Test.* On the test set, a logistic model $\eta(\mathbf{h}, \mathbf{v}) = P(K = 1 \mid \mathbf{h}, \mathbf{v})$ is compared with the model without $\mathbf{h}$ by a likelihood-ratio test, and the fitted dependence on each component of $\mathbf{h}$ is reported with its interval. A non-significant test on a sample of this size does not establish independence, so the correction is applied in either case.
- *Correction.* Each automatic link carries the weight $1 / \hat{\eta}(\mathbf{h}_a, \mathbf{v}_a)$, truncated at its ⟨99th⟩ percentile (Horvitz & Thompson, 1952).

Claims 1 and 2 together imply that a method's expected score on the weighted automatic links equals its score on human links, as far as $\mathbf{h}$ captures the relevant properties of the text.

**Claim 3: scores agree in practice.** This guards against properties of the text that $\mathbf{h}$ misses. No established georelating systems exist, so the check uses *probes*: simple methods that turn a text into a footprint and fail in different ways.

- *toponym probe*: the convex hull of the resolved place names;
- *county probe*: the union of the counties named;
- *LLM probe*: a model asked directly for a footprint;
- *agent probe*: the georelating agent of Moltzen, Huang & Usbeck (2025), with ⟨two⟩ underlying models.

Each probe is scored with the georelating metrics of Moltzen & Usbeck (2025) on the human links of the test set and on the weighted automatic links of the same sampling cells. For each probe, the difference between the two scores is reported with a bootstrap interval over episodes. Agreement is accepted if every interval lies within the margin ⟨$\pm m$⟩ fixed in the registered plan.

**Reference point.** Each probe is also scored on one official account of the same tornado. The office wrote that text from the survey that produced the geometry, so its score is an upper reference for what text of this kind can support, not a result on independent text.

**Extent of the description.** A link identifies the tornado an article is about, not the stretch of track it describes. The share of test-set articles annotated as describing the whole track (Section 2.9) is reported by path length, geometry type and outlet type. Georelating scores are therefore reported in two parts: the share of the predicted footprint that lies on the track, which is fair to a text that describes one stretch, and the share of the track that is covered. Coverage is interpreted only for articles annotated as describing the whole track. If that share falls below ⟨threshold⟩ for tracks longer than ⟨length⟩, such tracks are flagged in the release.

**Limits.** Probes that share a language model are not independent evidence. The check covers the kinds of method the probes represent; for other methods the argument rests on Claims 1 and 2. Because the test set is the benchmark, Claim 3 needs to hold only approximately.

**Release.** The human-linked test set is released as the benchmark. Automatic links are released as silver data with their level, probabilities, geometry type, verbatim overlap and weight. *Anticipates* links are excluded from georelating data, because a forecast names a risk area and not a track.

## Changes from v3

- §2.1: the roles are *reports* and *anticipates*; *describes* and *mentions* are merged into *reports*. Every link carries a probability; every tornado of a reported episode is linked; thresholds are recommended, not applied. An article reports a tornado if its location language refers to the track.
- §2.2, §2.5, §2.6: event names are no longer used for linking: no candidate condition 4, no Step 1 feature. A name enters as an inclusion mention of its place. Step 1 sees toponyms only at county and state.
- §2.4: the temporal tagger is chosen by a benchmark on the silver validation slice.
- §2.6: one attribute feature per attribute, each compared with an episode aggregate, with a contamination term instead of one-sided constraints. Path length and time of day are dropped, the number of tornadoes is added (provisionally).
- §2.7: Step 2 uses location language only (no attribute term) and gives each tornado its own probability $\sigma(\alpha + \Lambda_a(c)/T)$. The softmax and $p_T$ as a decision rule are gone; the softmax is an open question and an ablation.
- §2.8, §2.9: the silver set is split into a 10% validation slice and a held-out rest; the attribute models are fitted on the slice.
- §2.9, §2.10: the annotation and the tornado-level metrics follow the new definition of a reported tornado.

## References

Aflaki, N., Stock, K., Jones, C. B., Guesgen, H., Morley, J., & Fukuzawa, Y. (2022). What do you mean you're in Trafalgar Square? Comparing distance thresholds for geospatial prepositions. *Proceedings of COSIT 2022*, 1:1–1:14. https://doi.org/10.4230/LIPIcs.COSIT.2022.1

Amitay, E., Har'El, N., Sivan, R., & Soffer, A. (2004). Web-a-where: Geotagging web content. *Proceedings of SIGIR 2004*, 273–280. https://doi.org/10.1145/1008992.1009040

Artstein, R., & Poesio, M. (2008). Inter-coder agreement for computational linguistics. *Computational Linguistics*, 34(4), 555–596. https://doi.org/10.1162/coli.07-034-R2

Birant, D., & Kut, A. (2007). ST-DBSCAN: An algorithm for clustering spatial–temporal data. *Data & Knowledge Engineering*, 60(1), 208–221. https://doi.org/10.1016/j.datak.2006.01.013

Binette, O., & Steorts, R. C. (2022). (Almost) all of entity resolution. *Science Advances*, 8(12), eabi8021. https://doi.org/10.1126/sciadv.abi8021

Broder, A. Z. (1997). On the resemblance and containment of documents. *Compression and Complexity of Sequences 1997*, 21–29. https://doi.org/10.1109/SEQUEN.1997.666900

Carlson, L. A., & Covey, E. S. (2005). How far is near? Inferring distance from spatial descriptions. *Language and Cognitive Processes*, 20(5), 617–631.

Clough, P., Gaizauskas, R., Piao, S. S. L., & Wilks, Y. (2002). METER: Measuring text reuse. *Proceedings of ACL 2002*, 152–159. https://doi.org/10.3115/1073083.1073110

Derungs, C., & Purves, R. S. (2016). Mining nearness relations from an n-gram Web corpus in geographical space. *Spatial Cognition & Computation*, 16(4), 301–322. https://doi.org/10.1080/13875868.2016.1246553

Dimitriadis, T., Gneiting, T., & Jordan, A. I. (2021). Stable reliability diagrams for probabilistic classifiers. *Proceedings of the National Academy of Sciences*, 118(8), e2016191118. https://doi.org/10.1073/pnas.2016191118

Dror, R., Baumer, G., Shlomov, S., & Reichart, R. (2018). The hitchhiker's guide to testing statistical significance in natural language processing. *Proceedings of ACL 2018*, 1383–1392.

Fellegi, I. P., & Sunter, A. B. (1969). A theory for record linkage. *Journal of the American Statistical Association*, 64(328), 1183–1210. https://doi.org/10.2307/2286061

Frank, A. U. (1992). Qualitative spatial reasoning about distances and directions in geographic space. *Journal of Visual Languages and Computing*, 3(4), 343–371.

Fuhrmann, C. M., Konrad, C. E., Kovach, M. M., McLeod, J. T., Schmitz, W. G., & Dixon, P. G. (2014). Ranking of tornado outbreaks across the United States and their climatological characteristics. *Weather and Forecasting*, 29(3), 684–701. https://doi.org/10.1175/WAF-D-13-00128.1

GeoNames. Geographical database. https://www.geonames.org ⟨access date⟩

Gritta, M., Pilehvar, M. T., Limsopatham, N., & Collier, N. (2017). Vancouver welcomes you! Minimalist location metonymy resolution. *Proceedings of ACL 2017*, 1248–1259. https://doi.org/10.18653/v1/P17-1115

Gritta, M., Pilehvar, M. T., & Collier, N. (2020). A pragmatic guide to geoparsing evaluation. *Language Resources and Evaluation*, 54(3), 683–712. https://doi.org/10.1007/s10579-019-09475-3

Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On calibration of modern neural networks. *Proceedings of ICML 2017*, 1321–1330.

Guo, Q., Liu, Y., & Wieczorek, J. (2008). Georeferencing locality descriptions and computing associated uncertainty using a probabilistic approach. *International Journal of Geographical Information Science*, 22(10), 1067–1090. https://doi.org/10.1080/13658810701851420

Hall, M. M., Smart, P. D., & Jones, C. B. (2011). Interpreting spatial language in image captions. *Cognitive Processing*, 12(1), 67–94. https://doi.org/10.1007/s10339-010-0385-5

Halterman, A. (2023). Mordecai 3: A neural geoparser and event geocoder. *arXiv:2303.13675*. https://arxiv.org/abs/2303.13675

Horvitz, D. G., & Thompson, D. J. (1952). A generalization of sampling without replacement from a finite universe. *Journal of the American Statistical Association*, 47(260), 663–685.

Hu, X., Zhou, Z., Li, H., Hu, Y., Gu, F., Kersten, J., Fan, H., & Klan, F. (2023). Location reference recognition from texts: A survey and comparison. *ACM Computing Surveys*, 56(5), 112. https://doi.org/10.1145/3625819

Hu, Y., Mai, G., Cundy, C., Choi, K., Lao, N., Liu, W., Lakhanpal, G., Zhou, R. Z., & Joseph, K. (2023). Geo-knowledge-guided GPT models improve the extraction of location descriptions from disaster-related social media messages. *International Journal of Geographical Information Science*, 37(11), 2289–2318. https://doi.org/10.1080/13658816.2023.2266495

Iowa Environmental Mesonet. NWS text products, Local Storm Reports and county polygons. https://mesonet.agron.iastate.edu/ ⟨access date⟩

Kamalloo, E., & Rafiei, D. (2018). A coherent unsupervised model for toponym resolution. *Proceedings of WWW 2018*, 1287–1296. https://doi.org/10.1145/3178876.3186027

Kaufman, S., Rosset, S., Perlich, C., & Stitelman, O. (2012). Leakage in data mining: Formulation, detection, and avoidance. *ACM Transactions on Knowledge Discovery from Data*, 6(4), 15.

Kordjamshidi, P., van Otterlo, M., & Moens, M.-F. (2011). Spatial role labeling: Towards extraction of spatial relations from natural language. *ACM Transactions on Speech and Language Processing*, 8(3), 4.

Laparra, E., & Bethard, S. (2020). A dataset and evaluation framework for complex geographical description parsing. *Proceedings of COLING 2020*, 936–948. https://doi.org/10.18653/v1/2020.coling-main.81

Lieberman, M. D., Samet, H., & Sankaranarayanan, J. (2010). Geotagging with local lexicons to build indexes for textually-specified spatial data. *Proceedings of ICDE 2010*, 201–212. https://doi.org/10.1109/ICDE.2010.5447903

Little, R. J. A., & Rubin, D. B. (2019). *Statistical analysis with missing data* (3rd ed.). Wiley.

Liu, Z., Janowicz, K., Cai, L., Zhu, R., Mai, G., & Shi, M. (2022). Geoparsing: Solved or biased? An evaluation of geographic biases in geoparsing. *AGILE: GIScience Series*, 3, 9. https://doi.org/10.5194/agile-giss-3-9-2022

Masis, T., & O'Connor, B. (2026). Coordinates from context: Using LLMs to ground complex location references. *Proceedings of EACL 2026*, 1591–1606.

Media Cloud. Online news archive. https://search.mediacloud.org/ ⟨access date⟩

Mintz, M., Bills, S., Snow, R., & Jurafsky, D. (2009). Distant supervision for relation extraction without labeled data. *Proceedings of ACL-IJCNLP 2009*, 1003–1011.

Morgan, K. L., & Rubin, D. B. (2012). Rerandomization to improve covariate balance in experiments. *The Annals of Statistics*, 40(2), 1263–1282. https://doi.org/10.1214/12-AOS1008

Moltzen, K., Huang, J., & Usbeck, R. (2025). LLM agents for georelating: A new task for locating events. *Proceedings of the 33rd ACM SIGSPATIAL International Conference on Advances in Geographic Information Systems*, 277–280. https://doi.org/10.1145/3748636.3762733

Moltzen, K., & Usbeck, R. (2025). GANDR: Georelating dataset, metrics, and evaluation. *Proceedings of the 8th ACM SIGSPATIAL International Workshop on AI for Geographic Knowledge Discovery (GeoAI 2025)*, 61–71.

Murray, J. S. (2016). Probabilistic record linkage and deduplication after indexing, blocking, and filtering. *Journal of Privacy and Confidentiality*, 7(1), 3–24. https://doi.org/10.29012/jpc.v7i1.643

National Centers for Environmental Information. Storm Events Database. https://www.ncei.noaa.gov/stormevents/ ⟨version, access date⟩

National Weather Service. Damage Assessment Toolkit. https://apps.dat.noaa.gov/stormdamage/damageviewer/ ⟨access date⟩

Olofsson, P., Foody, G. M., Herold, M., Stehman, S. V., Woodcock, C. E., & Wulder, M. A. (2014). Good practices for estimating area and assessing accuracy of land change. *Remote Sensing of Environment*, 148, 42–57. https://doi.org/10.1016/j.rse.2014.02.015

Passonneau, R. (2006). Measuring agreement on set-valued items (MASI) for semantic and pragmatic annotation. *Proceedings of LREC 2006*.

Peeters, R., Steiner, A., & Bizer, C. (2025). Entity matching using large language models. *Proceedings of EDBT 2025*, 529–541. https://doi.org/10.48786/edbt.2025.42

Roberts, D. R., Bahn, V., Ciuti, S., Boyce, M. S., Elith, J., Guillera-Arroita, G., et al. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. *Ecography*, 40(8), 913–929. https://doi.org/10.1111/ecog.02881

Shafer, C. M., & Doswell, C. A. (2011). Using kernel density estimation to identify, rank, and classify severe weather outbreak events. *Electronic Journal of Severe Storms Meteorology*, 6(2).

Shen, W., Wang, J., & Han, J. (2015). Entity linking with a knowledge base: Issues, techniques, and solutions. *IEEE Transactions on Knowledge and Data Engineering*, 27(2), 443–460. https://doi.org/10.1109/TKDE.2014.2327028

Stock, K., & Yousaf, J. (2018). Context-aware automated interpretation of elaborate natural language descriptions of location through learning from empirical data. *International Journal of Geographical Information Science*, 32(6), 1087–1116.

Storm Prediction Center. Severe weather database (tornado tracks), watches and convective outlooks. https://www.spc.noaa.gov/wcm/ ⟨access date⟩

Strötgen, J., & Gertz, M. (2013). Multilingual and cross-domain temporal tagging. *Language Resources and Evaluation*, 47(2), 269–298. https://doi.org/10.1007/s10579-012-9179-y

U.S. Geological Survey. Geographic Names Information System (GNIS). ⟨URL, access date⟩

Wieczorek, J., Guo, Q., & Hijmans, R. J. (2004). The point-radius method for georeferencing locality descriptions and calculating associated uncertainty. *International Journal of Geographical Information Science*, 18(8), 745–767. https://doi.org/10.1080/13658810412331280211

Wu, L., Petroni, F., Josifoski, M., Riedel, S., & Zettlemoyer, L. (2020). Scalable zero-shot entity linking with dense entity retrieval. *Proceedings of EMNLP 2020*, 6397–6407.

Yu, X., Yin, W., Gupta, N., & Roth, D. (2023). Event linking: Grounding event mentions to Wikipedia. *Proceedings of EACL 2023*, 2679–2688.
