"""Which official texts each hazard has: one count per kind, from stages 20 and 24.

Kinds, in the order reports and the map show them:

* ``pns`` — the hazard's primary survey section (stage 20, ``primary_survey_of``);
* ``narrative`` — Storm Events event narratives (stage 24, ``narrative_of``);
* ``dat_comment`` — distinct DAT comments (stage 24, ``comment_of``);
* ``lsr_survey`` / ``lsr_real_time`` — LSRs whose best match is the hazard
  (stage 20, ``describes`` with ``is_best_match``), apart by the report's source
  field: a survey team's, or a spotter's, the public's, an emergency manager's
  and so on. An LSR within reach of several hazards counts for one.

The first three are oracle text (written from the survey); LSRs are the
office's reports during and just after the event. News is not official text and
is not counted here.

``links`` lists the same links one row each; with ``episodes=True`` it adds the
texts stage 24 links to an episode rather than to one hazard (``EPISODE_KINDS``):
Storm Events episode narratives, and event narratives whose record matched no
hazard. ``texts`` returns the texts themselves, for the map (stage 19).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config

KINDS = {"pns": "survey statement (PNS)", "narrative": "Storm Events narrative",
         "dat_comment": "DAT comment", "lsr_survey": "survey LSR",
         "lsr_real_time": "real-time LSR"}
ORACLE = ("pns", "narrative", "dat_comment")
EPISODE_KINDS = {"episode_narrative": "Storm Events episode narrative",
                 "narrative": "Storm Events narrative (no hazard matched)"}


def is_true(column: pd.Series) -> pd.Series:
    """A boolean column as read from CSV, where it may come back as text."""
    return column.astype(str).str.strip().str.lower() == "true"


def best_lsr_links(links: pd.DataFrame) -> pd.DataFrame:
    """Stage 20's LSR links (``describes``), each LSR to its best match only."""
    lsr = links[links.link_relation == "describes"]
    if "is_best_match" not in lsr.columns:
        raise SystemExit("stage 20's links have no is_best_match for LSRs — "
                         "rerun scripts/20_fetch_nws_text.py")
    return lsr[is_true(lsr.is_best_match)]


def links(tag: str, episodes: bool = False) -> pd.DataFrame | None:
    """One row per official text and target: ``textref_uid``, ``target_uid``, ``kind``.

    Targets are hazards; with ``episodes`` also episodes (``link_level`` tells
    them apart), whose kinds are those of ``EPISODE_KINDS``. ``None`` when neither
    stage 20 nor stage 24 has written its tables.
    """
    P = config.PROCESSED_DIR
    parts = []
    nws_links, nws_refs = P / f"textlinks_nws_{tag}.csv", P / f"textrefs_nws_{tag}.csv"
    if nws_links.exists() and nws_refs.exists():
        links = pd.read_csv(nws_links, usecols=["textref_uid", "target_uid", "link_relation",
                                                "is_best_match"], low_memory=False)
        src = pd.read_csv(nws_refs, usecols=["textref_uid", "lsr_source"], low_memory=False)
        survey = src.lsr_source.astype(str).str.upper().str.contains("SURVEY")
        lsr_kind = dict(zip(src.textref_uid, np.where(survey, "lsr_survey", "lsr_real_time")))
        pns = links[links.link_relation == "primary_survey_of"].assign(kind="pns")
        lsr = best_lsr_links(links)
        parts += [pns.assign(link_level="hazard"),
                  lsr.assign(kind=lsr.textref_uid.map(lsr_kind), link_level="hazard")]
    rec_links = P / f"textlinks_records_{tag}.csv"
    if rec_links.exists():
        rl = pd.read_csv(rec_links, usecols=["textref_uid", "target_uid", "link_level",
                                             "link_relation"])
        kind = {"narrative_of": "narrative", "comment_of": "dat_comment"}
        hazard = rl[(rl.link_level == "hazard") & rl.link_relation.isin(kind)]
        parts.append(hazard.assign(kind=hazard.link_relation.map(kind)))
        if episodes:
            episode = rl[rl.link_level == "episode"]
            parts.append(episode.assign(kind=np.where(
                episode.link_relation == "episode_narrative_of", "episode_narrative",
                "narrative")))
    if not parts:
        return None
    return (pd.concat(parts)[["textref_uid", "target_uid", "link_level", "kind"]]
            .drop_duplicates(["textref_uid", "target_uid"]).reset_index(drop=True))


def counts(tag: str) -> pd.DataFrame | None:
    """Per hazard (index ``hazard_uid``), the number of texts of each kind.

    ``None`` when neither stage 20 nor stage 24 has written its tables. A hazard
    with no text is absent; callers reindex.
    """
    linked = links(tag)
    if linked is None:
        return None
    table = linked.groupby(["target_uid", "kind"]).size().unstack(fill_value=0)
    table.index.name = "hazard_uid"
    return table.reindex(columns=list(KINDS), fill_value=0)


def texts(tag: str, uids) -> pd.DataFrame:
    """The texts ``uids`` (index ``textref_uid``): title, body, url, office, time, place.

    ``time`` is when the text says the event happened where it records one (an
    LSR's report time, a Storm Events record's begin, a DAT comment's track
    begin) and otherwise when it was issued (a survey statement). ``lat``/``lon``
    is the LSR's point or the Storm Events record's begin; ``lsr_source`` who
    made the report. All of these texts are public domain (NWS and NCEI).
    """
    P = config.PROCESSED_DIR
    wanted = set(uids)
    frames = []
    for name, when in (("nws", "published_at"), ("records", "event_begin_utc")):
        path = P / f"textrefs_{name}_{tag}.csv"
        if not path.exists():
            continue
        refs = pd.read_csv(path, low_memory=False)
        refs = refs[refs.textref_uid.isin(wanted)]
        if "lsr_source" not in refs.columns:
            refs = refs.assign(lsr_source=None)
        frames.append(refs.rename(columns={when: "time", "author_org": "office"})[
            ["textref_uid", "title", "body", "url", "office", "time", "lat", "lon",
             "lsr_source"]])
    columns = ["title", "body", "url", "office", "time", "lat", "lon", "lsr_source"]
    if not frames:
        return pd.DataFrame(columns=columns, index=pd.Index([], name="textref_uid"))
    return pd.concat(frames).drop_duplicates("textref_uid").set_index("textref_uid")[columns]
