"""Silver links: Wikipedia text, and the news it cites, to a tornado through NCEI ids.

A Wikipedia passage about one tornado usually cites that tornado's NCEI Storm
Events record, in its prose or in its own infobox, or is matched to a table row
that does (``wikifacts``). The id names a county segment; Storm Events chains
the segments into whole tornadoes (``TORNADO_KEY``, stage 14), and stage 14
links them to DAT hazards. That is a link from text to geometry made by an
editor who never saw this dataset: a **silver** label — evidence, not truth, so
every link carries how it was made and whether it checks out.

A link is described by three things kept apart, never folded into one grade:

**Which tornado** (``target``). The ids a passage cites can name several
tornadoes: a comparison ("the 1999 Bridge Creek tornado"), a satellite tornado
of the same storm, an editor's wrong second id. ``single``: the ids name one
tornado. ``picked``: they name several and exactly one is corroborated (below);
the others disagree or say nothing. ``close``: two or more are corroborated and
the one more checks agree with is taken. ``family``: the heading names several
tornadoes ("Pilger tornado family", "Northwest Iowa tornadoes") — the link is
to the set, not to one of them. Several tornadoes and no way to choose:
``ambiguous``, not linked.

**Whether it checks out** (``checks``). The tornado's Storm Events record
against what the passage says: its date (±1 day), its state, a place its
heading names (among the record's counties, Storm Data's begin and end towns
or its narrative; else among the towns within 25 km of its path, which
corroborate a lone tornado but cannot tell neighbours apart), its rating. Date
and state
are **hard**: a disagreement means the id is about another tornado, and the
link is ``rejected`` (the 2025 Marion, Illinois article cites Enderlin's record
and never names Enderlin). Place and rating are **soft**: a town can be missing
from the record's vocabulary, and a rating can be revised. The link is
``corroborated`` when a soft check agrees, and ``soft_disagree`` records one
that does not.

**News** inherits a link from the passages that cite it, only when every
hazard-level passage citing it points at the same tornado, and takes the least
certain ``target`` among them. It is then checked on its own: does its headline
or intact text name a place of the tornado's (``article_place``)? One that names
none is **rejected**: Wikipedia cites it for something else — a comparison
("deadliest since the 1978 Elgin tornado"), a whole outbreak, a winter storm
the page is about. When it was published is recorded (``timing``), not held
against the link: an anniversary piece is about the same tornado.
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from typing import Iterable

import numpy as np
import pandas as pd

from . import wikifacts as wf

# How the tornado was identified, most certain first; the set-level targets
# (a tornado family, an outbreak) after them.
TARGETS = ("single", "picked", "close")
SET_TARGETS = ("family", "episode")
STATUSES = ("linked", "rejected")
TIMINGS = ("before", "within_60d", "retrospective", "unknown")
NEWS_MAX_DAYS = 60            # a news article this long after the event is a retrospective
CHECKS = ("date_ok", "state_ok", "place_ok", "rating_ok")

# A heading about several tornadoes: "… tornadoes", "… tornado family", "… supercell".
_FAMILY = re.compile(r"\btornadoes\b|\bfamily\b|\bsupercell\b", re.I)


def local_date(begin_date_time: str) -> str:
    """Storm Data's "27-APR-11 15:43:00" (local standard time) as an ISO date."""
    try:
        return dt.datetime.strptime(str(begin_date_time)[:9], "%d-%b-%y").date().isoformat()
    except ValueError:
        return ""


def tornadoes(storm_events: pd.DataFrame) -> dict[str, dict]:
    """One summary per Storm Events tornado (``TORNADO_KEY``): its county rows'
    ids, first local date, states, counties, highest rating, and narratives."""
    out: dict[str, dict] = {}
    se = storm_events.assign(_date=storm_events.BEGIN_DATE_TIME.map(local_date))
    for key, g in se.sort_values("begin_utc").groupby("TORNADO_KEY", sort=False):
        ratings = [wf.rating_rank(r) for r in g.TOR_F_SCALE.astype(str)]
        out[key] = {
            "tornado_key": key,
            "event_ids": sorted(g.EVENT_ID.astype(int).astype(str), key=int),
            "date": g["_date"].iloc[0],
            "states": {s.title() for s in g.STATE.astype(str)},
            "counties": {wf.fold(c) for c in g.CZ_NAME.astype(str)},
            # Storm Data's begin and end towns ("2W ENDERLIN" is the place ENDERLIN).
            "places": {wf.fold(re.sub(r"^\d+(?:\.\d+)?\s*[NSEW]{1,3}\s+", "", str(v)))
                       for c in ("BEGIN_LOCATION", "END_LOCATION") if c in g
                       for v in g[c].dropna() if str(v).strip()} - {""},
            "rating_rank": max(ratings) if ratings else -1,
            "rating": g.TOR_F_SCALE.astype(str).iloc[ratings.index(max(ratings))] if ratings else "",
            "length_mi": round(float(pd.to_numeric(g.TOR_LENGTH, errors="coerce").sum()), 1),
            "deaths": int(pd.to_numeric(g.DEATHS_DIRECT, errors="coerce").fillna(0).sum()),
            "narrative": wf.fold(" ".join(g.EVENT_NARRATIVE.fillna("").astype(str))),
            # Each county segment's county, begin and end, for possible_split.
            "segments": [{"county": (str(r.get("STATE", "")), str(r.get("CZ_NAME", ""))),
                          "begin": _point(r, "BEGIN_LAT", "BEGIN_LON", "begin_utc"),
                          "end": _point(r, "END_LAT", "END_LON", "end_utc")}
                         for _, r in g.iterrows()],
        }
    return out


def _point(row, lat: str, lon: str, when: str) -> tuple[float, float, pd.Timestamp] | None:
    """``(lat, lon, UTC time)`` of a Storm Events row's begin or end, or None."""
    try:
        y, x, t = float(row[lat]), float(row[lon]), pd.Timestamp(row[when])
    except (KeyError, TypeError, ValueError):
        return None
    if np.isnan(y) or np.isnan(x) or pd.isna(t) or (y == 0 and x == 0):
        return None
    return y, x, (t.tz_localize("UTC") if t.tzinfo is None else t)


def checks(*, date: str, states: set[str], places: Iterable[str], rating: str,
           tornado: dict, within_days: int = 0, path_towns: Iterable[str] = ()) -> dict:
    """Whether a passage's date, state, places and rating agree with a tornado.

    The date agrees within ±1 day; ``within_days`` widens it forward, for a
    section whose date is only its outbreak's start (the tornado may be any
    day of the outbreak). A heading's place agrees when the record names it —
    its counties, Storm Data's begin or end towns, its narrative
    (``place_basis = record``) — or else when it is one of ``path_towns``,
    stage 16's towns within 25 km of the path (``near``). A town near the path
    is near a neighbouring tornado's too, so only a record place tells two
    tornadoes apart (:func:`choose`).

    Each check is True, False, or None when the passage gives nothing to check.
    ``conflict``: a hard check (date, state) disagrees. ``corroborated``: a soft
    check (place, rating) agrees. ``soft_disagree``: a soft check disagrees.
    """
    date_ok = None
    if date and tornado["date"]:
        gap = (dt.date.fromisoformat(tornado["date"]) - dt.date.fromisoformat(date)).days
        date_ok = -1 <= gap <= max(1, within_days)
    state_ok = bool(states & tornado["states"]) if states else None
    places = [p for p in places if p]
    place_ok, place_basis = None, ""
    if places:
        record = (f" {' '.join(sorted(tornado['counties']))} | "
                  f"{' | '.join(sorted(tornado.get('places', ())))} | {tornado['narrative']} ")
        near = f" {' | '.join(sorted({wf.fold(t) for t in path_towns} - {''}))} "
        for basis, hay in (("record", record), ("near", near)):
            if any(f" {v} " in hay for p in places for v in wf._variants(p)):
                place_ok, place_basis = True, basis
                break
        else:
            place_ok = False
    rank = wf.rating_rank(rating)
    rating_ok = (rank == tornado["rating_rank"]) if rank >= 0 and tornado["rating_rank"] >= 0 else None
    return {"date_ok": date_ok, "state_ok": state_ok, "place_ok": place_ok,
            "place_basis": place_basis, "rating_ok": rating_ok,
            "conflict": date_ok is False or state_ok is False,
            "corroborated": bool(place_ok or rating_ok),
            "soft_disagree": place_ok is False or rating_ok is False}


def n_agree(check: dict, *, strict: bool = False) -> int:
    """Checks that agree; ``strict`` counts a place only when the record names it."""
    n = sum(check.get(c) is True for c in CHECKS)
    if strict and check.get("place_ok") is True and check.get("place_basis") != "record":
        n -= 1
    return n


def _distinct(check: dict) -> bool:
    """Corroborated by something a neighbouring tornado would not share: the
    rating, or a place the record itself names."""
    return check.get("rating_ok") is True or (check.get("place_ok") is True
                                              and check.get("place_basis") == "record")


def choose(candidates: dict[str, dict]) -> tuple[str | None, str]:
    """The passage's tornado among those its ids name, and how it was found.

    ``candidates``: ``{tornado_key: checks + {"evidence": set}}``. Among those
    without a conflict, first by what tells neighbours apart (the rating, a
    place the record names), then by any corroboration (a town near the path):

    - one tornado: ``single`` (whatever its checks say; a conflict rejects it);
    - exactly one so corroborated, or exactly one without a conflict: ``picked``;
    - several: the one alone best by agreeing checks, then by kinds of evidence
      naming it, ``close`` (the Perryton article cites an EF2 that ended at
      Perryton's airport beside its EF3);
    - otherwise ``(None, "ambiguous")``.
    """
    if not candidates:
        return None, "no_tornado"
    if len(candidates) == 1:
        return next(iter(candidates)), "single"
    fit = [k for k, c in candidates.items() if not c["conflict"]]
    for group in ([k for k in fit if _distinct(candidates[k])],
                  [k for k in fit if candidates[k]["corroborated"]]):
        if len(group) == 1:
            return group[0], "picked"
        if group:
            score = {k: (n_agree(candidates[k], strict=True), n_agree(candidates[k]),
                         len(candidates[k]["evidence"])) for k in group}
            best = max(score.values())
            top = [k for k, sc in score.items() if sc == best]
            return (top[0], "close") if len(top) == 1 else (None, "ambiguous")
    return (fit[0], "picked") if len(fit) == 1 else (None, "ambiguous")


def is_family(heading: str) -> bool:
    """A heading or title about several tornadoes."""
    return bool(_FAMILY.search(str(heading or "")))


def family(candidates: dict[str, dict]) -> list[str]:
    """The tornadoes of a family passage: those its ids name that do not
    conflict with it. Empty unless there are at least two."""
    fit = sorted(k for k, c in candidates.items() if not c["conflict"])
    return fit if len(fit) >= 2 else []


# Two records are possibly one tornado when a segment of one ends within this
# distance and time of where a segment of the other begins, in another county.
# The 2016 Dunbrooke tornado crosses 8.6 km of the Potomac in 7 minutes into a
# Maryland record of its own.
SPLIT_KM = 10.0
SPLIT_MINUTES = 15.0


def _meets(end, start) -> bool:
    """A segment's end and another's begin within SPLIT_KM and SPLIT_MINUTES."""
    if not end or not start:
        return False
    km = 111.2 * np.hypot(start[0] - end[0], (start[1] - end[1]) * np.cos(np.radians(end[0])))
    return km <= SPLIT_KM and abs((start[2] - end[2]).total_seconds()) <= SPLIT_MINUTES * 60


def _continues(a: dict, b: dict) -> bool:
    """Record ``b`` begins, in another county, where one of ``a``'s segments ends
    and ``a`` itself does not go on."""
    segs_b = [x for x in b.get("segments", ()) if x["begin"]]
    if not segs_b:
        return False
    first = min(segs_b, key=lambda x: x["begin"][2])
    segs_a = a.get("segments", ())
    for sa in segs_a:
        if sa["county"] == first["county"] or not _meets(sa["end"], first["begin"]):
            continue
        if any(_meets(sa["end"], other["begin"]) for other in segs_a if other is not sa):
            continue            # a's own chain continues there: b is another tornado beside it
        return True
    return False


def possible_split(a: dict, b: dict) -> bool:
    """Two Storm Events tornadoes that may be one tornado stage 14 did not chain:
    a segment of one ends where and when a segment of the other begins, across
    a county line (where NWS starts a new record for the same tornado).

    Within one county, NWS files one record per tornado, so two records there
    are two tornadoes, as in a cyclic supercell whose new tornado forms beside
    the dying one (Minden–Harlan 2024, Greensburg 2012); those are not flagged.
    Flagged: the 2012 Henryville tornado (stage 14 chained its Washington County
    segment to another Clark County tornado) and the 2016 Dunbrooke tornado
    (into Maryland across the Potomac)."""
    return _continues(a, b) or _continues(b, a)


def status(check: dict) -> str:
    """``rejected`` when a hard check disagrees, else ``linked``."""
    return "rejected" if check.get("conflict") else "linked"


def names_in_prose(names: Iterable[str], text: str) -> bool:
    """Whether a proper name occurs in ``text`` as one: capitalised as given,
    whole words, and not as a sentence's first word. For gazetteer towns,
    many of which are also words ("Power", North Dakota; "Liberty")."""
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    for name in names:
        if len(name) < 4 or not name[:1].isupper():
            continue
        for m in re.finditer(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text):
            before = text[:m.start()].rstrip()
            if before and before[-1] not in '.!?"“‘\'(:\n':
                return True
    return False


def leads_headline(names: Iterable[str], title: str, text: str = "") -> bool:
    """Whether a headline begins with a town ("Brimfield Campground Owner: …").

    :func:`names_in_prose` passes over a sentence's first word, where any word
    is capitalised; a headline usually puts its place there. It counts when the
    article never writes the name in lower case, so a town that is also a word
    ("Power outages …", "power lines fell") still does not.
    """
    fold = lambda s: unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    title, body = fold(title).lstrip(), fold(f"{title}\n{text}")
    for name in names:
        if len(name) < 4 or not name[:1].isupper():
            continue
        if re.match(rf"{re.escape(name)}(?![\w-])", title) and not re.search(
                rf"(?<![\w-]){re.escape(name.lower())}(?![\w-])", body):
            return True
    return False


def timing(days: int | None) -> str:
    """``before`` the event, ``within_60d`` of it, ``retrospective``, or ``unknown``."""
    if days is None or pd.isna(days):
        return "unknown"
    if days < -1:
        return "before"
    return "within_60d" if days <= NEWS_MAX_DAYS else "retrospective"


def news_checks(*, published: str, event_date: str, text: str, places: Iterable[str],
                counties: Iterable[str], towns: Iterable[str] = (), title: str = "",
                path_towns: Iterable[str] = ()) -> dict:
    """A cited article's own fit: when it was published relative to the
    tornado, and whether its headline or text names a place of the tornado's: a
    heading town, a county or Storm Data's begin or end town anywhere; a
    gazetteer town on or near the path (``path_towns``, as GNIS spells them)
    only as a proper name in the headline or text (:func:`names_in_prose`).
    ``text`` is "" when there is no intact text to check: a headline naming a
    place still counts, but one naming none says nothing (``article_place``
    None)."""
    days = None
    if published and event_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", published[:10]):
        days = (dt.date.fromisoformat(published[:10]) - dt.date.fromisoformat(event_date)).days
    names = ([v for p in places if p for v in wf._variants(p)]
             + [c for c in (*counties, *towns) if len(c) > 3])
    hay = f" {wf.fold(title)} {wf.fold(text)} "
    mentions = (any(f" {n} " in hay for n in names)
                or names_in_prose(path_towns, f"{title}\n{text}")
                or leads_headline(path_towns, title, text))
    if not text and not mentions:
        mentions = None
    return {"days_after_event": days, "timing": timing(days), "article_place": mentions}


def least_certain(targets: Iterable[str]) -> str:
    """The least certain of hazard-level targets (``close`` over ``picked`` over ``single``)."""
    return max(targets, key=TARGETS.index)


def reject_reason(kind: str, check: dict) -> str:
    """Why a link was rejected, for the report and the viewer."""
    if kind == "wikipedia_passage":
        parts = [n for n, k in (("date", "date_ok"), ("state", "state_ok")) if check.get(k) is False]
        return f"{' and '.join(parts)} disagree with the cited record" if parts else ""
    if check.get("article_place") is False:
        return "names none of the tornado's places"
    return ""


def corpus_items(links: pd.DataFrame, ids_col: str) -> tuple[pd.DataFrame, int]:
    """One row per item of another corpus that tornado-level links name.

    ``ids_col`` holds "|"-joined item ids (Media Cloud story ids, say). Several
    cited articles can be one item — wire copy cited from two outlets, both
    found as one Media Cloud story — so an item takes its tornado only when
    every link naming it agrees, the least certain of their targets, and is
    corroborated only when all of them are. Rejected links name nothing.
    Returns the items and the number dropped because their links disagree.
    """
    cols = ["item_id", "tornado_key", "target", "corroborated", "n_links", "text_uids"]
    h = links[(links.link_level == "hazard") & (links.status == "linked")
              & (links[ids_col].fillna("") != "")]
    if h.empty:
        return pd.DataFrame(columns=cols), 0
    rows = h.assign(item_id=h[ids_col].str.split("|")).explode("item_id")
    out, conflicts = [], 0
    for item, g in rows.groupby("item_id", sort=False):
        if g.tornado_key.nunique() > 1:
            conflicts += 1
            continue
        out.append({"item_id": item, "tornado_key": g.tornado_key.iloc[0],
                    "target": least_certain(g.target),
                    "corroborated": bool(g.corroborated.astype(str).eq("True").all()),
                    "n_links": len(g), "text_uids": "|".join(sorted(set(g.text_uid)))})
    return pd.DataFrame(out, columns=cols), conflicts
