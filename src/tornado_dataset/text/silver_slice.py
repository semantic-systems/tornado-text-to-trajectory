"""The texts of one side of the silver split (stage 45), ready for analysis.

Every analysis that reads silver news goes through :func:`load`, which refuses
the held-out side unless asked for it explicitly. That keeps the agreement with
Kai (2026-11-29): only the validation slice is read until the pre-registered
evaluation. Checking the silver *labels* by hand (stage 44's sheet, the silver
viewer) is not reading in that sense: it measures the labels, not the linker,
and may cover both sides (decided 2026-12-01).

The side of each text comes from the frozen list in git
(``outputs/annotation/wikipedia_silver_split.csv``, :data:`FROZEN_CSV`), never
from a file a rerun can redraw. The pool is decided here (:func:`in_pool`), so
stage 45 and :func:`load` cannot disagree about it. A pool text the frozen list
does not know (stage 44 was rerun, stage 45 not) is refused, not guessed.

Each row is one copy group (its longest text), with

- ``title``, ``body``, ``lead`` (the first ``config.LINK_LEDE_PARAGRAPHS``
  paragraphs), ``published`` (a date or ``None``);
- ``link_level`` (``hazard`` = one tornado, ``tornado_set`` = a tornado
  family, ``episode``) and the linked hazards ``hazard_uids`` (for an episode
  link: every member of its episodes);
- ``places`` and ``counties``: the target's populated places on or near its
  tracks (stage 16, as GNIS spells them) and the names of the counties it
  crosses, without the state;
- ``true_dates``: the local calendar dates on which the target's tornadoes
  began (see :func:`local_date`), and ``first_date``, the earliest.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from functools import lru_cache
from zoneinfo import ZoneInfo

import pandas as pd

from .. import config

FROZEN_CSV = config.OUTPUT_DIR / "annotation" / "wikipedia_silver_split.csv"
SILVER_CSV = config.PROCESSED_DIR / "wikipedia_silver_links.csv"
NEWS_JSONL = config.PROCESSED_DIR / "wikipedia_cited_news.jsonl"
LEXIS_JSONL = config.OUTPUT_DIR / "lexisnexis_articles.jsonl"

# The pool: news with usable text whose link is certain enough to evaluate on
# (stage 44's ``target``, ``status`` and ``corroborated``; see text.silver).
POOL_KINDS = {"cited_news", "lexisnexis"}
POOL_TARGETS = {"single", "picked", "family", "episode"}
POOL_QUALITY = {"good", "lexisnexis"}


def in_pool(silver: pd.DataFrame) -> pd.Series:
    """Which silver rows are in the pool the split is drawn on: news with usable
    text, linked (not rejected: an intact text names a place of the tornado's),
    whose tornado was identified without a close call (``single`` or
    ``picked``), or a family or episode link; a tornado-level link must also be
    corroborated (a place or the rating of the citing passages agrees)."""
    corroborated = silver.corroborated.astype(str).eq("True")
    return (silver.text_kind.isin(POOL_KINDS) & silver.text_quality.isin(POOL_QUALITY)
            & silver.status.eq("linked") & silver.target.isin(POOL_TARGETS)
            & (silver.link_level.ne("hazard") | corroborated))


def copy_group(silver: pd.DataFrame) -> pd.Series:
    """Stage 39's ``story_id`` (syndicated copies), else the text itself."""
    return silver.story_id.fillna(silver.text_uid)


def split_of(episodes: list[str], validation_episodes: set[str]) -> str:
    """``validation`` when every episode is a validation episode, ``straddle``
    when some are, else (also with no episode) ``heldout``."""
    inside = [e in validation_episodes for e in episodes]
    if inside and all(inside):
        return "validation"
    return "straddle" if any(inside) else "heldout"


def keep_groups_whole(sides: pd.Series, *groupings: pd.Series) -> pd.Series:
    """Sides with every group whole: the held-out members of a group (an episode
    group, a copy group) that also has validation members join validation.

    The frozen split keeps each text's side, but a changed pool rule can join
    groups after the draw (2026-12-01: the Greenfield tornado's news entered the
    pool, and one syndicated story then spanned both sides). Moving toward
    validation is the only safe direction: a validation text may have been
    read, a held-out one has not. Repeats until no group straddles.
    """
    sides = sides.copy()
    while True:
        before = sides.copy()
        for groups in groupings:
            val = set(groups[(sides == "validation") & groups.fillna("").ne("")])
            sides = sides.mask((sides == "heldout") & groups.isin(val), "validation")
        if sides.equals(before):
            return sides


def frozen_sides() -> dict[str, str]:
    """``{text_uid: split}`` from the frozen list."""
    config.require_data(FROZEN_CSV)
    frozen = pd.read_csv(FROZEN_CSV, usecols=["text_uid", "split"])
    return dict(zip(frozen.text_uid, frozen.split))


# The time zone that covers most of each state's area. Tornado dates are local
# calendar dates; a few border counties (west Texas, the Florida panhandle,
# western Kentucky and Tennessee, Indiana, the Dakotas, Nebraska, Kansas) are in
# the other zone, which moves a start between midnight and 1 a.m. by a day.
STATE_TZ = {
    **dict.fromkeys("CT DE DC FL GA IN KY ME MD MA MI NH NJ NY NC OH PA RI SC VT VA WV".split(),
                    "America/New_York"),
    **dict.fromkeys("AL AR IL IA KS LA MN MS MO NE ND OK SD TN TX WI".split(), "America/Chicago"),
    **dict.fromkeys("CO ID MT NM UT WY".split(), "America/Denver"),
    "AZ": "America/Phoenix",
    **dict.fromkeys("CA NV OR WA".split(), "America/Los_Angeles"),
    "AK": "America/Anchorage", "HI": "Pacific/Honolulu", "PR": "America/Puerto_Rico",
}


def local_date(begin_utc: str, state: str) -> dt.date | None:
    """Local calendar date of a UTC start time in the state's main time zone."""
    if not begin_utc or pd.isna(begin_utc):
        return None
    t = pd.Timestamp(begin_utc)
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    return t.tz_convert(ZoneInfo(STATE_TZ.get(state, "America/Chicago"))).date()


def _ids(value) -> list[str]:
    return [v for v in str(value).split("|") if v and v != "nan"] if pd.notna(value) else []


@lru_cache(maxsize=1)
def _reference(tag: str) -> dict:
    member = pd.read_csv(config.PROCESSED_DIR / f"hazard_episodes_{tag}.csv",
                         usecols=["hazard_uid", "episode_uid", "begin_utc"])
    geo = pd.read_csv(config.PROCESSED_DIR / f"hazard_geography_{tag}.csv",
                      usecols=["hazard_uid", "places", "places_near", "counties", "states"],
                      keep_default_na=False)
    places = {u: {re.sub(r"\s*\(historical\)$", "", p.strip()) for v in (a, b)
                  for p in str(v).split(";") if p.strip()}
              for u, a, b in zip(geo.hazard_uid, geo.places, geo.places_near)}
    counties = {u: {c.split(",")[0].strip() for c in str(v).split(";") if c.strip()}
                for u, v in zip(geo.hazard_uid, geo.counties)}
    state = {u: str(s).split(";")[0] for u, s in zip(geo.hazard_uid, geo.states)}
    dates = {u: local_date(b, state.get(u, "")) for u, b in zip(member.hazard_uid, member.begin_utc)}
    return {"members": member.groupby("episode_uid").hazard_uid.agg(list).to_dict(),
            "places": places, "counties": counties, "dates": dates}


def _news_texts(uids: set[str]) -> dict[str, dict]:
    out = {}
    for line in NEWS_JSONL.open(encoding="utf-8"):
        r = json.loads(line)
        if r["textref_uid"] in uids:
            out[r["textref_uid"]] = {"title": r.get("title") or "", "body": r.get("text") or "",
                                     "published": r.get("published_at") or "",
                                     "source": r.get("source_name") or ""}
    return out


def _lexis_texts(uids: set[str]) -> dict[str, dict]:
    from .lexisnexis import textref_uid
    out = {}
    if not uids or not LEXIS_JSONL.exists():
        return out
    for line in LEXIS_JSONL.open(encoding="utf-8"):
        r = json.loads(line)
        u = textref_uid(r)
        if u in uids:
            out[u] = {"title": r.get("headline") or "", "body": r.get("body") or "",
                      "published": str(r.get("pub_date") or "")[:10],
                      "source": r.get("source") or ""}
    return out


def load(split: str = "validation", *, tag: str | None = None,
         allow_heldout: bool = False) -> pd.DataFrame:
    """One row per copy group of the pool on ``split`` (see the module docstring)."""
    if split != "validation" and not allow_heldout:
        raise SystemExit(f"refusing to read the '{split}' side of the silver split; "
                         "pass allow_heldout=True only for the registered evaluation")
    tag = tag or f"{config.WINDOW_START.isoformat()}_{config.WINDOW_END.isoformat()}"
    config.require_data(SILVER_CSV, NEWS_JSONL)
    sides = frozen_sides()
    silver = pd.read_csv(SILVER_CSV, low_memory=False)
    pool = silver[in_pool(silver)]
    unplaced = ~pool.text_uid.isin(sides)
    if unplaced.any():
        raise SystemExit(f"{unplaced.sum()} pool texts are not in {FROZEN_CSV.name}; "
                         "rerun scripts/45_silver_validation_split.py to place them")
    rows = pool[pool.text_uid.map(sides) == split].reset_index(drop=True)
    rows["copy_group"] = copy_group(rows)

    texts = {**_news_texts(set(rows.text_uid[rows.text_kind == "cited_news"])),
             **_lexis_texts(set(rows.text_uid[rows.text_kind == "lexisnexis"]))}
    rows["title"] = rows.text_uid.map(lambda u: texts.get(u, {}).get("title", ""))
    rows["body"] = rows.text_uid.map(lambda u: texts.get(u, {}).get("body", ""))
    rows["source"] = rows.text_uid.map(lambda u: texts.get(u, {}).get("source", ""))
    pub = rows.text_uid.map(lambda u: texts.get(u, {}).get("published", ""))
    rows["published"] = pd.to_datetime(pub.where(pub.str.len() >= 10), errors="coerce").dt.date
    rows["published"] = rows.published.where(rows.published.notna(), None)
    # One text per copy group: the longest body.
    rows = (rows.assign(_len=rows.body.str.len()).sort_values("_len", ascending=False)
            .drop_duplicates("copy_group").drop(columns="_len").reset_index(drop=True))

    ref = _reference(tag)

    def hazards(r) -> list[str]:
        if r.link_level != "episode":
            return _ids(r.dat_hazard_uids) + _ids(r.spc_hazard_uids)
        return [h for e in _ids(r.episode_uids) for h in ref["members"].get(e, [])]

    rows["hazard_uids"] = rows.apply(hazards, axis=1)
    rows["places"] = rows.hazard_uids.map(lambda hs: set().union(*[ref["places"].get(h, set()) for h in hs]))
    rows["counties"] = rows.hazard_uids.map(lambda hs: set().union(*[ref["counties"].get(h, set()) for h in hs]))
    rows["true_dates"] = rows.hazard_uids.map(lambda hs: sorted({d for h in hs if (d := ref["dates"].get(h))}))
    rows["first_date"] = rows.true_dates.map(lambda ds: ds[0] if ds else None)
    paragraphs = [_paragraphs(b, t) for b, t in zip(rows.body, rows.title)]
    rows["lead"] = ["\n\n".join(ps[:config.LINK_LEDE_PARAGRAPHS]) for ps in paragraphs]
    rows["rest"] = ["\n\n".join(ps[config.LINK_LEDE_PARAGRAPHS:]) for ps in paragraphs]
    return rows


def _paragraphs(body: str, title: str) -> list[str]:
    """Paragraphs of a body: blank-line separated where it has blank lines, else
    one per line (most retrieved pages). A first line repeating the headline is
    dropped, so the lead is the article's own first paragraphs."""
    parts = re.split(r"\n\s*\n", body) if re.search(r"\n\s*\n", body) else body.split("\n")
    parts = [p.strip() for p in parts if p.strip()]
    if parts and title and parts[0].lower().startswith(title.strip().lower()[:60]):
        parts = parts[1:]
    return parts
