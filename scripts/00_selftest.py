#!/usr/bin/env python
"""Stage 00 — confirm the environment, without network, GPU, data or credentials.

The project has no test suite. This is the substitute: a colleague who has just
cloned the repository and installed the requirements can run one command and get
a straight answer to "is this working?" — which otherwise requires 4.7 GB of data
and an hour of reading.

It checks three things, in increasing specificity:

1. every library module imports and every stage script compiles — which is what
   catches a file that was written but never committed;
2. configuration resolves — the window, the paths, the thresholds;
3. the pure functions behave, on synthetic inputs. These are the checks that were
   run informally while the code was written; keeping them here means a later
   change that breaks one is noticed by whoever made it.

Run it after any change to `src/tornado_dataset/`::

    python scripts/00_selftest.py
"""

from __future__ import annotations

import importlib
import py_compile
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

MODULES = [
    "tornado_dataset.config", "tornado_dataset.http", "tornado_dataset.ids",
    "tornado_dataset.llm", "tornado_dataset.viz",
    "tornado_dataset.dat.fetch", "tornado_dataset.dat.geometry",
    "tornado_dataset.dat.link", "tornado_dataset.dat.evaluate",
    "tornado_dataset.dat.hazards", "tornado_dataset.dat.storm_events",
    "tornado_dataset.dat.episodes", "tornado_dataset.dat.spc_tornadoes",
    "tornado_dataset.dat.episode_table", "tornado_dataset.dat.references",
    "tornado_dataset.dat.spc_watches", "tornado_dataset.dat.merge_check",
    "tornado_dataset.dat.unmatched_check", "tornado_dataset.handcheck",
    "tornado_dataset.text.link_check", "tornado_dataset.text.names",
    "tornado_dataset.geo.gazetteer", "tornado_dataset.geo.pixels",
    "tornado_dataset.text.tiering", "tornado_dataset.text.iem",
    "tornado_dataset.text.gdelt", "tornado_dataset.text.lexisnexis",
    "tornado_dataset.text.labelling", "tornado_dataset.text.mediacloud",
    "tornado_dataset.text.lexisnexis_filter", "tornado_dataset.text.fulltext",
    "tornado_dataset.text.fulltext_corpus",
    "tornado_dataset.text.linking", "tornado_dataset.text.matching",
    "tornado_dataset.text.corpora",
    "tornado_dataset.text.overlap", "tornado_dataset.text.records",
    "tornado_dataset.text.same_source", "tornado_dataset.text.same_source_view",
    "tornado_dataset.text.official",
    "tornado_dataset.locref.settings", "tornado_dataset.locref.text",
    "tornado_dataset.locref.datasets", "tornado_dataset.locref.splits",
    "tornado_dataset.locref.readout", "tornado_dataset.locref.stacking",
    "tornado_dataset.locref.members.protocol", "tornado_dataset.locref.members.adapters",
    "tornado_dataset.locref.members.cli", "tornado_dataset.locref.runner",
    "tornado_dataset.locref.llm", "tornado_dataset.locref.extract",
    "tornado_dataset.locref.align", "tornado_dataset.locref.calibration",
    "tornado_dataset.locref.vote", "tornado_dataset.locref.adjudicate",
    "tornado_dataset.locref.roles", "tornado_dataset.locref.pipeline",
    "tornado_dataset.locref.stats", "tornado_dataset.locref.scoring",
    "tornado_dataset.locref.corpus", "tornado_dataset.locref.experiments",
]

failures: list[str] = []
checks = 0


def check(name: str, fn) -> None:
    """Run one check, recording rather than raising, so one failure is not the end."""
    global checks
    checks += 1
    try:
        fn()
        print(f"  ok    {name}")
    except Exception as exc:                      # noqa: BLE001 — report everything
        failures.append(f"{name}: {exc}")
        print(f"  FAIL  {name}: {exc}")
        if "--verbose" in sys.argv:
            traceback.print_exc()


# ── 1. imports and compilation ──────────────────────────────────────────────
print("modules")
for module in MODULES:
    check(module.replace("tornado_dataset.", ""), lambda m=module: importlib.import_module(m))

print("\nviewer (needs flask)")
check("viewer.app", lambda: importlib.import_module("tornado_dataset.viewer.app"))
check("viewer.fulltext", lambda: importlib.import_module("tornado_dataset.viewer.fulltext"))

print("\nstage scripts compile")
scripts = sorted(p for p in (REPO / "scripts").glob("*.py")
                 if p.name[0].isdigit() or p.stem in ("_bootstrap", "viewer"))
for path in scripts:
    check(path.name, lambda p=path: py_compile.compile(str(p), doraise=True))
if len(scripts) < 41:
    failures.append(f"only {len(scripts)} stage scripts found — expected 41 "
                    "(00, 10-26, 30-35, 40-43, 50-51, 60-69, viewer, _bootstrap). "
                    "Some are probably untracked.")
    print(f"  FAIL  expected 41 stage scripts, found {len(scripts)}")

# ── 2. configuration ────────────────────────────────────────────────────────
print("\nconfiguration")
from tornado_dataset import config                                    # noqa: E402


def config_sane() -> None:
    assert config.WINDOW_START < config.WINDOW_END, "window is inverted"
    assert config.REPO_ROOT.exists(), "REPO_ROOT does not exist"
    for name in ("DATA_DIR", "RAW_DIR", "INTERIM_DIR", "PROCESSED_DIR", "OUTPUT_DIR"):
        assert getattr(config, name).is_absolute(), f"{name} is not absolute"
    assert 0 < config.LINK_MIN_SCORE < 1, "LINK_MIN_SCORE out of range"


check("window and paths", config_sane)


# ── 3. pure functions ───────────────────────────────────────────────────────
print("\nbehaviour")
from tornado_dataset.text import fulltext, labelling, lexisnexis_filter  # noqa: E402
from tornado_dataset.text import matching, mediacloud                    # noqa: E402
from tornado_dataset.text import gdelt                                   # noqa: E402
from tornado_dataset.text import corpora                                 # noqa: E402
from tornado_dataset.text import fulltext_corpus                         # noqa: E402


def evidence_windows_reach_late_mentions() -> None:
    """A prefix would miss a tornado first named 300 words in; windows must not."""
    body = " ".join(f"w{i}" for i in range(500)).replace("w300", "tornado")
    text, n = lexisnexis_filter.evidence_windows(body)
    assert n == 1, f"expected 1 mention, got {n}"
    assert "tornado" in text, "late mention was dropped"
    assert "w0" in text, "lede anchor was dropped"
    lede, _ = lexisnexis_filter.render_evidence({"body": body}, "lede150")
    assert "tornado" not in lede, "the lede150 control should miss it"


def paywall_stub_is_a_failure_not_an_article() -> None:
    """A 'subscribe to continue' teaser must never enter the corpus as text."""
    html = ("<html><body><article><p>Subscribe to continue reading this article. "
            + "Already a subscriber? Sign in. " * 12 + "</p></article></body></html>")
    _, _, reason = fulltext.extract_text(html, "http://example.com/a")
    assert reason, "a paywall teaser was accepted as an article"


def uncached_gdelt_query_is_a_third_state() -> None:
    """"Never fetched" must not read as "failed" or as "GDELT has nothing"."""
    import datetime as dt
    import tempfile
    from pathlib import Path
    empty = Path(tempfile.mkdtemp())
    got = gdelt.query_articles("Joplin tornado", dt.date(2011, 5, 22),
                               dt.date(2011, 5, 23), cache_dir=empty, cache_only=True)
    assert got is gdelt.NOT_CACHED, f"expected NOT_CACHED, got {got!r}"
    assert got is not None and got != [], "the third state collapsed into another"


def url_normalisation_keeps_the_article_id() -> None:
    """Dropping the query merged 2,253 distinct articles into one identifier."""
    import pandas as pd
    u = pd.Series(["https://ktbb.com/post/?p=1379487",
                   "https://ktbb.com/post/?p=1397923",
                   "https://www.cnn.com/a/b.html?utm_source=x&fbclid=y",
                   "https://cnn.com/a/b.html"])
    n = corpora.normalise_url(u)
    assert n.iloc[0] != n.iloc[1], "query-borne article ids must stay distinct"
    assert n.iloc[2] == n.iloc[3], "tracking parameters must be stripped"


def story_id_separates_recurring_headlines() -> None:
    """The same headline in two different years is two stories, not one."""
    import pandas as pd
    s = corpora._story_id(pd.Series(["Storms move through the area"] * 2),
                          pd.Series(["2012-04-14", "2019-05-20"]))
    assert s.nunique() == 2, "a recurring headline collapsed across years"


def components_are_transitive() -> None:
    """A story reached through an intermediate corpus must count once."""
    comp = corpora.components([("L::a", "M::b"), ("M::b", "G::c")])
    assert len(set(comp.values())) == 1, "transitive merge failed"
    two = corpora.components([("L::a", "M::b"), ("L::x", "M::y")])
    assert len(set(two.values())) == 2, "disjoint pairs were merged"


def soft_404_to_the_front_page_is_caught() -> None:
    """A dead article that 200s with the homepage must not pass as the article."""
    assert fulltext._redirected_home("https://cbsnews.com/news/tornado-kills-3",
                                     "https://www.cbsnews.com/", "direct")
    assert not fulltext._redirected_home("https://cbsnews.com/news/tornado-kills-3",
                                         "https://cbsnews.com/news/tornado-kills-3",
                                         "direct")
    # an archive fetch's final URL is the archive's, so it is never judged
    assert not fulltext._redirected_home("https://cbsnews.com/news/x",
                                         "https://web.archive.org/", "wayback")


def english_check_separates_prose_from_spanish() -> None:
    en = "The tornado tore through the town and it was the worst storm in a decade."
    es = "El tornado arrasó la ciudad y fue la peor tormenta en una década entera."
    assert fulltext._stopword_share(en) >= fulltext.MIN_ENGLISH_STOPWORD_SHARE
    assert fulltext._stopword_share(es) < fulltext.MIN_ENGLISH_STOPWORD_SHARE


def unparseable_answer_is_not_a_judgement() -> None:
    """A model answer that never arrived must not look like a decision."""
    out = labelling.parse_llm_answers([None, "not json at all",
                                       '{"primary": "EVENT", "conf": 0.9}'])
    assert list(out.primary) == ["UNCLEAR", "UNCLEAR", "EVENT"]
    assert list(out.parsed) == [False, False, True]
    assert not out.loc[0, "is_outbreak"], "flags must default False, not NaN"


def protect_rule_is_enforced() -> None:
    """The owner's rule: text naming weather is never a non-meteorological use."""
    import pandas as pd
    frame = pd.DataFrame({"protected": [True, False], "nonmet_sense": [True, True]})
    repaired = labelling.enforce_protect_invariant(frame)
    assert repaired == 1, f"expected 1 repair, got {repaired}"
    assert list(frame.nonmet_sense) == [False, True]


def dedup_groups_collapse_syndication() -> None:
    import pandas as pd
    frame = pd.DataFrame({
        "title": ["Tornado hits Marshall County", "TORNADO HITS MARSHALL COUNTY!",
                  "Something else entirely"],
        "url": ["http://a.com/x", "http://b.com/a-longer-slug-here", "http://c.com/z"],
    })
    out = mediacloud.add_dedup_groups(frame)
    assert out.dup_group.nunique() == 2, "case/punctuation variants should collapse"
    assert out.is_representative.sum() == 2, "exactly one representative per group"
    # The representative is the copy with the most evidence in its slug.
    assert out.loc[out.is_representative, "url"].str.contains("longer-slug").any(), \
        "representative should be the copy with the richest URL slug"


def title_similarity_separates_stories() -> None:
    same = matching.title_similarity("Tornado slams Dallas; 4 killed in Arkansas",
                                     "Tornado slams Dallas, 4 killed in Arkansas")
    diff = matching.title_similarity("Tornado slams Dallas; 4 killed in Arkansas",
                                     "Council approves new library budget")
    assert same["jaccard"] > 0.8, f"same story scored {same['jaccard']}"
    assert diff["jaccard"] < 0.2, f"unrelated scored {diff['jaccard']}"


def body_key_is_content_derived() -> None:
    """The join key must survive a process boundary, unlike factorize order."""
    import pandas as pd
    a = lexisnexis_filter.body_key(pd.Series(["A tornado struck the town."]))
    b = lexisnexis_filter.body_key(pd.Series(["a  TORNADO struck the town!"]))
    assert a.iloc[0] == b.iloc[0], "normalisation should make these identical"


def kappa_corrects_for_rare_flags() -> None:
    """Two labellers who never set a flag must not look like they agree on it."""
    assert abs(fulltext_corpus.cohen_kappa([1, 0, 1, 0], [1, 0, 1, 0]) - 1.0) < 1e-9
    import math
    assert math.isnan(fulltext_corpus.cohen_kappa([0] * 5, [0] * 5)), \
        "kappa on a never-set flag must be undefined, not perfect"
    k = fulltext_corpus.cohen_kappa([1, 1, 0, 0], [1, 0, 1, 0])
    assert abs(k) < 1e-9, f"independent labels should give kappa 0, got {k}"


def fulltext_bodies_keep_both_labels_apart() -> None:
    """Headline labels ride along under hl_; one shared body is labelled once."""
    import pandas as pd
    body = "A tornado touched down in Moore on Monday. " * 30
    store = {"http://a.com/1": {"status": "ok", "text": body, "via": "direct"},
             "http://b.com/2": {"status": "ok", "text": body, "via": "wayback"},
             "http://c.com/3": {"status": "paywall"}}
    pop = pd.DataFrame({"url": list(store), "title": ["Moore tornado", "Tornado hits Moore",
                                                       "x"],
                        "publish_date": ["2013-05-20"] * 3, "media_name": ["a", "b", "c"],
                        "dup_group": [1, 2, 3], "year_band": ["2010-2015"] * 3,
                        "domain_size": ["small"] * 3, "primary": ["EVENT"] * 3,
                        "conf": [0.9] * 3, "is_outbreak": [False] * 3})
    df = fulltext_corpus.load_bodies(store, pop)
    assert len(df) == 2, "only retrieved bodies are rows"
    assert {"headline", "source", "pub_date", "body", "hl_primary", "hl_is_outbreak"} \
        <= set(df.columns)
    assert "primary" not in df.columns, "an unprefixed label would collide with stage 34's"
    assert df.body_key.nunique() == 1 and df.is_representative.sum() == 1


def cross_corpus_reads_either_edge_direction() -> None:
    import pandas as pd
    stories = pd.DataFrame({"headline": ["Tornado hits Moore"], "pub_date": ["2013-05-20"],
                            "hl_primary": ["EVENT"], "ft_primary": ["NOT_TORNADO_EVENT"]})
    sid = corpora._story_id(stories.headline, stories.pub_date).iloc[0]
    lexis = pd.DataFrame({"story_id": ["ln1", "ln2"], "primary": ["EVENT", "EVENT"]})
    edges = pd.DataFrame({"left_story": ["ln1", sid], "right_story": [sid, "ln2"],
                          "left_corpus": ["lexisnexis", "mediacloud"],
                          "right_corpus": ["mediacloud", "lexisnexis"]})
    pairs = fulltext_corpus.cross_corpus(stories, lexis, edges)
    assert len(pairs) == 2, f"expected both edge orientations, got {len(pairs)}"
    assert set(pairs.ln_story) == {"ln1", "ln2"}


def archive_refetch_skips_settled_and_retries_transient() -> None:
    """A rerun must retry a connection error but never a missing snapshot."""
    log = {"a": {"outcome": "ok"}, "b": {"outcome": "no_snapshot"},
           "c": {"outcome": "extract:too_short_26w"},
           "d": {"outcome": "archive_ConnectionError"}}
    items = [{"url": u} for u in ("a", "b", "c", "d", "e")]
    todo = [i["url"] for i in fulltext.refetch_pending(items, log)]
    assert todo == ["d", "e"], f"expected the transient and the untried, got {todo}"


def storm_events_times_are_standard_time() -> None:
    """Storm Data is local *standard* time all year; "CST-6" means UTC-6 in July too."""
    import pandas as pd
    from tornado_dataset.dat import storm_events
    utc = storm_events.to_utc(pd.Series(["15-JUL-25 15:52:00", "15-JAN-25 15:52:00"]),
                              pd.Series(["CST-6", "CST"]))
    assert list(utc.dt.hour) == [21, 21], f"got {list(utc.dt.hour)}"
    listing = ("StormEvents_details-ftp_v1.0_d2025_c20260316.csv.gz "
               "StormEvents_details-ftp_v1.0_d2025_c20260819.csv.gz")
    assert storm_events.latest_files(listing)[2025].endswith("c20260819.csv.gz")


def mistyped_end_dates_are_repaired() -> None:
    """A 7-minute tornado with an end date two years later must not span two years."""
    import pandas as pd
    from tornado_dataset.dat import episodes
    t0 = pd.to_datetime(pd.Series(["2013-03-18T17:11:00Z", "2013-03-18T17:11:00Z",
                                   "2013-03-18T17:11:00Z"]), utc=True)
    t1 = pd.to_datetime(pd.Series(["2015-01-23T17:18:00Z", "2013-03-18T17:30:00Z",
                                   "2013-03-20T05:00:00Z"]), utc=True)
    fixed, bad = episodes.repair_end_times(t0, t1)
    minutes = list(((fixed - t0).dt.total_seconds() / 60).round())
    assert minutes == [7, 19, 0], f"got {minutes}"
    assert list(bad) == [True, False, True]


def space_time_links_across_the_day_boundary() -> None:
    """Two tornadoes 30 min apart at 12 UTC: one episode by time gap, two by day."""
    import pandas as pd
    from shapely.geometry import LineString
    from tornado_dataset.dat import episodes
    h = pd.DataFrame({
        "geom": [LineString([(0, 0), (1000, 0)]), LineString([(5000, 0), (6000, 0)]),
                 LineString([(9e6, 0), (9.001e6, 0)])],
        "t0": pd.to_datetime(["2020-04-13T11:45Z", "2020-04-13T12:15Z",
                              "2020-04-13T12:15Z"], utc=True),
        "convective_day": ["2020-04-12", "2020-04-13", "2020-04-13"]})
    h["t1"] = h.t0
    by_day = episodes.convective_day(h, 200_000)
    by_gap = episodes.space_time(h, 200_000, 3 * 3600)
    assert by_day[0] != by_day[1], "the day rule should cut at 12 UTC"
    assert by_gap[0] == by_gap[1] != by_gap[2], "time gap should join near, keep far apart"
    assert abs(episodes.adjusted_rand(by_gap, by_gap) - 1.0) < 1e-9


def county_segments_chain_into_tornadoes_and_link_offices() -> None:
    """A tornado crossing from one office into another joins both offices' episodes."""
    import pandas as pd
    from tornado_dataset.dat import storm_events
    t = pd.DataFrame({
        "EVENT_ID": [10, 11, 12, 20], "EPISODE_ID": [1, 2, 2, 3],
        "WFO": ["MEG", "LZK", "LZK", "LZK"], "STATE": ["ARKANSAS"] * 4,
        "CZ_FIPS": [55, 31, 31, 99],
        "TOR_OTHER_WFO": ["LZK", None, None, None], "TOR_OTHER_CZ_STATE": ["AR", None, None, None],
        "TOR_OTHER_CZ_FIPS": [31, None, None, None],
        "BEGIN_LAT": [35.0, 35.1, 35.1, 36.0], "BEGIN_LON": [-90.0, -90.1, -90.5, -91.0],
        "END_LAT": [35.1, 35.2, 35.2, 36.1], "END_LON": [-90.1, -90.2, -90.6, -91.1],
        "begin_utc": pd.to_datetime(["2025-03-14T20:00Z", "2025-03-14T20:10Z",
                                     "2025-03-15T09:00Z", "2025-03-14T20:10Z"], utc=True)})
    t["end_utc"] = t.begin_utc + pd.Timedelta(minutes=10)
    t["TORNADO_KEY"] = storm_events.chain_segments(t)
    assert t.TORNADO_KEY.tolist()[:2] == ["setor_10", "setor_10"], t.TORNADO_KEY.tolist()
    assert t.TORNADO_KEY[2] != "setor_10", "a later tornado in the same county must not chain"
    linked = storm_events.link_episodes(t)
    assert linked[0] == linked[1] == linked[2] == "selep_1", linked.tolist()
    assert linked[3] == "selep_3"


def spc_records_are_cst_and_whole_tracks() -> None:
    """SPC times are CST (UTC-6) year round; only sg == 1 rows are whole tracks."""
    import tempfile
    from pathlib import Path
    from tornado_dataset.dat import spc_tornadoes
    csv = ("om,yr,mo,dy,date,time,tz,st,slat,slon,elat,elon,ns,sn,sg,edat,etime\n"
           "12,2025,7,15,2025-07-15,15:52:00,3,OK,35.0,-97.0,35.1,-96.9,1,1,1,"
           "2025-07-15,16:01:00\n"
           "12,2025,7,15,2025-07-15,15:52:00,3,OK,35.0,-97.0,35.1,-96.9,1,0,-9,,\n")
    path = Path(tempfile.mkdtemp()) / "2010-2025_actual_tornadoes.csv"
    path.write_text(csv)
    df, notes = spc_tornadoes.load(path, [2025])
    assert len(df) == 1 and notes["dropped_not_whole_track"] == 1
    assert df.begin_utc.iloc[0].hour == 21 and df.spc_id.iloc[0] == "spc_2025_12"
    assert (df.end_utc.iloc[0] - df.begin_utc.iloc[0]).total_seconds() == 540
    page = "1950-2024_actual_tornadoes.csv 1950-2025_actual_tornadoes.csv"
    assert spc_tornadoes.latest_file(page) == "1950-2025_actual_tornadoes.csv"


def dat_clock_errors_are_repaired_on_the_hour() -> None:
    """A DAT time off by whole hours links to its SPC track; one off by 5h17m does not."""
    import pandas as pd
    from shapely.geometry import LineString
    from tornado_dataset.dat import spc_tornadoes as spc
    t = pd.Timestamp("2012-04-14 21:00", tz="UTC")
    tracks = pd.DataFrame({"spc_id": ["spc_a", "spc_b", "spc_c"],
                           "begin_utc": [t, t + pd.Timedelta(hours=30), t],
                           "end_utc": [t + pd.Timedelta(minutes=10)] * 3,
                           "mag": [2, 1, 0]})
    geoms = [LineString([(0, 0), (5000, 0)]), LineString([(100_000, 0), (105_000, 0)]),
             LineString([(200_000, 0), (205_000, 0)])]
    line = lambda x: LineString([(x, 300), (x + 5000, 300)])  # noqa: E731
    hazards = pd.DataFrame({
        "hazard_uid": ["local", "date", "jitter", "first"],
        # local clock stored as UTC (CDT, 5 h early); wrong date (+1 day) plus
        # 6 h early; 5 h 17 min early (no clock error does that); already linked.
        "t0": [t - pd.Timedelta(hours=5), t + pd.Timedelta(hours=30 - 24 - 6),
               t - pd.Timedelta(hours=5, minutes=17), t],
        "track": [line(0), line(100_000), line(200_000), line(0)],
        "efscale": ["EF2", "EF1", "EF0", "EF2"],
        "dat_event_ids": [None, "greenwood_20120415", None, None]})
    first = spc.with_first_pass_columns(pd.DataFrame({
        "spc_id": ["spc_a"], "hazard_uid": ["first"], "distance_m": [300.0], "gap_s": [0.0],
        "rank_for_event": [1], "rank_for_hazard": [1],
        "link_method": ["spatial_temporal_join"]}), tracks, hazards)
    fixed, stats = spc.repair_time_links(tracks, geoms, hazards, first)
    got = fixed.set_index("hazard_uid")
    assert set(got.index) == {"local", "date"}, f"got {sorted(got.index)}"
    assert got.loc["local", "time_offset_h"] == 5
    assert got.loc["local", "offset_class"] == "local_as_utc"
    assert got.loc["date", "offset_class"] == "date+1+local_as_utc", got.loc["date", "offset_class"]
    assert bool(got.loc["local", "spc_already_linked"]) and not bool(got.loc["date", "spc_already_linked"])
    assert bool(got.loc["local", "ef_agrees"]) and stats["candidates"] == 3
    both = pd.concat([first, fixed], ignore_index=True)
    assert spc.event_id_date_check(both, tracks, hazards).tolist() == [None, "spc", None]
    assert spc.offset_class(-1) == "dst" and spc.offset_class(-24) == "date-1"
    assert spc.offset_class(3) == "unexplained"
    import datetime as dt
    assert spc.event_id_dates("7/12/16 Chip Falls") == {dt.date(2016, 7, 12)}
    assert spc.event_id_dates("UNR-2019-0629-Allen") == {dt.date(2019, 6, 29)}
    assert spc.event_id_dates("ilx061921;Erath 121322") == set()


def same_footprint_links_a_free_spc_track() -> None:
    """Both ends on DAT's track, a free SPC track, within 72 h: one tornado, not two."""
    import pandas as pd
    from shapely.geometry import LineString
    from tornado_dataset.dat import spc_tornadoes as spc
    t = pd.Timestamp("2016-05-31 23:53", tz="UTC")
    ids = ["taken", "free", "half", "late", "noon"]
    tracks = pd.DataFrame({"spc_id": ids,
                           "begin_utc": [t, t, t, t + pd.Timedelta(hours=80), t],
                           "mag": [1, 1, 1, 1, 2]})
    seg = lambda x, n=5000: LineString([(x, 0), (x + n, 0)])  # noqa: E731
    # "half": SPC's track runs 3 km beyond DAT's, so only its start is on it.
    geoms = [seg(0), seg(100_000), seg(200_000, 8000), seg(300_000), seg(400_000)]
    hazards = pd.DataFrame({
        "hazard_uid": ["dup", "jitter", "partial", "far_off", "midnight"],
        "t0": [t - pd.Timedelta(hours=9, minutes=11)] * 4
              + [pd.Timestamp("2016-05-31 00:00", tz="UTC")],
        "track": [LineString([(x, 20), (x + 5000, 20)])
                  for x in (0, 100_000, 200_000, 300_000, 400_000)],
        "efscale": ["EF1", "EF1", "EF1", "EF1", "EF2"]})
    first = spc.with_first_pass_columns(pd.DataFrame({
        "spc_id": ["taken"], "hazard_uid": ["other"], "distance_m": [0.0], "gap_s": [0.0],
        "rank_for_event": [1], "rank_for_hazard": [1],
        "link_method": ["spatial_temporal_join"]}), tracks, hazards)
    got, stats = spc.footprint_links(tracks, geoms, hazards, first)
    got = got.set_index("hazard_uid")
    assert set(got.index) == {"jitter", "midnight"}, f"got {sorted(got.index)}"
    assert got.loc["jitter", "spc_id"] == "free" and got.loc["jitter", "offset_class"] == "other"
    assert got.loc["midnight", "offset_class"] == "dat_midnight"
    assert got.loc["jitter", "link_method"] == "footprint_match"
    assert abs(got.loc["jitter", "endpoint_m"] - 20) < 1e-6 and bool(got.loc["jitter", "ef_agrees"])


def hazard_times_take_spc_or_repaired_ends() -> None:
    """SPC's start and end where DAT's time was wrong; DAT ends repaired or left empty."""
    import pandas as pd
    from tornado_dataset.dat import episode_table
    uids = ["ok", "typo", "none", "lost", "clock", "foot"]
    begin = "2020-04-12T20:00:00+00:00"
    hazards = pd.DataFrame({
        "hazard_uid": uids, "hazard_source": "dat", "time_begin_utc": begin,
        "convective_day": "2020-04-12",
        # 10 min; a mistyped date (+1 day, clock 10 min on); none; three days and
        # seven hours on (no plausible clock time); wrong clocks, SPC's to be used.
        "time_end_utc": ["2020-04-12T20:10:00+00:00", "2020-04-13T20:10:00+00:00", None,
                         "2020-04-15T03:00:00+00:00", "2020-04-12T20:10:00+00:00",
                         "2020-04-12T20:10:00+00:00"]})
    member = pd.DataFrame({"hazard_uid": uids, "spc_id": ["a", "b", "c", "d", "e", "f"],
                           "spc_link_method": ["spatial_temporal_join"] * 4
                           + ["time_repaired", "footprint_match"]})
    tracks = pd.DataFrame({"spc_id": list("abcdef"),
                           "begin_utc": ["2020-04-12 20:00:00+00:00"] * 4
                           + ["2020-04-13 01:00:00+00:00", "2020-04-13 05:00:00+00:00"],
                           "end_utc": ["2020-04-12 20:10:00+00:00"] * 4
                           + ["2020-04-13 01:20:00+00:00", "2020-04-13 05:30:00+00:00"]})
    t = episode_table.event_times(hazards, member, tracks).set_index("hazard_uid")
    assert t.at["ok", "end_utc"] == "2020-04-12T20:10:00+00:00" and not t.at["ok", "end_repaired"]
    assert t.at["typo", "end_utc"] == "2020-04-12T20:10:00+00:00" and t.at["typo", "end_repaired"]
    assert pd.isna(t.at["none", "end_utc"]) and not t.at["none", "end_repaired"]
    assert pd.isna(t.at["lost", "end_utc"]) and not t.at["lost", "end_repaired"]
    assert t.at["clock", "end_utc"] == "2020-04-13T01:20:00+00:00"
    assert t.at["foot", "time_source"] == "spc_track" and t.at["foot", "convective_day"] == "2020-04-12"
    assert t.at["foot", "begin_utc"] == "2020-04-13T05:00:00+00:00"


def dat_reference_extends_through_spc() -> None:
    """A DAT hazard with no Storm Events match of its own takes its SPC track's."""
    import pandas as pd
    from tornado_dataset.dat import episodes
    dat = pd.Series(["h1", "h2", "h3"])
    direct = pd.DataFrame({"hazard_uid": dat, "EPISODE_ID": [10, None, None],
                           "WFO": ["OUN", None, None]})
    spc_links = pd.DataFrame({"hazard_uid": ["h1", "h2"], "spc_id": ["s1", "s2"],
                              "rank_for_hazard": [1, 1]})
    spc_se = pd.DataFrame({"spc_id": ["s1", "s2"], "EPISODE_ID": [10, 20],
                           "WFO": ["OUN", "TSA"], "EVENT_ID": [1, 2],
                           "rank_for_hazard": [1, 1]})
    via = episodes.reference_via_spc(dat, spc_links, spc_se)
    ref, stats = episodes.combine_references(direct, via)
    assert ref.EPISODE_ID.tolist()[:2] == [10, 20] and pd.isna(ref.EPISODE_ID[2])
    assert ref.ref_source.tolist()[:2] == ["direct", "via_spc"] and pd.isna(ref.ref_source[2])
    assert stats["via_spc_only"] == 1 and stats["agree_episode"] == 1.0
    assert ref.WFO[1] == "TSA"


def spc_episodes_carry_to_dat_hazards() -> None:
    """DAT hazards take their closest SPC track's episode; unmatched ones stand alone."""
    import pandas as pd
    from tornado_dataset.dat import episodes
    labels = pd.Series([0, 0, 1])
    spc_uid = pd.Series(["spc_a", "spc_b", "spc_c"])
    dat_uid = pd.Series(["h1", "h2", "h3", "h4"])
    links = pd.DataFrame({"hazard_uid": ["h1", "h2", "h2", "h3"],
                          "spc_id": ["spc_a", "spc_c", "spc_b", "spc_c"],
                          "rank_for_hazard": [1, 2, 1, 1]})
    lab, matched = episodes.project_labels(labels, spc_uid, dat_uid, links)
    assert lab[0] == lab[1] != lab[2], f"got {lab.tolist()}"
    assert list(matched) == [True, True, True, False]
    assert lab[3] not in set(lab[:3]), "an unmatched hazard must be its own episode"


def episode_counts_cover_all_spc_tornadoes() -> None:
    """Counts come from SPC membership; EF-U is neither EF0 nor EF1+; DAT goes by its track."""
    import pandas as pd
    from tornado_dataset.dat import episodes
    h = pd.DataFrame({"hazard_uid": ["s1", "s2", "s3", "s4"], "mag": [0, 1, -9, 2]})
    labels = pd.Series([0, 0, 0, 1])
    dat_spc = pd.Series(["s1", "s4", "s4", None])     # one DAT hazard has no SPC track
    c = episodes.episode_counts(labels, h, dat_spc).set_index("episode")
    assert c.n_spc.tolist() == [3, 1] and c.n_spc_ef1plus.tolist() == [1, 1], c
    assert c.n_spc_unrated.tolist() == [1, 0] and c.n_dat.tolist() == [1, 2], c


def every_spc_episode_is_published_with_its_hazards() -> None:
    """All SPC groups published; DAT hazards carried over, unlinked SPC tornadoes as hazards."""
    import pandas as pd
    from tornado_dataset.dat import episode_table as et
    t = pd.to_datetime(["2020-04-12T11:00", "2020-04-12T13:00", "2020-05-01T20:00",
                        "2020-04-12T12:00"], utc=True)
    frame = pd.DataFrame({"hazard_uid": ["s1", "s2", "s3", "s4"], "t0": t, "t1": t,
                          "convective_day": ["2020-04-11", "2020-04-12", "2020-05-01",
                                             "2020-04-12"], "mag": [1, -9, 2, 0]})
    tracks = pd.DataFrame({"spc_id": ["s1", "s2", "s3", "s4"], "fat": [1, 0, 3, 0],
                           "inj": [2, 0, 5, 0], "len": [1.0] * 4, "wid": [50] * 4,
                           "st": ["OK"] * 4})
    labels = pd.Series([0, 0, 1, 0])          # s1, s2, s4 one episode across 12 UTC; s3 alone
    hazards = pd.DataFrame({"hazard_uid": ["h1", "h2", "h3", "h4"],
                            "convective_day": ["2020-04-11"] * 4,
                            "time_begin_utc": ["2020-04-12T11:00+00:00"] * 3 + [None],
                            "time_end_utc": [None] * 4, "efscale": ["EF1", "EF2", "EF0", "EF0"],
                            "fatalities": [1, 0, 0, 0], "injuries": [0, 0, 0, 0],
                            "wfo_all": ["OUN", "OUN;TSA", None, None]})
    links = pd.DataFrame({"hazard_uid": ["h1", "h2", "h1"], "spc_id": ["s1", "s1", "s4"],
                          "rank_for_hazard": [1, 1, 2],
                          "link_method": ["spatial_temporal_join", "time_repaired",
                                          "spatial_temporal_join"]})
    unmatched = pd.DataFrame({"hazard_uid": ["h3", "h4"],
                              "time_begin_utc": ["2020-04-12T11:00+00:00", None],
                              "nearest_spc_id": ["s1", None], "nearest_distance_km": [0.0, None],
                              "nearest_offset_h": [24.0, None]})
    episodes, member, grouping, spc_hazards = et.build(frame, labels, tracks, hazards, links,
                                                       unmatched=unmatched)
    assert len(episodes) == 2, "every SPC group is published, with or without DAT"
    big = episodes[episodes.has_dat].iloc[0]
    assert (big.n_dat, big.n_spc_hazards, big.n_spc, big.n_spc_ef1plus, big.n_spc_unrated) \
        == (2, 1, 3, 1, 1), big
    assert big.convective_days == "2020-04-11;2020-04-12" and big.max_efscale == "EF2"
    assert big.wfos == "OUN;TSA" and big.spc_fatalities == 1
    lone = episodes[~episodes.has_dat].iloc[0]
    assert lone.n_spc_hazards == 1 and pd.isna(lone.fatalities) and lone.spc_fatalities == 3
    roles = grouping.set_index("spc_id").role.to_dict()
    assert roles == {"s1": "dat_closest", "s2": "spc_hazard", "s3": "spc_hazard",
                     "s4": "dat_secondary"}, roles
    assert sorted(spc_hazards.spc_id) == ["s2", "s3"], "a linked SPC track is no hazard"
    assert spc_hazards.set_index("spc_id").efscale.to_dict() == {"s2": "EFU", "s3": "EF2"}
    m = member.set_index("hazard_uid")
    assert m.loc[["h3", "h4"]].episode_uid.isna().all(), "no SPC track, no episode"
    assert m.spc_match_status.loc[["h1", "h3", "h4"]].tolist() == [
        "linked", "probable_duplicate", "untimed_no_spc"]
    again, _, _, _ = et.build(frame, labels, tracks, hazards.iloc[:2], links)
    assert big.episode_uid in set(again.episode_uid), "episode ids rest on SPC tracks only"


def populations_go_to_the_nearest_namesake() -> None:
    """A Census population goes to the same-named GNIS place nearest its point, not to all."""
    from tornado_dataset.geo import gazetteer as gz
    places = [{"name": "Oxford", "state": "Mississippi", "lat": 34.37, "lon": -89.52},
              {"name": "Oxford", "state": "Mississippi", "lat": 31.10, "lon": -90.80},
              {"name": "Oklahoma City", "state": "Oklahoma", "lat": 35.47, "lon": -97.52},
              {"name": "Lexington", "state": "Kentucky", "lat": 38.05, "lon": -84.50},
              {"name": "Lexington-Fayette", "state": "Kentucky", "lat": 38.04, "lon": -84.46}]
    census = [{"name": "Oxford city", "state": "mississippi", "population": 26801,
               "lat": 34.36, "lon": -89.53, "aland_m2": 6e7},
              {"name": "Oklahoma City city", "state": "oklahoma", "population": 712919,
               "lat": 35.47, "lon": -97.51, "aland_m2": 1.5e9},
              {"name": "Lexington-Fayette urban county", "state": "kentucky",
               "population": 329437, "lat": 38.04, "lon": -84.46, "aland_m2": 7e8}]
    stats = gz.assign_population(places, census)
    assert [p["population"] for p in places] == [26801, 0, 712919, 329437, 0], places
    assert stats["assigned"] == 3 and stats["ambiguous_names_resolved"] == 1, stats


def place_and_county_names_fold() -> None:
    """Legal suffixes come off Census names only; county spellings meet."""
    from tornado_dataset.geo import gazetteer as gz
    assert gz.canonical_place_key("Oklahoma City") == "oklahoma city"
    assert gz.canonical_place_key("Oklahoma City city", census=True) == "oklahoma city"
    assert gz.canonical_place_key("Saint Louis") == gz.canonical_place_key("St. Louis")
    assert gz._census_keys("Weymouth Town city")[:2] == ["weymouth town", "weymouth"]
    assert gz._census_keys("Lexington-Fayette urban county")[0] == "lexington"
    for a, b in (("De Kalb", "DeKalb"), ("Prince Georges", "Prince George's"),
                 ("Dona Ana", "Doña Ana"), ("City of Richmond", "Richmond (city)"),
                 ("Mainland Dare", "Dare")):
        assert gz.county_key(a) == gz.county_key(b), (a, b)
    assert gz.county_key("Richmond (city)") != gz.county_key("Richmond")


def counties_need_a_share_and_offices_an_order() -> None:
    """A track grazing a county does not add it; the office follows DAT, Storm Events, counties."""
    from shapely.geometry import LineString, box
    from tornado_dataset.geo import gazetteer as gz
    a = {"ugc": "A", "proj": box(0, 0, 10_000, 10_000)}
    b = {"ugc": "B", "proj": box(10_000, 0, 20_000, 10_000)}
    shares, unit = gz.county_shares(LineString([(1_000, 5_000), (10_300, 5_000)]), [a, b])
    assert unit == "length" and [c["ugc"] for c in gz.keep_counties(shares, unit)] == ["A"]
    shares, unit = gz.county_shares(LineString([(1_000, 5_000), (19_000, 5_000)]), [a, b])
    assert {c["ugc"] for c in gz.keep_counties(shares, unit)} == {"A", "B"}
    assert gz.choose_wfo(["TSA", "OUN"], ["OUN", "TSA"], []) == ("OUN", "dat", ["OUN", "TSA"])
    assert gz.choose_wfo([], ["LZK"], ["MEG", "LZK"]) == ("LZK", "storm_events", ["LZK", "MEG"])
    assert gz.choose_wfo([], [], ["MEG"])[:2] == ("MEG", "spatial_join")
    assert gz.choose_wfo([], [], []) == (None, "none", [])


def record_texts_link_once_and_count_as_oracle() -> None:
    """Narratives reach one hazard by the first route; comments are one ref per text."""
    import pandas as pd
    from tornado_dataset.text import records, tiering
    membership = pd.DataFrame({
        "hazard_uid": ["hd1", "hd2", "hs1"], "hazard_source": ["dat", "dat", "spc"],
        "spc_id": ["s1", "s2", "s3"], "episode_uid": ["e1", "e1", "e2"]})
    grouping = pd.DataFrame({"spc_id": ["s1", "s2", "s3", "s4"],
                             "episode_uid": ["e1", "e1", "e2", "e2"]})
    se_links = pd.DataFrame({"EVENT_ID": [1, 2], "hazard_uid": ["hd1", "hd2"],
                             "rank_for_event": [1, 2]})
    spc_se = pd.DataFrame({"EVENT_ID": [1, 2, 3, 4], "spc_id": ["s3", "s2", "s3", "s4"],
                           "rank_for_event": [1, 1, 1, 1]})
    targets = records.event_targets(se_links, spc_se, membership, grouping)
    assert targets[1] == ("dat_direct", ["hd1"], "e1"), "a direct DAT link wins"
    assert targets[2] == ("dat_via_spc_track", ["hd2"], "e1")
    assert targets[3] == ("spc_hazard", ["hs1"], "e2")
    assert targets[4] == ("episode_only", [], "e2")
    se = pd.DataFrame({"EVENT_ID": [1, 3], "EPISODE_ID": [9, 9], "WFO": ["OUN", "OUN"],
                       "STATE": ["OKLAHOMA"] * 2, "CZ_NAME": ["CLEVELAND"] * 2,
                       "begin_utc": ["2020-04-12 20:00:00+00:00"] * 2, "BEGIN_LAT": [35.0] * 2,
                       "BEGIN_LON": [-97.0] * 2,
                       "EVENT_NARRATIVE": ["The tornado touched down and moved northeast.", "nan"],
                       "EPISODE_NARRATIVE": ["A strong upper trough moved across the Plains."] * 2})
    refs, links = records.storm_events_refs(se, targets)
    kinds = sorted(r["source_type"] for r in refs)
    assert kinds == ["storm_events_episode_narrative", "storm_events_narrative"], kinds
    assert all(r["text_role"] == "oracle" for r in refs), "survey products are oracle text"
    assert {(lk["target_uid"], lk["link_relation"]) for lk in links} == {
        ("hd1", "narrative_of"), ("e1", "episode_narrative_of"), ("e2", "episode_narrative_of")}
    hazards = pd.DataFrame({"hazard_uid": ["hd1"], "line_objectids": ["10;11"],
                            "polygon_objectids": ["20"], "wfo": ["OUN"],
                            "time_begin_utc": ["2020-04-12T20:00:00+00:00"]})
    features = {"line": {"10": {"comments": "EF1 tornado began near Noble.", "wfo": "OUN"},
                         "11": {"comments": "None"}},
                "polygon": {"20": {"comments": "EF1 tornado began near Noble."}}}
    refs, links = records.dat_comment_refs(hazards, features)
    assert len(refs) == 1 and refs[0]["record_id"] == "line:10;polygon:20", refs
    assert refs[0]["mentions_track"] and links[0]["link_relation"] == "comment_of"
    assert tiering.derive("NWS OUN", "dat_comment", None, None)["temporal_class"] == "post_survey"
    assert not records.mentions_track("A rain wrapped tornado caused no reported damage.")


def same_source_links_need_specific_wording() -> None:
    """Shared formulas do not link; shared tornado-specific wording does, transitively."""
    import random
    from tornado_dataset.text import same_source as ss
    assert ss.tokens("An EF-1 tornado (EF 2)") == ["an", "ef1", "tornado", "ef2"]
    formula = "the national weather service conducted a storm survey and found"
    texts = {f"h{i}": f"{formula} damage near town{i} on road{i}" for i in range(4)}
    counts = ss.hazard_counts((set(ss.runs(ss.tokens(t), 5)), {h}) for h, t in texts.items())
    common = ss.common_runs(counts, 3)
    assert hash(tuple(ss.tokens(formula)[:5])) in common, "a run of 4 hazards is a formula"
    two = ss.common_runs(ss.hazard_counts((set(ss.runs(ss.tokens(t), 5)), {h}) for h, t in
                                          list(texts.items())[:2]), 3)
    assert not two, "a run shared by two hazards is still specific"
    assert ss.common_runs(counts, None) == set(), "None switches the filter off"
    source = ("the tornado touched down west of noble and snapped dozens of trees before it "
              "crossed highway 9 and lifted east of the lake near the old mill")
    excerpt = "it crossed highway 9 and lifted east of the lake near the old mill"
    other = f"{formula} damage near town9 on road9"
    p = {k: ss.profile(t, 5, common) for k, t in
         (("source", source), ("excerpt", excerpt), ("other", other), ("f", texts["h0"]))}
    s = ss.compare(p["excerpt"], p["source"])
    assert s.a_in_b == 1.0 and s.b_in_a < 0.6 and s.shared >= 10, s
    assert ss.compare(p["f"], p["other"]).shared == 0, "only a formula in common"
    assert ss.groups(["a", "b", "c", "d"], [("a", "b"), ("c", "b")]) == {
        "a": 0, "b": 0, "c": 0, "d": 1}, "two excerpts of one text are one account"
    m, how = ss.choose_min_shared([0] * 2000, [0] * 200, 10, 0.001, 0.01)
    assert (m, how) == (10, "calibrated")
    m, _ = ss.choose_min_shared([0] * 1990 + [12] * 10, [0] * 200, 10, 0.001, 0.01)
    assert m == 13, f"0.5% of comparison pairs reach 12 shared tokens: needs 13, got {m}"
    assert ss.choose_min_shared([0] * 10, [0] * 10, 10, 0.001, 0.01)[1].startswith("floor")
    cut = ss.derive(source * 2, "truncate_170", random.Random(1))
    assert cut.endswith("(XXX)") and len(cut) <= 176
    assert ss.order_key("pns", 5, "x") < ss.order_key("lsr", 500, "a"), "PNS first on ties"


def sample_page_marks_what_was_counted() -> None:
    """The sample page highlights exactly the counted tokens and keeps the text intact."""
    import html
    import re
    from tornado_dataset.text import same_source as ss
    from tornado_dataset.text import same_source_view as view
    text = "An EF-1 tornado <b> crossed Hwy 9 & lifted...\nnear the OLD mill, chef 1 said"
    spans = ss.token_spans(text)
    assert [t for t, _, _ in spans] == ss.tokens(text), "spans must give the same tokens"
    other = ss.profile("then it crossed hwy 9, lifted near the old barn", 5, set())
    prof = ss.profile(text, 5, set())
    spans, states = view.token_states(text, prof, set(other.run_set), set(), "p")
    marked = [t for (t, _, _), s in zip(spans, states) if s == "p"]
    assert marked == ["crossed", "hwy", "9", "lifted", "near", "the", "old"], marked
    out = view.render(text, spans, states)
    assert html.unescape(re.sub(r"<[^>]+>", "", out)) == text, "the text must survive intact"
    assert "<b>" not in out, "text is escaped"


def nws_text_matches_on_repaired_times() -> None:
    """SPC's time for DAT clock errors; signs restored; cache-only fetches nothing."""
    import datetime as dt
    import tempfile
    import pandas as pd
    from tornado_dataset.dat import episode_table
    from tornado_dataset.text import iem, tiering
    hazards = pd.DataFrame({
        "hazard_uid": ["ok", "clock", "dateonly", "spc"],
        "hazard_source": ["dat", "dat", "dat", "spc"],
        "time_begin_utc": ["2020-04-12T20:00:00+00:00", "2020-04-13T02:00:00+00:00", None,
                           "2020-04-12T21:00:00+00:00"],
        "convective_day": ["2020-04-12", "2020-04-12", "2020-04-12", "2020-04-12"]})
    member = pd.DataFrame({"hazard_uid": ["ok", "clock", "dateonly", "spc"],
                           "spc_id": ["s1", "s2", "s3", "s4"],
                           "spc_link_method": ["spatial_temporal_join", "time_repaired",
                                               "date_only", "spc_record"]})
    tracks = pd.DataFrame({"spc_id": ["s1", "s2", "s3", "s4"],
                           "begin_utc": ["2020-04-12 20:00:00+00:00", "2020-04-14 01:00:00+00:00",
                                         "2020-04-12 22:30:00+00:00",
                                         "2020-04-12 21:00:00+00:00"]})
    t = episode_table.event_times(hazards, member, tracks).set_index("hazard_uid")
    assert t.time_source.to_dict() == {"ok": "dat", "clock": "spc_track",
                                       "dateonly": "spc_track", "spc": "spc"}
    assert t.at["clock", "convective_day"] == "2020-04-13", "a wrong date moves the day"
    assert t.at["dateonly", "begin_utc"].startswith("2020-04-12T22:30")
    assert t.at["ok", "begin_utc"] == "2020-04-12T20:00:00+00:00"
    assert iem.stated_point(42.79, 92.78) == (42.79, -92.78), "a lost minus sign"
    assert iem.stated_point(39.2, -39.2) is None and iem.stated_point(None, -90) is None
    with tempfile.TemporaryDirectory() as tmp:
        cache = Path(tmp)
        assert iem.fetch_product_text("X-PNS", cache_dir=cache, offline=True) is None
        (cache / "X-PNS.txt").write_text("cached", encoding="utf-8")
        assert iem.fetch_product_text("X-PNS", cache_dir=cache, offline=True) == "cached"
        assert iem.list_pns_products(dt.date(2020, 4, 13), cache_dir=cache, offline=True) is None
        assert iem.fetch_lsr_year(2020, cache_dir=cache, offline=True) is None
    links = pd.DataFrame({"textref_uid": ["p1", "p2", "l1"], "target_uid": ["ok", "spc", "ok"],
                          "link_relation": ["primary_survey_of", "primary_survey_of",
                                            "describes"]})
    refs = pd.DataFrame({"textref_uid": ["p1", "p2", "l1"],
                         "published_at": ["2020-04-14T18:00:00+00:00",
                                          "2020-04-13T18:00:00+00:00",
                                          "2020-04-12T20:05:00+00:00"]})
    episodes = pd.DataFrame({"hazard_uid": ["ok", "spc"], "episode_uid": ["e1", "e1"]})
    first = tiering.first_surveys(links, refs, episodes)
    assert first == {"e1": dt.datetime(2020, 4, 13, 18, tzinfo=dt.timezone.utc)}, \
        "an SPC hazard's survey counts for its episode"


def lsrs_go_to_one_hazard() -> None:
    """LSR time gap to begin-end; best match by distance, then time; its basis."""
    import datetime as dt
    from tornado_dataset.text import iem
    t = lambda h, m=0: dt.datetime(2020, 4, 12, h, m, tzinfo=dt.timezone.utc)
    assert iem.lsr_time_gap_min(t(20, 5), t(20), t(20, 30)) == 0
    assert iem.lsr_time_gap_min(t(19, 15), t(20), t(20, 30)) == 45
    assert iem.lsr_time_gap_min(t(21), t(20), t(20, 30)) == 30
    assert iem.lsr_time_gap_min(t(20, 10), t(20), None) == 10, "no end: the moment it began"
    far = lambda a, b: 20_000.0
    c = lambda uid, d, gap: {"uid": uid, "distance_m": d, "gap_min": gap}
    assert iem.assign_lsr([c("a", 900, 30)], far) == ("a", "sole")
    assert iem.assign_lsr([c("a", 300, 30), c("b", 8_000, 0)], far) == ("a", "clear"), \
        "a track 3x as far does not compete, however close in time"
    assert iem.assign_lsr([c("a", 2_000, 20), c("b", 4_000, 0)], far) == ("b", "time")
    assert iem.assign_lsr([c("a", 200, 0), c("b", 600, 0)],
                          lambda a, b: 300.0) == ("a", "touching")
    assert iem.assign_lsr([c("a", 2_000, 0), c("b", 3_000, 0)], far) == ("a", "unclear")
    assert iem.assign_lsr([c("a", 2_000, 15), c("b", 3_000, 5)], far) == ("b", "unclear"), \
        "unclear: the closest in time"


def each_spc_track_counts_once() -> None:
    """Rating, deaths, injuries: SPC's, each track on one hazard; DAT's beside them."""
    import pandas as pd
    from tornado_dataset.dat import episode_table as et
    # d1 holds t1 alone; d2 and d3 share t2 (d2 ranked first), d3 also links t3
    # (no one's closest); d4 has no SPC track; s1 is the SPC hazard of t4.
    member = pd.DataFrame({
        "hazard_uid": ["d1", "d2", "d3", "d4", "s1"],
        "hazard_source": ["dat", "dat", "dat", "dat", "spc"],
        "spc_id": ["t1", "t2", "t2", None, "t4"]})
    hazards = pd.DataFrame({"hazard_uid": ["d1", "d2", "d3", "d4"],
                            "efscale": ["EF2", "EF1", "EF3+", "UNKNOWN"],
                            "fatalities": [0, 2, 2, 1], "injuries": [5, 3, 3, None]})
    tracks = pd.DataFrame({"spc_id": ["t1", "t2", "t3", "t4"], "mag": [3, 1, 2, -9],
                           "fat": [1, 2, 0, 4], "inj": [5, 3, 1, 0]})
    links = pd.DataFrame({"spc_id": ["t1", "t2", "t2", "t3"], "hazard_uid": ["d1", "d2", "d3", "d3"],
                          "rank_for_event": [1, 1, 2, 1], "distance_m": [0.0, 10.0, 5.0, 50.0]})
    v = et.hazard_values(member, hazards, tracks, links).set_index("hazard_uid")
    assert v.spc_ids_counted.fillna("").to_dict() == {"d1": "t1", "d2": "t2", "d3": "t3",
                                                      "d4": "", "s1": "t4"}
    assert int(v.deaths.sum()) == int(tracks.fat.sum()) + 1, "every track once, plus DAT-only"
    assert v.values_source.to_dict() == {"d1": "spc", "d2": "spc", "d3": "spc", "d4": "dat",
                                         "s1": "spc"}
    assert v.values_compare.to_dict() == {"d1": "one_to_one", "d2": "shared_track",
                                          "d3": "shared_track", "d4": "dat_only",
                                          "s1": "spc_only"}
    assert v.values_held_by.get("d3") == "d2" and pd.isna(v.values_held_by.get("d2"))
    assert v.rating.to_dict() == {"d1": "EF3", "d2": "EF1", "d3": "EF2", "d4": "EFU",
                                  "s1": "EFU"}, "rating: the highest of held and closest"
    assert bool(v.rating_differs.get("d1")) and bool(v.deaths_differ.get("d1"))
    assert not bool(v.injuries_differ.get("d1"))
    assert pd.isna(v.deaths_differ.get("d2")), "a shared track is not compared"
    assert v.dat_rating.get("d3") == "EF3+" and pd.isna(v.dat_rating.get("s1"))
    # Without d3's own secondary track it holds nothing: a piece of d2's tornado.
    v = et.hazard_values(member, hazards, tracks[tracks.spc_id != "t3"],
                         links[links.spc_id != "t3"]).set_index("hazard_uid")
    assert v.values_source.get("d3") == "spc_piece" and pd.isna(v.deaths.get("d3"))
    assert v.rating.get("d3") == "EF1", "a piece takes its track's rating"
    # Several tracks on one DAT hazard: compared with their sum.
    v = et.hazard_values(member.iloc[[0, 1, 3, 4]], hazards,
                         tracks, links.assign(hazard_uid=["d1", "d2", "d2", "d2"])
                         ).set_index("hazard_uid")
    assert v.values_compare.get("d2") == "several_tracks" and v.spc_deaths.get("d2") == 2
    assert v.spc_injuries.get("d2") == 4 and bool(v.injuries_differ.get("d2"))


def merge_check_samples_by_rule() -> None:
    """Stage 12's rules as strata; the sample is drawn per stratum with weights."""
    import numpy as np
    import pandas as pd
    from tornado_dataset.dat import merge_check as mc
    assert mc.stratum("endpoint_gap") == "endpoint_gap"
    assert mc.stratum("event_id+date") == "event_id"
    assert mc.stratum("path_guid;spatial_link") == "polygon"
    assert mc.stratum("endpoint_gap;spatial_link") == "mixed"
    pop = pd.DataFrame({"hazard_uid": [f"h{i}" for i in range(12)],
                        "stratum": ["endpoint_gap"] * 8 + ["polygon"] * 4})
    a = mc.draw(pop, np.random.default_rng(0), {"endpoint_gap": 2, "polygon": 10, "mixed": 3})
    b = mc.draw(pop, np.random.default_rng(0), {"endpoint_gap": 2, "polygon": 10, "mixed": 3})
    assert a.equals(b), "same seed, same sample"
    assert a.stratum.value_counts().to_dict() == {"polygon": 4, "endpoint_gap": 2}
    assert a.groupby("stratum").weight.first().to_dict() == {"endpoint_gap": 4.0, "polygon": 1.0}
    assert list(a.case_id) == [f"M{k:03d}" for k in range(1, 7)]


def hand_checks_weigh_and_validate() -> None:
    """Hand checks: labels per stratum weighted back; sheets keep their labels."""
    import tempfile
    import pandas as pd
    from tornado_dataset import handcheck
    from tornado_dataset.text import link_check
    df = pd.DataFrame({"stratum": ["a", "a", "b", "b"], "weight": [10.0, 10.0, 1.0, 1.0],
                       "label": ["x", "y", "x", None]})
    lines = handcheck.label_table(df, ("x", "y"), ["a", "b"], {"a": 20, "b": 2})
    assert lines[2] == "| a (20) | 2/2 | 1 | 1 |" and lines[3] == "| b (2) | 1/2 | 1 | 0 |"
    assert lines[4] == "| **weighted to all** | 3/4 | 52% | 48% |", lines[4]
    assert handcheck.wilson_row("s", 0, 0) == "| s | 0 of 0 | n/a |"
    with tempfile.TemporaryDirectory() as tmp:
        sheet = Path(tmp) / "s.csv"
        pd.DataFrame({"case_id": ["A1", "A2"], "label": ["", " One_Tornado "]}).to_csv(sheet)
        assert handcheck.has_labels(sheet)
        assert handcheck.read_sheet(sheet).label.tolist()[1] == "one_tornado"
    # An LSR is the same report whether its time carries seconds or not.
    assert (link_check._key("2013-10-04T22:59:00+00:00", 42.3401, -96.77)
            == link_check._key("2013-10-04T22:59+00:00", 42.34, -96.7700))
    assert {"h1", "h9", "none", "cannot_tell"} <= set(link_check.LABELS)


def record_labels_become_names() -> None:
    """Labels cleaned and classed; checked against places; one preferred per hazard."""
    import pandas as pd
    from tornado_dataset.text import names as n
    cases = {"Gladeville EF-1 Tornado": "Gladeville", "Fultondale Tornado": "Fultondale",
             "Tornado #3: Burlington Tornado (Elmore County)": "Burlington (Elmore County)",
             "LANIER COUNTY TORNADO": "Lanier County", "HawthorneTornado": "Hawthorne",
             "TORNADO #1...THE MAYFLOWER/VILONIA/EL PASO TORNADO": "Mayflower/Vilonia/El Paso",
             "Biloxi, MS Tornado - Harrison County": "Biloxi, MS - Harrison County",
             "Garza5": "Garza", "240506 SW OKC": "SW Okc", "ADA TORNADO": "Ada"}
    for raw, want in cases.items():
        assert n.clean_name(raw) == want, (raw, n.clean_name(raw))
    for code in ("19Jul2018_Tor15", "04152011", "TORNADO 1", "Tornado #2", "EF0",
                 "NWS Damage Survey for the March 17th, 2021 Tornado Event", "Reference"):
        assert n.name_kind(n.clean_name(code)) == "code", code
    assert n.name_key("Bayou La Croix, MS") == "bayou la croix", "La is no state here"
    assert n.name_key("WestBrooklyn") == n.name_key("West Brooklyn")
    assert n.place_match("LaGrange (W Troup county)", {"lagrange"})
    assert n.place_match("NorthOaks", {"north oaks"}) and not n.place_match("Hill", {"hillsboro"})
    cands = n.candidates(
        pd.DataFrame({"hazard_uid": ["a", "b"], "dat_event_ids": ["Vilonia Tornado", "Tor2;Tor3"]}),
        pd.DataFrame({"hazard_uid": ["a"], "textref_uid": ["t1"],
                      "title": ["MAYFLOWER/VILONIA TORNADO"]}))
    out = n.annotate(cands, {"a": {"vilonia", "mayflower"}, "b": {"pilger"}})
    assert len(out) == 4 and out.is_preferred.sum() == 1
    pref = out[out.is_preferred].iloc[0]
    assert pref.hazard_uid == "a" and pref.source == "pns_section", \
        "both agree: the survey heading wins"
    assert not out[out.hazard_uid == "b"].is_preferred.any(), "codes are never preferred"
    # A name that matches no place is preferred only when another source agrees.
    out = n.annotate(n.candidates(pd.DataFrame({"hazard_uid": ["c"],
                                                "dat_event_ids": ["Hopper Road Tornado"]}),
                                  pd.DataFrame(columns=["hazard_uid", "textref_uid", "title"])),
                     {"c": {"elsewhere"}})
    assert not out.is_preferred.any()


def official_texts_are_counted_per_hazard() -> None:
    """Texts per hazard and kind; census divisions are the Census Bureau's."""
    import tempfile
    import pandas as pd
    from tornado_dataset import config
    from tornado_dataset.geo.gazetteer import census_division
    from tornado_dataset.text import official
    assert census_division("ok") == "West South Central" and census_division("PR") == "territory"
    saved = config.PROCESSED_DIR
    with tempfile.TemporaryDirectory() as tmp:
        config.PROCESSED_DIR = Path(tmp)
        try:
            assert official.counts("t") is None, "nothing on disk: no table"
            pd.DataFrame({"textref_uid": ["p", "l1", "l2", "l1"], "target_uid": ["h1", "h1", "h1", "h2"],
                          "link_relation": ["primary_survey_of", "describes", "describes",
                                            "describes"],
                          "is_best_match": [True, False, True, True]}).to_csv(
                Path(tmp) / "textlinks_nws_t.csv")
            pd.DataFrame({"textref_uid": ["p", "l1", "l2"],
                          "lsr_source": [None, "NWS Storm Survey", "TRAINED SPOTTER"]}).to_csv(
                Path(tmp) / "textrefs_nws_t.csv")
            pd.DataFrame({"textref_uid": ["n", "c", "e"], "target_uid": ["h2", "h1", "ep"],
                          "link_level": ["hazard", "hazard", "episode"],
                          "link_relation": ["narrative_of", "comment_of", "narrative_of"]}).to_csv(
                Path(tmp) / "textlinks_records_t.csv")
            table = official.counts("t")
        finally:
            config.PROCESSED_DIR = saved
    assert list(table.columns) == list(official.KINDS)
    assert table.loc["h1"].tolist() == [1, 0, 1, 0, 1], table.loc["h1"].tolist()
    assert table.loc["h2"].tolist() == [0, 1, 0, 1, 0], "an LSR counts for its best match"
    assert "ep" not in table.index, "episode-level narratives are not a hazard's"


def map_coordinates_match_leaflet() -> None:
    """Web Mercator world pixels as Leaflet's map.project computes them."""
    from tornado_dataset.geo import pixels
    assert pixels.mercator_world(-94, 38, 0) == (61, 99)
    assert pixels.mercator_world(0, 0, 1) == (256, 256), "the origin is the map centre"
    flat = pixels.ring_to_mercator([(-94, 38), (-94, 38), (-93, 38)])
    assert len(flat) == 4, "coincident vertices are dropped"


def accents_do_not_make_duplicates() -> None:
    """Bodies differing only in an accented letter are not verbatim duplicates."""
    import pandas as pd
    from tornado_dataset.text import lexisnexis as ln
    df = ln.add_duplicate_flags(pd.DataFrame({"body": [
        "Tornado hits Beyoncé's hometown.", "Tornado hits Beyonce's hometown.",
        "TORNADO hits   Beyoncé's hometown!", ""]}))
    assert df.is_duplicate.tolist() == [False, False, True, False], df.is_duplicate.tolist()
    assert df.dup_group.tolist()[:3] == [0, 1, 0]


def wind_features_are_not_tornadoes() -> None:
    """Only an explicit non-tornado rating keeps a DAT feature out; unrated ones stay."""
    from tornado_dataset.dat import hazards as hz
    assert not hz.is_tornado_rating("TSTM/Wind") and not hz.is_tornado_rating(" tstm/wind ")
    for rating in ("EF1", "EFU", "UNKNOWN", "N/A", None, "Tropical"):
        assert hz.is_tornado_rating(rating), rating
    kept, out = hz.split_by_rating([{"properties": {"efscale": "EF0"}},
                                    {"properties": {"efscale": "TSTM/Wind"}}])
    assert len(kept) == len(out) == 1


def unclaimed_polygons_become_hazards() -> None:
    """Touching polygons of one tornado form a hazard; a linked one, or one hours later, does not."""
    import datetime as dt
    from shapely.geometry import box
    from tornado_dataset.dat import hazards as hz

    def polygon(oid, x, when, ef="EF1"):          # shaped as link.prepare leaves it
        g = box(x, 0, x + 1000, 1000)
        return {"objectid": oid, "globalid": f"G{oid}", "geom": g, "proj": g,
                "date": dt.datetime.fromisoformat(when).date(),
                "properties": {"stormdate": when, "efscale": ef,
                                             "comments": f"survey {oid}"}}
    ps = [polygon(1, 0, "2020-04-12T20:00:00+00:00"),            # nested contours …
          polygon(2, 500, "2020-04-12T20:30:00+00:00", "EF2"),   # … of one tornado
          polygon(3, 1100, "2020-04-12T23:30:00+00:00"),         # 100 m on, 3 h later
          polygon(4, 50_000, "2020-04-13T00:00:00+00:00"),       # date only, far away
          polygon(5, 1050, "2020-04-12T20:10:00+00:00")]         # linked to a line
    built, stats = hz.build_polygon_hazards(ps, [{"polygon_oid": 5}])
    groups = sorted(h["polygon_objectids"] for h in built)
    assert groups == ["1;2", "3", "4"] or groups == ["2;1", "3", "4"], groups
    first = next(h for h in built if h["n_polygons"] == 2)
    assert first["efscale"] == "EF2" and first["geometry_source"] == "polygon"
    assert first["time_begin_utc"].startswith("2020-04-12T20:00")
    alone = next(h for h in built if h["polygon_objectids"] == "4")
    assert alone["time_begin_utc"] is None and alone["convective_day"] == "2020-04-13"
    assert stats["polygon_hazards_date_only"] == 1


def date_only_hazards_match_by_date() -> None:
    """A hazard with a date but no time matches a record nearby within a day, by date."""
    import datetime as dt
    import pandas as pd
    from shapely.geometry import LineString, box
    from tornado_dataset.dat import storm_events
    targets = pd.DataFrame({"geom": [box(0, 0, 1000, 1000), box(0, 0, 1000, 1000)],
                            "t0": [pd.NaT, pd.Timestamp("2020-04-12T20:00", tz="UTC")],
                            "t1": [pd.NaT, pd.Timestamp("2020-04-12T20:10", tz="UTC")],
                            "date": [dt.date(2020, 4, 12), dt.date(2020, 4, 12)]})
    near = LineString([(500, 500), (3000, 500)])
    begin = pd.Series(pd.to_datetime(["2020-04-13T02:00", "2020-04-15T02:00"], utc=True))
    pairs = storm_events.match_pairs(begin, begin, [near, near], targets)
    got = {(r.row, r.hz, bool(r.by_date)) for r in pairs.itertuples()}
    assert got == {(0, 0, True)}, got        # timed hazard: 6 h apart; second record: 3 days


def watch_records_and_texts_parse() -> None:
    """County records place a tornado by its own county's times; texts give relations."""
    import pandas as pd
    from tornado_dataset.dat import spc_watches as sw
    csv = ("wfo,utc_issue,utc_expire,utc_prodissue,utc_init_expire,phenomena,gtype,"
           "significance,eventid,status,ugc,vtec_year\n"
           "HUN,2011-04-27 13:10,2011-04-27 18:45,2011-04-27 13:08,201104271900,TO,C,A,"
           "230,CAN,ALC089,2011\n"
           "HUN,2011-04-27 13:10,2011-04-27 15:00,2011-04-27 13:08,201104271900,TO,C,A,"
           "230,CAN,ALC083,2011\n"
           "MOB,2011-04-27 13:10,2011-04-27 18:45,2011-04-27 13:08,201104271900,TO,Z,A,"
           "230,CAN,GMZ650,2011\n")
    rec = sw.parse_county_records(csv)
    assert len(rec) == 2 and set(rec.type) == {"TOR"} and rec.num.iloc[0] == 230
    tracks = pd.DataFrame({"spc_id": ["a", "b", "c"], "st": ["AL", "AL", "AL"],
                           "f1": [89, 83, 0],
                           "begin_utc": ["2011-04-27T16:00Z"] * 3})
    ugc = sw.tornado_ugc(tracks)
    assert ugc[:2].tolist() == ["ALC089", "ALC083"] and pd.isna(ugc[2]), ugc.tolist()
    hits = sw.county_hits(tracks, rec)
    assert hits.spc_id.tolist() == ["a"], "county ALC083 was cleared at 15:00"
    text = ("\x01\n265\nWWUS20 KWNS 271310\nSEL0\nURGENT\nTORNADO WATCH NUMBER 231\n"
            "THIS TORNADO WATCH REPLACES TORNADO WATCH NUMBER 225. WATCH NUMBER 225 WILL "
            "NOT BE IN EFFECT AFTER 900 AM CDT.\nOTHER WATCH INFORMATION...CONTINUE..."
            "WW 226...WW 227...\n\x03\x01\n300\nWWUS20 KWNS 271330\nSEL8\n"
            "SEVERE THUNDERSTORM WATCH NUMBER 38\nOTHER WATCH INFORMATION...THIS SEVERE "
            "THUNDERSTORM WATCH REPLACES SEVERE THUNDERSTORM WATCH NUMBER 36...TORNADO WATCH "
            "NUMBER 37. WATCH NUMBER 36 37 WILL NOT BE IN EFFECT AFTER 650 PM CDT.\n"
            "\x03\x01\n808\nWWUS20 KWNS 271400\nSEL5\n"
            "The NWS Storm Prediction Center has cancelled Severe Thunderstorm Watch 228\n\x03")
    t = sw.parse_watch_texts(text)
    assert len(t) == 3
    assert t.replaces[1] == [36, 37] and t.not_in_effect[1] == [36, 37], t.loc[1].to_dict()
    assert t.num[0] == 231 and t.type[0] == "TOR" and t.replaces[0] == [225]
    assert t.not_in_effect[0] == [225] and t.continues[0] == [226, 227]
    assert t.cancellation[2] and t.num[2] == 228 and t.type[2] == "SVR"
    no_soh = text.replace("\x01", "").replace("\x03", "")
    assert len(sw.split_products(no_soh)) == 3, "header split without control characters"


def watch_systems_follow_the_three_rules() -> None:
    """Concurrent county links; downstream successors link, upstream ones are held for review."""
    import pandas as pd
    from tornado_dataset.dat import spc_watches as sw
    T = lambda s: pd.Timestamp(s, tz="UTC")
    # Watch 1 over county A then B (moving east); watch 2 takes over east of B;
    # watch 3 starts west of A (upstream) right after; watch 4 shares county B with 1.
    rec = pd.DataFrame({
        "year": [2011] * 6, "num": [1, 1, 2, 3, 4, 5], "type": ["TOR"] * 6,
        "ugc": ["XXC001", "XXC002", "XXC003", "XXC000", "XXC002", "XXC009"],
        "wfo": ["AAA"] * 6, "status": ["EXP"] * 6,
        "start": [T("2011-04-27 12:00"), T("2011-04-27 12:00"), T("2011-04-27 17:30"),
                  T("2011-04-27 17:30"), T("2011-04-27 14:00"), T("2011-04-28 12:00")],
        "end": [T("2011-04-27 15:00"), T("2011-04-27 18:00"), T("2011-04-27 22:00"),
                T("2011-04-27 22:00"), T("2011-04-27 16:00"), T("2011-04-28 15:00")]})
    poly = pd.DataFrame({"year": [2011] * 5, "num": [1, 2, 3, 4, 5], "type": ["TOR"] * 5,
                         "issue": [T("2011-04-27 12:00")] * 4 + [T("2011-04-28 12:00")],
                         "expire": [T("2011-04-28 00:00")] * 4 + [T("2011-04-28 18:00")],
                         "is_pds": [0] * 5, "mv_drct": [270.0] * 5, "mv_sknt": [40.0] * 5,
                         "geometry": [None] * 5})
    texts = sw.parse_watch_texts("")
    texts["year"] = 2011
    from shapely.geometry import box
    xs = [-40e3, 0, 40e3, 80e3, 3000e3]      # 40 km squares: neighbours touch
    geo = pd.DataFrame({"ugc": ["XXC000", "XXC001", "XXC002", "XXC003", "XXC009"],
                        "geometry": [box(x - 20e3, -20e3, x + 20e3, 20e3) for x in xs],
                        "x": xs, "y": [0.0] * 5, "reach": [20e3 * 2 ** .5] * 5})
    hfo = rec.iloc[[0]].assign(ugc="HIC007", start=T("2011-12-19 10:00"), end=T("2011-12-19 18:00"))
    typo = rec.iloc[[0]].assign(ugc="XXC001", start=T("2011-08-01 10:00"), end=T("2011-08-01 12:00"))
    cleaned, notes = sw.clean_county_records(pd.concat([rec, hfo, typo], ignore_index=True), poly)
    assert len(cleaned) == len(rec) and notes["dropped_outside_spc_area"] == 1 \
        and notes["dropped_after_expiry"] == 1, notes
    w, c = sw.build_watches(cleaned, poly, texts)
    l1 = sw.concurrent_links(c)
    assert {tuple(sorted(x)) for x in zip(l1.a, l1.b)} == {("2011_0001", "2011_0004")}
    # "Replaces watch 765" on 1 January means last year's 765, not this year's.
    ny = pd.DataFrame({"wid": ["2010_0765", "2011_0001", "2011_0765"],
                       "first_start": [T("2010-12-31 20:00"), T("2011-01-01 02:00"), T("2011-08-01 12:00")],
                       "last_end": [T("2011-01-01 03:00"), T("2011-01-01 09:00"), T("2011-08-01 18:00")],
                       "replaces": ["", "2011_0765", ""]})
    l2 = sw.explicit_links(ny)
    assert list(zip(l2.a, l2.b)) == [("2010_0765", "2011_0001")], l2.to_dict("records")
    fp = sw.Footprints(w, c, geo)
    cand = sw.succession_candidates(w, fp)
    one_two = cand[(cand.a == "2011_0001") & (cand.b == "2011_0002")]
    assert one_two.edge_m.iloc[0] == 0.0, "touching counties are 0 km apart"
    l3, rej = sw.inferred_links(cand, motion_slack_m=50e3)
    pairs3 = set(zip(l3.a, l3.b))
    assert ("2011_0001", "2011_0002") in pairs3, cand.to_dict("records")
    assert set(zip(rej.a, rej.b)) >= {("2011_0001", "2011_0003")}, "upstream must be held"
    # The pruned search must return the exact minimum distance.
    import numpy as np
    import shapely
    rng = np.random.default_rng(0)
    ga = np.array([box(x, y, x + 5e3, y + 5e3) for x, y in rng.uniform(0, 3e5, (30, 2))])
    gb = np.array([box(x, y, x + 5e3, y + 5e3) for x, y in rng.uniform(4e5, 7e5, (30, 2))])
    ca = np.array([[g.centroid.x, g.centroid.y] for g in ga])
    cb = np.array([[g.centroid.x, g.centroid.y] for g in gb])
    lower = np.hypot(*(ca[:, None, :] - cb[None, :, :]).transpose(2, 0, 1)) - 2 * 2.5e3 * 2 ** .5
    exact = shapely.distance(ga[:, None], gb[None, :]).min()
    assert abs(sw._min_distance(ga, gb, lower, chunk=8) - exact) < 1e-6
    w["system_id"] = sw.systems(w, pd.concat([l1, l3]))
    sid = dict(zip(w.wid, w.system_id))
    assert sid["2011_0001"] == sid["2011_0002"] == sid["2011_0004"] != sid["2011_0005"]
    # Watch 2 begins while watch 1 still runs next door: a side-by-side link, not
    # a hand-over; watch 4 had ended before watch 2 began, so that one is a hand-over.
    seq = set(zip(*[sw.sequence_links(pd.concat([l1, l3]))[c] for c in ("a", "b")]))
    assert ("2011_0001", "2011_0002") not in seq and ("2011_0004", "2011_0002") in seq, seq
    tracks = pd.DataFrame({"spc_id": ["t1", "t2"], "yr": [2011, 2011], "mag": [1, 2],
                           "st": ["XX", "XX"], "f1": [2, 9], "slat": [0, 0], "slon": [0, 0],
                           "begin_utc": ["2011-04-27T14:30Z", "2011-04-28T09:00Z"]})
    a = sw.assign_tornadoes(tracks, c, poly, sid)
    assert a.system_id[0] == sid["2011_0001"] and a.n_systems[0] == 1, a.to_dict("records")
    assert a.method[1] == "none", "t2 starts before its county's watch"


def watch_scores_see_merging_across_offices() -> None:
    """Merging two watch systems costs precision; the cross-office part isolates it."""
    import pandas as pd
    from tornado_dataset.dat import episodes
    system = pd.Series(["s1", "s1", "s2", "s2", None])
    wfo = pd.Series(["OUN", "TSA", "OUN", "TSA", "OUN"])
    exact = episodes.score_watch(pd.Series([0, 0, 1, 1, 2]), system, wfo)
    assert exact["recall"] == exact["precision"] == exact["f1"] == 1.0, exact
    merged = episodes.score_watch(pd.Series([0, 0, 0, 0, 0]), system, wfo)
    assert merged["recall"] == 1.0 and abs(merged["precision"] - 2 / 6) < 1e-9, merged
    # Grouped cross-office pairs: (1,2) (1,4) (2,3) (3,4) — two within a system.
    assert abs(merged["cross_office_precision"] - 0.5) < 1e-9, merged
    assert merged["scored"] == 4, "the unwatched tornado is left out"
    split = episodes.score_watch(pd.Series([0, 1, 2, 3, 4]), system, wfo)
    assert split["recall"] == 0.0 and split["systems_split"] == 1.0


for name, fn in [
    ("evidence windows reach late mentions", evidence_windows_reach_late_mentions),
    ("paywall stub is a failure, not an article", paywall_stub_is_a_failure_not_an_article),
    ("uncached GDELT query is a third state", uncached_gdelt_query_is_a_third_state),
    ("url normalisation keeps the article id", url_normalisation_keeps_the_article_id),
    ("story id separates recurring headlines", story_id_separates_recurring_headlines),
    ("components are transitive", components_are_transitive),
    ("soft 404 to the front page is caught", soft_404_to_the_front_page_is_caught),
    ("english check separates prose from spanish", english_check_separates_prose_from_spanish),
    ("unparseable answer is not a judgement", unparseable_answer_is_not_a_judgement),
    ("protect rule is enforced", protect_rule_is_enforced),
    ("dedup groups collapse syndication", dedup_groups_collapse_syndication),
    ("title similarity separates stories", title_similarity_separates_stories),
    ("body key is content-derived", body_key_is_content_derived),
    ("kappa corrects for rare flags", kappa_corrects_for_rare_flags),
    ("full-text bodies keep both labels apart", fulltext_bodies_keep_both_labels_apart),
    ("cross-corpus reads either edge direction", cross_corpus_reads_either_edge_direction),
    ("archive re-fetch skips settled, retries transient",
     archive_refetch_skips_settled_and_retries_transient),
    ("storm events times are standard time", storm_events_times_are_standard_time),
    ("mistyped end dates are repaired", mistyped_end_dates_are_repaired),
    ("space-time links across the day boundary", space_time_links_across_the_day_boundary),
    ("county segments chain and link offices",
     county_segments_chain_into_tornadoes_and_link_offices),
    ("spc records are CST and whole tracks", spc_records_are_cst_and_whole_tracks),
    ("DAT clock errors are repaired on the hour", dat_clock_errors_are_repaired_on_the_hour),
    ("the same footprint links a free SPC track", same_footprint_links_a_free_spc_track),
    ("hazard times take SPC's or repaired ends", hazard_times_take_spc_or_repaired_ends),
    ("DAT reference extends through SPC", dat_reference_extends_through_spc),
    ("spc episodes carry to DAT hazards", spc_episodes_carry_to_dat_hazards),
    ("episode counts cover all SPC tornadoes", episode_counts_cover_all_spc_tornadoes),
    ("every SPC episode is published with its hazards",
     every_spc_episode_is_published_with_its_hazards),
    ("populations go to the nearest namesake", populations_go_to_the_nearest_namesake),
    ("place and county names fold", place_and_county_names_fold),
    ("counties need a share, offices an order", counties_need_a_share_and_offices_an_order),
    ("record texts link once and count as oracle", record_texts_link_once_and_count_as_oracle),
    ("same-source links need specific wording", same_source_links_need_specific_wording),
    ("sample page marks what was counted", sample_page_marks_what_was_counted),
    ("LSRs go to one hazard", lsrs_go_to_one_hazard),
    ("each SPC track counts once", each_spc_track_counts_once),
    ("merge check samples by rule", merge_check_samples_by_rule),
    ("hand checks weigh and validate", hand_checks_weigh_and_validate),
    ("record labels become names", record_labels_become_names),
    ("official texts are counted per hazard", official_texts_are_counted_per_hazard),
    ("map coordinates match Leaflet", map_coordinates_match_leaflet),
    ("NWS text matches on repaired times", nws_text_matches_on_repaired_times),
    ("accents do not make duplicates", accents_do_not_make_duplicates),
    ("wind features are not tornadoes", wind_features_are_not_tornadoes),
    ("unclaimed polygons become hazards", unclaimed_polygons_become_hazards),
    ("date-only hazards match by date", date_only_hazards_match_by_date),
    ("watch records and texts parse", watch_records_and_texts_parse),
    ("watch systems follow the three rules", watch_systems_follow_the_three_rules),
    ("watch scores see merging across offices", watch_scores_see_merging_across_offices),
]:
    check(name, fn)

# ── location reference recognition (stages 60–69) ───────────────────────────
def locref_nfc_offsets_round_trip() -> None:
    from tornado_dataset.locref.text import normalise
    raw = "Cafe\u0301 in Mu\u0308nchen and Joplin"
    norm, m = normalise(raw)
    assert norm == "Café in München and Joplin" and not m.identity
    a = raw.index("Mu\u0308nchen"); b = a + len("Mu\u0308nchen")
    s, e = m.to_norm(a, b)
    assert norm[s:e] == "München", norm[s:e]
    assert raw[slice(*m.to_orig(s, e))] == "Mu\u0308nchen"
    j = raw.index("Joplin")
    assert norm[slice(*m.to_norm(j, j + 6))] == "Joplin"


def locref_gold_repair_is_unique_or_dropped() -> None:
    from tornado_dataset.locref import datasets as ds
    st = ds.IngestStats("t")
    rec = ds.article("t", "1", "xx Pandi, Bulacan and Pandi", [
        {"start": 4, "end": 9, "text": "Pandi"},          # off by one → repaired to 3
        {"start": 9, "end": 16, "text": "Bulacan"},       # off by one the other way
        {"start": 50, "end": 55, "text": "Nowhere"}], st)
    assert [(g["start"], g["text"]) for g in rec["gold"]] == [(3, "Pandi"), (10, "Bulacan")]
    assert st.repaired == 2 and st.dropped == 1 and not ds.verify(rec)


def locref_fgloctweet_reader_handles_bioes_and_duplicates() -> None:
    import tempfile
    from tornado_dataset.locref import datasets as ds
    rows = ["Filipi\tNNP\t0\t0\t0\tB_LOCATION", "Dr\tNNP\t0\t1\t0\tE_LOCATION",
            ",\t,\t0\t0\t0\tO", "Geelong\tNNP\t1\t0\tS_LOCATION",      # 5 fields
            "Fair\tNNP\t0\t0\t0\tB_LOCATION", "Isle\tNNP\t0\t0\t0\tB_LOCATION",  # B after B
            "Park\tNNP\t0\t0\t0\tE_LOCATION", "url\tNN\t0\t0\t0\tO", "",
            "user\tNN\t0\t0\t0\tO", "url\tNN\t0\t0\t0\tO", "",
            "user\tNN\t0\t0\t0\tO", "url\tNN\t0\t0\t0\tO", "",               # duplicate
            "Petr?\x83??polis\tNNP\t1\t0\t0\tS_LOCATION", ""]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "f.txt"
        path.write_bytes("\r\n".join(rows).encode("latin-1"))
        recs, st = ds.read_fgloctweet(path)
    assert [r["doc_id"] for r in recs] == ["fgloctweet:00000", "fgloctweet:00001", "fgloctweet:00003"]
    assert recs[0]["text"] == "Filipi Dr , Geelong Fair Isle Park url"
    assert [g["text"] for g in recs[0]["gold"]] == ["Filipi Dr", "Geelong", "Fair", "Isle Park"]
    assert all(g["level"] == "reference" for g in recs[0]["gold"])
    assert [g["text"] for g in recs[2]["gold"]] == ["Petr?\x83??polis"]
    notes = st.dropped_examples[-1]["format"]
    assert notes["bioes_repairs"] == 1 and notes["duplicates_dropped"] == 1
    assert notes["rows_not_6_fields"] == 1 and notes["tweets_with_damaged_bytes"] == 1
    assert not any(ds.verify(r) for r in recs)


def locref_units_view_follows_fgloctweet_definition() -> None:
    from tornado_dataset.locref import datasets as ds
    from tornado_dataset.locref.pipeline import references, scored_spans, view
    from tornado_dataset.locref.vote import Decision
    t = ("Crash at Red River Rd and Balsam St , 16 km ESE of Shimoda , near Albany , "
         "southbound I-91 , along East Coast")
    def at(s_, kind, cat=None):
        i = t.index(s_)
        return Decision(kind, i, i + len(s_), s_, True, category=cat)
    decs = [at("Red River Rd and Balsam St", "description", "intersection"),
            at("Red River Rd", "toponym"), at("Balsam St", "toponym"),
            at("16 km ESE of Shimoda", "description", "offset"), at("Shimoda", "toponym"),
            at("near Albany", "description", "proximity"),          # no nested toponym accepted
            at("southbound I-91", "description", "path"), at("I-91", "toponym"),
            at("along East Coast", "description", "path"), at("East Coast", "toponym")]
    for k, d in enumerate(decs):
        d.id = f"r{k}"
    refs = references(decs)
    sc = ds.SCORING["fgloctweet"]
    got = [t[a:b] for a, b in scored_spans(refs, sc, t)]
    assert got == ["Red River Rd", "Balsam St", "16 km ESE of Shimoda", "near Albany",
                   "southbound I-91", "East Coast"], got
    outer = [t[a:b] for a, b in view(refs, "outermost")]
    assert outer == ["Red River Rd and Balsam St", "16 km ESE of Shimoda", "near Albany",
                     "southbound I-91", "along East Coast"], outer
    assert ds.members_for("fgloctweet", ["stanza", "nlore"]) == ["stanza"]
    assert ds.members_for("harvey2017", ["stanza", "nlore"]) == ["stanza", "nlore"]


def locref_member_package_runs_on_python_37() -> None:
    """The member contract also runs inside the GazPNE2 image (Python 3.7): no 3.8+ syntax, no
    builtin generics evaluated at run time (dict[...] outside annotations), no zip(strict=)."""
    import ast
    pkg = REPO / "src" / "tornado_dataset" / "locref" / "members"
    for f in sorted(pkg.glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"), feature_version=(3, 7))
        future = any(isinstance(n, ast.ImportFrom) and n.module == "__future__"
                     and any(a.name == "annotations" for a in n.names) for n in tree.body)
        annotated = set()
        for n in ast.walk(tree):
            for a in ([n.annotation] if isinstance(n, (ast.arg, ast.AnnAssign)) and n.annotation else []) + \
                     ([n.returns] if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.returns else []):
                annotated.update(id(x) for x in ast.walk(a))
        for n in ast.walk(tree):
            if (isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name)
                    and n.value.id in ("dict", "list", "tuple", "set", "type")
                    and not (future and id(n) in annotated)):
                raise AssertionError(f"{f.name}:{n.lineno}: {n.value.id}[...] needs Python 3.9")
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "zip"
                    and any(k.arg == "strict" for k in n.keywords)):
                raise AssertionError(f"{f.name}:{n.lineno}: zip(strict=) needs Python 3.10")


def locref_member_commands_parse_in_the_member_cli() -> None:
    """Every configured member's command, as the runner builds it, parses in the member CLI with
    the right labels and files (a trailing --labels once swallowed the file names)."""
    from tornado_dataset.locref import runner, settings as ls
    from tornado_dataset.locref.members.cli import parser
    s = ls.load(None)
    i, o = Path("/x/in/a.jsonl"), Path("/x/out/a.jsonl")
    checked = 0
    for m in s.member_names():
        cfg = s.get(f"members.{m}")
        if cfg["runner"] not in ("docker", "local"):
            continue
        for run_as in ("docker", "local"):
            s2 = s.with_overrides({f"members.{m}.runner": run_as})
            cmd = runner.command_for(s2, m, i, o, gpu=False)
            argv = cmd[cmd.index(cfg["image"]) + 1:] if run_as == "docker" else cmd[3:]
            try:
                a = parser().parse_args(argv)
            except SystemExit:                # argparse exits instead of raising
                raise AssertionError(f"{m} ({run_as}): the member CLI rejects {argv}") from None
            assert a.labels == list(cfg["labels"]), (m, run_as, a.labels)
            assert a.input.endswith("a.jsonl") and a.output.endswith("a.jsonl"), (m, run_as, a)
            assert a.model == (cfg.get("model") or ""), (m, run_as, a.model)
            checked += 1
    assert checked >= 6, checked


def locref_member_errors_fail_the_run() -> None:
    """Texts a member fails on internally (GazPNE2 swallows its exceptions) fail the run and
    leave no output; a member configured with gpu = false gets no GPU."""
    import tempfile
    from tornado_dataset.locref import runner, settings as ls
    from tornado_dataset.locref.members.protocol import run
    def tag(docs):
        tag.errors.append({"doc_id": docs[0]["doc_id"], "error": "cuDNN error"})
        return [[] for _ in docs]
    tag.errors = []
    with tempfile.TemporaryDirectory() as tmp:
        inp, out = Path(tmp) / "in.jsonl", Path(tmp) / "out.jsonl"
        inp.write_text('{"doc_id": "d1", "text": "Flooding in Houston"}\n', encoding="utf-8")
        try:
            run("m", "", ["LOC"], inp, out, tag, {}, "cpu")
            raise AssertionError("a member error did not fail the run")
        except RuntimeError as exc:
            assert "1 texts failed" in str(exc), exc
        assert not out.exists() and not Path(str(out) + ".tmp").exists()
        tag.errors = []
        meta = run("m", "", ["LOC"], inp, out, tag, {}, "cpu", max_errors=1)
        assert meta["member_errors"] == 1 and out.exists()
    s = ls.load(None)
    cmd = runner.command_for(s, "gazpne2", Path("/a/i.jsonl"), Path("/a/o.jsonl"),
                             gpu=True and bool(s.get("members.gazpne2.gpu", True)))
    assert "--gpus" not in cmd, cmd


def locref_member_spans_repair_only_normalised_forms() -> None:
    """Offsets are authoritative: normalised member strings (GazPNE2) are repaired, shifted
    offsets are dropped (cases from the Harvey2017 smoke run, 1 Dec 2026)."""
    from tornado_dataset.locref.members.protocol import checked
    t = "at St. John's School near 23rd St , #Harvey2017 SH73 westbound, 5041 S Main"
    cases = [("John's School", "John School"), ("23rd St", "23 rd St"),
             ("Harvey2017", "Harvey 2017"), ("SH73 westbound", "SH 73 westbound")]
    spans = [{"start": t.index(o), "end": t.index(o) + len(o), "text": m} for o, m in cases]
    i = t.index("5041 S")
    spans.append({"start": i - 1, "end": i + 5, "text": "5041 S"})          # shifted by one
    spans.append({"start": t.index("Main"), "end": t.index("Main") + 4, "text": "Maine"})
    st = {}
    out = checked(t, spans, st, [], [])
    assert [o["text"] for o in out] == [o for o, _ in cases], out
    assert st == {"normalised_repaired": 4, "dropped_mismatch": 2}, st


def locref_client_refuses_names_without_our_prefix() -> None:
    """On a shared server our client only talks to a model served as locref-* (vllm.sh)."""
    from tornado_dataset.locref.llm import Client, LLMError
    try:
        Client("Qwen3.8-27B", api_base="http://127.0.0.1:9/v1").check_model()
        raise AssertionError("a model name without the locref- prefix was accepted")
    except LLMError as exc:
        assert "must start with" in str(exc), exc


def locref_token_logprobs_skip_the_end_of_turn_token() -> None:
    """vLLM 0.34 reports <|im_end|> among the log-probabilities but not in the text (probe of
    2 Dec 2026): the answer's tokens are kept; tokens that do not reproduce the text are not."""
    from tornado_dataset.locref.llm import _tokens
    text = '{"text": "Houston"}'
    pieces = ['{"', 'text', '":', ' "', 'Houston', '"}']
    lp = {"content": [{"token": x, "bytes": list(x.encode()), "logprob": -0.1} for x in pieces]
          + [{"token": "<|im_end|>", "bytes": list(b"<|im_end|>"), "logprob": 0.0}]}
    got = _tokens(lp, text)
    assert [n for n, _ in got] == [len(x.encode()) for x in pieces], got
    lp["content"][4] = {"token": "Housten", "bytes": list(b"Housten"), "logprob": -0.1}
    assert _tokens(lp, text) == []                       # different bytes: nothing is placed


def locref_per_model_template_options_and_whitespace_key() -> None:
    """D4 screen, 2 Dec 2026: Ministral (Mistral tokenizer mode) gets no chat-template options,
    the others reasoning off; the JSON-whitespace setting is part of every schema answer's key."""
    from tornado_dataset.locref import llm, settings
    s = settings.load()
    assert llm.from_settings(s, "locref-ministral-3-14b", None).chat_template_kwargs == {}
    assert llm.from_settings(s, "locref-gemma-4-31b", None).chat_template_kwargs == {"enable_thinking": False}
    assert llm.from_settings(s, "locref-gemma-4-31b", None).decoding == "json_whitespace=any;structured_backend=xgrammar"
    k = llm._key("m", "s", "p", 0.0, {"a": 1}, "")
    assert k == llm._key("m", "s", "p", 0.0, {"a": 1}, "", "")       # older caches stay readable
    assert k != llm._key("m", "s", "p", 0.0, {"a": 1}, "", "json_whitespace=none")


def locref_gazpne2_offsets_map_back_from_its_ascii_text() -> None:
    """GazPNE2 counts offsets in the NFKD-ASCII form of the text (core.py extract_sim): after a
    dropped “ or — they are shifted. The adapter maps them back; accents compare as equal."""
    import unicodedata
    from tornado_dataset.locref.members.adapters import gazpne2_index_map
    from tornado_dataset.locref.members.protocol import checked
    text = "“Flooding” hit the city’s ﬁre station — Compiègne"
    gz = unicodedata.normalize("NFKD", text.replace("\u2019", "'")).encode("ascii", "ignore").decode()
    back = gazpne2_index_map(text)
    assert len(back) == len(gz)
    a = gz.index("Compiegne")
    span = {"start": back[a], "end": back[a + len("Compiegne") - 1] + 1, "text": "Compiegne"}
    st = {}
    out = checked(text, [span], st)
    assert [o["text"] for o in out] == ["Compiègne"] and st == {"normalised_repaired": 1}, (out, st)
    assert text[back[gz.index("station")]:].startswith("station")


def locref_gazpne2_halves_only_pieces_that_are_too_long() -> None:
    """A piece BERTweet cannot take is halved until it fits, with exact offsets; other pieces are
    not cut, and any other failure is still an error."""
    import contextlib, io, os, sys, tempfile
    from pathlib import Path
    from tornado_dataset.locref.members.adapters import gazpne2_member
    fake = """
class GazPNE2:
    def extract_location(self, texts, **kw):
        out = {}
        for i, t in enumerate(texts):
            if len(t.split()) > 6 or "BROKEN" in t:
                print("other" if "BROKEN" in t else "index out of range: 130"); print("exception occurs"); out[i] = []
            else:
                out[i] = [{"LOC": w, "offset": (t.index(w), t.index(w) + len(w) - 1)} for w in ("Joplin", "Moore") if w in t]
        return out
"""
    saved = os.environ.get("GAZPNE2_HOME"), list(sys.path), sys.modules.pop("main", None), os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "main.py").write_text(fake)
        os.environ["GAZPNE2_HOME"] = tmp
        try:
            tag, _, _ = gazpne2_member()
            text = "Joplin is fine. a b c d Moore e f g h  i j k l Joplin m n. Nothing here."
            with contextlib.redirect_stderr(io.StringIO()):
                spans = tag([{"doc_id": "d", "text": text}])[0]
                assert [text[s["start"]:s["end"]] for s in spans] == ["Joplin", "Moore", "Joplin"], spans
                assert spans[0]["start"] == 0 and spans[2]["start"] == text.rindex("Joplin")
                assert tag.halved and not tag.errors
                tag([{"doc_id": "d", "text": "This is BROKEN."}])
                assert [e["error"] for e in tag.errors] == ["other"]
        finally:
            sys.path[:] = saved[1]
            sys.modules.pop("main", None)
            if saved[2] is not None:
                sys.modules["main"] = saved[2]
            os.chdir(saved[3])
            os.environ.pop("GAZPNE2_HOME")
            if saved[0] is not None:
                os.environ["GAZPNE2_HOME"] = saved[0]


def locref_cut_off_answers_are_not_reused_under_a_larger_limit() -> None:
    """max_tokens is not in the cache key: an answer cut off at 4096 is asked again at 8192,
    a complete one is reused."""
    import json, tempfile
    from pathlib import Path
    from tornado_dataset.locref import llm
    with tempfile.TemporaryDirectory() as tmp:
        c = llm.Client("locref-x", api_base="http://127.0.0.1:9/v1", cache_path=Path(tmp) / "c.jsonl")
        c.timeout = 1
        k_cut = llm._key("locref-x", "s", "cut", 0.0, None, "")
        k_ok = llm._key("locref-x", "s", "ok", 0.0, None, "")
        c._cache[k_cut] = {"text": "{", "finish_reason": "length", "usage": {"completion_tokens": 4096}}
        c._cache[k_ok] = {"text": "{}", "finish_reason": "stop", "usage": {"completion_tokens": 2}}
        assert c.complete("s", "ok", None, 8192).cached
        assert c.complete("s", "cut", None, 4096).cached
        c.attempts = 0
        assert not c.complete("s", "cut", None, 8192).cached         # would be asked again


def locref_article_metadata_and_empty_prompt_lines() -> None:
    """Title and date: any known field name, one calendar-day format, ambiguous dates kept raw;
    a prompt never shows an empty "Title:" or "Date:" line (decision 19)."""
    import datetime as dt
    from tornado_dataset.locref import datasets as ds
    from tornado_dataset.locref.extract import fill
    assert ds.iso_date("2009-03-20 12:24:52.002364-05") == "2009-03-20"      # LGL dltime
    assert ds.iso_date("Tue, 20 Mar 2009 12:00:00 GMT") == ds.iso_date("March 20, 2009") == "2009-03-20"
    assert ds.iso_date(dt.datetime(2013, 5, 20, 23, 0)) == "2013-05-20"
    assert ds.iso_date("03/04/2019") == ds.iso_date("2009-02-30") == ds.iso_date("2019") == ""
    assert ds.metadata({"headline": " H ", "pub_date": "2017-08-27"}.get) == {
        "title": " H ", "date": "2017-08-27", "date_field": "pub_date"}
    st = ds.IngestStats("x")
    r = ds.article("x", "1", "Moore was hit.", [], st, title=" Storm\n hits ", date="03/04/2019")
    assert (r["title"], r["date"], r["meta"]["date_raw"]) == ("Storm hits", "", "03/04/2019")
    assert (st.with_title, st.with_date, st.date_unparsed) == (1, 0, 1)
    tpl = "Article\nTitle: {title}\nDate: {date}\nText:\n{text}"
    assert fill(tpl, title="", date="", text="Date: {date}") == "Article\nText:\nDate: {date}"
    assert fill(tpl, title="T", date="", text="x") == "Article\nTitle: T\nText:\nx"


def locref_r1_macro_bootstrap_and_ties() -> None:
    """R1.6: stratified paired bootstrap of a macro mean; identical systems are tied, a clearly
    worse one is not; intervals follow the requested level."""
    from tornado_dataset.locref import stats as st
    good = {"d1": [(1, 0, 0)] * 90 + [(0, 1, 1)] * 10, "d2": [(1, 0, 0)] * 40 + [(0, 0, 1)] * 10}
    bad = {"d1": [(1, 0, 0)] * 50 + [(0, 1, 1)] * 50, "d2": [(1, 0, 0)] * 20 + [(0, 0, 1)] * 30}
    dist = st.macro_bootstrap({"a": good, "b": dict(good), "c": bad},
                              {"d1": "f1", "d2": "recall"}, 2000, 1)
    comp = st.macro_compare(dist, "a", 0.01, 0.99)
    assert not comp["b"]["holm"]["reject"] and comp["b"]["diff"] == 0
    assert comp["c"]["holm"]["reject"] and comp["c"]["lo"] > 0
    c = [(1, 0, 0), (0, 1, 1)] * 50
    lo99, hi99 = st.bootstrap(c, 2000, 1, level=0.99)
    lo95, hi95 = st.bootstrap(c, 2000, 1)
    assert lo99 <= lo95 and hi99 >= hi95


def locref_r3_length_cap() -> None:
    """R3.3 as amended: the GANDR cap is the lower-nearest-rank 25th percentile, deterministic."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("pick63c", REPO / "scripts" / "63c_pick_fewshot.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.MAX_QUANTILE == {"gandr": 0.25}
    assert m.word_limit([300, 251, 283, 299, 291], 0.25) == 283
    assert m.word_limit(list(range(1, 1401)), 0.25) == 350
    assert m.word_limit([7], 0.25) == 7


def locref_r3_fewshot_checker() -> None:
    """R3.4: the annotation checker accepts a correct example and catches case, order and
    level errors."""
    import importlib.util
    import json as _j
    spec = importlib.util.spec_from_file_location("check63d", REPO / "scripts" / "63d_check_fewshot.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    from tornado_dataset.locref import settings as _s
    s = _s.load()
    schema = _j.loads(s.resource(s["extractor"]["schema"]).read_text())
    t = "Officials in Moore said it struck 2 miles north of Moore near I-35."
    top = lambda x, u="literal", c="admin_unit": {"text": x, "level": "toponym", "usage": u,
                                                   "category": c, "adjectival": False, "nested": []}
    desc = {"text": "2 miles north of Moore", "level": "description", "usage": "not_applicable",
            "category": "offset", "adjectival": False,
            "nested": [{"text": "Moore", "usage": "literal", "category": "admin_unit", "adjectival": False}]}
    ex = lambda ms: {"doc_id": "x", "dataset": "gandr", "source_part": "train", "text": t,
                     "source_gold": [], "output": {"mentions": ms}}
    ok = [top("Moore", "associative"), desc, top("I-35", c="traffic_way")]
    assert m.check(ex(ok), 1, schema) == ([], [])
    assert any("character for character" in e for e in m.check(ex([top("moore")]), 1, schema)[0])
    assert any("out of order" in e for e in m.check(ex([top("I-35"), top("Officials in")]), 1, schema)[0])
    bad = dict(desc, usage="literal")
    assert any("not_applicable" in e for e in m.check(ex([bad]), 1, schema)[0])


def locref_choices_are_made_once_for_all_models() -> None:
    """Decision 29: the option with the best average score, only if significantly better than the
    first; every model runs with the same settings and its own calibration."""
    from tornado_dataset.locref import settings as ls, tuning as tu
    from tornado_dataset.locref.experiments import Layout
    bad, good, worse = [(1, 0, 1)] * 60, [(2, 0, 0)] * 60, [(0, 2, 2)] * 60
    both = lambda c: {"toponym": c, "description": c}                      # noqa: E731
    ev = {"bootstrap_resamples": 2000, "bootstrap_seed": 1, "alpha": 0.01}
    joint = lambda *m: tu.joint({"none": {"a": both(bad), "b": both(bad)},                # noqa: E731
                                 "x": {k: both(v) for k, v in zip("ab", m)}}, ev)["chosen"]
    assert joint(good, bad) == "x" and joint(bad, bad) == "none" and joint(good, worse) == "none"
    assert tu.vote_rules(0) == [(1, 1)] and tu.vote_rules(1) == [(1, 1), (2, 1), (2, 2)]
    s = ls.load()
    a, b = tu.versions("locref-x.1")                                       # without and with examples
    assert tu.version("locref-x.1") == b and tu.version(a) == a
    assert tu.apply(s, a)["llm"]["extractor_model"] == "locref-x.1"
    assert [tu.apply(s, v)["extractor"]["n_fewshot"] for v in (a, "locref-x.1")] == [0, 3]
    for v, name in ((a, "gandr_dev.jsonl"), (b, "gandr_dev_k3.jsonl")):    # few-shot answers: own files
        q = Layout(s).llm(v, "gandr", "dev")
        assert (q.parent.name, q.name) == ("locref-x.1", name)


def locref_screen_subset_is_fixed_and_scorable() -> None:
    """Every D4 candidate is screened on the same development articles, and stage 66 can
    load exactly those (part "screen")."""
    import tempfile
    from tornado_dataset.locref import datasets as ds, settings as ls
    from tornado_dataset.locref.experiments import Layout, load_part, screen_subset
    # The data directory is read once, when config is imported: changing the environment
    # variable here has no effect, and this check would write over the real articles.
    old = config.DATA_DIR
    with tempfile.TemporaryDirectory() as tmp:
        config.DATA_DIR = Path(tmp)
        try:
            lay = Layout(ls.load(None))
            assert Path(tmp) in lay.articles("harvey2017").parents, "would write outside the temporary folder"
            ds.write_jsonl(lay.articles("harvey2017"), (
                {"doc_id": f"harvey2017:{i:04d}", "dataset": "harvey2017", "text": f"tweet {i}",
                 "gold": [], "meta": {}} for i in range(200)))
            first = [a["doc_id"] for a in screen_subset(lay, "harvey2017", 5)]
            again = [a["doc_id"] for a in screen_subset(lay, "harvey2017", 5)]
            assert first == again and len(first) == 5
            loaded = [a["doc_id"] for a in load_part(lay, "harvey2017", "screen")[0]]
            assert loaded == first, (loaded, first)
            dev = {a["doc_id"] for a in load_part(lay, "harvey2017", "dev")[0]}
            assert set(first) <= dev
            try:
                screen_subset(lay, "harvey2017", 6)
                raise AssertionError("a screen with another --per-dataset was accepted")
            except ValueError:
                pass
        finally:
            config.DATA_DIR = old


def locref_splits_are_seeded_disjoint_and_grouped() -> None:
    from tornado_dataset.locref.splits import draw
    ids = [f"d{i}" for i in range(100)]
    a = draw(ids, {"train": .7, "dev": .1, "test": .2}, 7)
    assert a == draw(ids, {"train": .7, "dev": .1, "test": .2}, 7)
    assert sum(len(v) for v in a.values()) == 100 and len(a["dev"]) == 10
    assert not set(a["train"]) & set(a["test"])
    groups = {i: f"g{int(i[1:]) // 5}" for i in ids}
    b = draw(ids, {"train": .7, "dev": .1, "test": .2}, 7, groups)
    part = {i: p for p, v in b.items() for i in v}
    assert all(len({part[i] for i in ids if groups[i] == g}) == 1 for g in set(groups.values()))


def locref_alignment_is_exact_and_monotone() -> None:
    from tornado_dataset.locref.align import AlignStats, place_mentions
    text = "Joplin was hit. Later, 2 km north of Joplin, and Joplin again."
    ms = [{"text": "Joplin", "level": "toponym", "usage": "literal", "category": "admin_unit",
           "adjectival": False, "nested": []},
          {"text": "2 km north of Joplin", "level": "description", "usage": "not_applicable",
           "category": "offset", "adjectival": False,
           "nested": [{"text": "Joplin", "usage": "literal", "category": "admin_unit", "adjectival": False}]},
          {"text": "Joplin", "level": "toponym", "usage": "literal", "category": "admin_unit",
           "adjectival": False, "nested": []},
          {"text": "Jopiln", "level": "toponym", "usage": "literal", "category": "admin_unit",
           "adjectival": False, "nested": []}]
    st = AlignStats()
    c = place_mentions(text, ms, stats=st)
    spans = [(x.start, x.end, x.level, x.parent) for x in c]
    d = text.index("2 km")
    assert spans == [(0, 6, "toponym", None), (d, d + 20, "description", None),
                     (d + 14, d + 20, "toponym", 1), (text.rindex("Joplin"), text.rindex("Joplin") + 6, "toponym", None)], spans
    assert st.absent == 1
    text = "African leaders left Africa. RUSSIA and the US; HoustonFlood, I10E, exit 105"
    top = lambda s: {"text": s, "level": "toponym", "usage": "literal", "category": "other",   # noqa: E731
                     "adjectival": False, "nested": []}
    c = place_mentions(text, [top(s) for s in ("Africa", "US", "Houston", "I10", "exit 10")])
    assert [(x.start, x.text) for x in c] == [(text.index("Africa."), "Africa"), (text.index("US;"), "US"),
                                             (text.index("Houston"), "Houston"), (text.index("I10"), "I10")], c


def locref_clean_up_and_vote_follow_decision_29() -> None:
    from tornado_dataset.locref import settings as ls
    from tornado_dataset.locref.pipeline import combine, references
    s = ls.load().with_overrides({"vote.members": ["m1", "m2", "m3"], "vote.k": 2.0, "vote.tau": 0.9,
                                  "vote.weights": {"llm": 2.0}, "adjudicator.enabled": False})
    t = "Joplin's mayor left Joplin. St. John's, Moore, Tulsa and New York City; near Moore Lake"
    top = lambda x: {"text": x, "level": "toponym", "usage": "literal", "category": "admin_unit",   # noqa: E731
                     "adjectival": False, "nested": []}
    desc = {**top("near Moore Lake"), "level": "description", "usage": "not_applicable", "category": "proximity"}
    llm = {"status": "ok", "mentions": [top(x) for x in ("Joplin's", "St. John's", "New York")] + [desc],
           "confidence": [0.5, 0.5, 0.5, 0.95], "nested_confidence": [[]] * 4}
    at = lambda x: {"start": t.index(x), "end": t.index(x) + len(x), "text": x}                       # noqa: E731
    ner = {"m1": [at("Moore"), at("New York City")], "m2": [at("Moore"), at("New York City")],
           "m3": [at("Tulsa"), at("New York City")]}
    out = lambda s_: [d.text for d in references(combine({"text": t}, llm, ner, s_))]                 # noqa: E731
    # "'s" removed, the second "Joplin" added, "Moore" by two members, "Tulsa" has only one,
    # the longer name with more votes replaces "New York"
    assert out(s) == ["Joplin", "Joplin", "St. John's", "Moore", "New York City", "near Moore Lake"], out(s)
    assert out(s.with_overrides({"vote.members": []}))[-2:] == ["New York", "near Moore Lake"]
    assert "near Moore Lake" not in out(s.with_overrides({"vote.tau": 0.99}))       # no nested toponym, below τ
    # prompt v3 shows the NER members' overlapping names beside the LLM's passage
    from tornado_dataset.locref.adjudicate import Adjudicator
    from tornado_dataset.locref.pipeline import overlapping
    dd = combine({"text": t}, llm, ner, s)
    ny = next(d for d in dd if d.text == "New York")
    a = Adjudicator(s.with_overrides({"adjudicator.prompt": "prompts/adjudicator_v3.txt"}), None)
    u = a.prompt({"text": t}, ny, overlapping(dd, ny))[1]
    assert '[[New York]] City' in u and '- "New York City" (3 of 3 taggers)' in u, u[:400]
    assert "overlap the marked one" not in a.prompt({"text": t}, ny)[1]


def locref_names_follow_the_guidelines() -> None:
    from tornado_dataset.locref.align import Candidate, mark_organisation, trim_name
    name = lambda t: (lambda c: (c.text, c.start, c.end))(trim_name(Candidate("llm", 10, 10 + len(t), t)))   # noqa: E731
    assert name("the Valley") == ("Valley", 14, 20) and name("anti-Russian") == ("Russian", 15, 22)
    for a, b in (("Texas-based", "Texas"), ("Saudi-led", "Saudi"), ("United States'", "United States"),
                 ("Florida’s", "Florida"), ("St. John's", "St. John's"), ("The Hague", "The Hague"),
                 ("Wilkes-Barre", "Wilkes-Barre"), ("Gangwon-do", "Gangwon-do"), ("Stratford-upon-Avon",) * 2):
        assert name(a)[0] == b, name(a)
    org = lambda **k: mark_organisation(Candidate("llm", 0, 4, "Name", **k)).level                    # noqa: E731
    assert org(usage="associative", category="poi") == org(usage="associative", category="other") == "organisation"
    assert org(usage="literal", category="poi") == org(usage="associative", category="admin_unit") == "toponym"
    assert org(usage="associative", category="other", adjectival=True) == "toponym"


def locref_final_test_is_scored_by_each_dataset_s_definition() -> None:
    from tornado_dataset.locref import datasets as ds, settings as ls
    from tornado_dataset.locref.pipeline import references, scored_spans
    from tornado_dataset.locref.vote import Decision
    held_out = ls.load()["evaluation"]["held_out"]
    assert len(set(held_out)) == len(held_out) and all(ds.SCORING[n].gold_levels for n in held_out)
    t = "American doctors left Conakry for a hospital, Donka Hospital"
    d = lambda x, cat, adj=False: Decision("toponym", t.index(x), t.index(x) + len(x), x, True, id=x,   # noqa: E731
                                           usage="literal", category=cat, adjectival=adj)
    refs = references([d("American", "admin_unit", True), d("Conakry", "admin_unit"), d("Donka Hospital", "poi")])
    got = lambda n: [t[a:b] for a, b in scored_spans(refs, ds.SCORING[n], t)]                           # noqa: E731
    assert got("geovirus") == ["Conakry"] and got("trnews") == got("lgl") == ["American", "Conakry", "Donka Hospital"]


def locref_new_test_set_has_two_results() -> None:
    """Decision 49: names and descriptions are scored apart, and an answer without a mistake gets everything."""
    from tornado_dataset.locref import datasets as ds, marking as mk, settings as ls
    from tornado_dataset.locref.annotation import read_jsonl
    from tornado_dataset.locref.experiments import score_system
    from tornado_dataset.locref.pipeline import references
    from tornado_dataset.locref.vote import Decision
    assert ds.results_of("test") == ["test", "test-descriptions"]
    assert all(ds.results_of(n) == [n] for n in ds.SCORING if n not in ("test", "test-descriptions"))
    arts = read_jsonl(mk.PRACTICE) + read_jsonl(mk.DEMO)
    gold = [g for a in arts for g in a["gold"]]
    assert any(g["adjectival"] for g in gold) and any(g["usage"] == "associative" for g in gold)

    def f1(keep):
        refs = {a["doc_id"]: references([
            Decision(g["level"], g["start"], g["end"], g["text"], True, usage=g["usage"], category=g["category"],
                     adjectival=g["adjectival"], id=str(k)) for k, g in enumerate(a["gold"]) if keep(g)]) for a in arts}
        got = [score_system(arts, refs, n, s, "strict") for n in ds.results_of("test")]
        assert [r["gold"] for r in got] == [sum(g["level"] == lv for g in gold) for lv in ("toponym", "description")]
        return [round(r["f1"], 3) for r in got]
    s = ls.load().with_overrides({"evaluation.bootstrap_resamples": 10})
    assert f1(lambda g: True) == [1, 1]
    names, descriptions = f1(lambda g: g["text"] != "near the river")
    assert names == 1 and 0 < descriptions < 1                       # a missed description costs no name …
    names, descriptions = f1(lambda g: not g["adjectival"])
    assert 0 < names < 1 and descriptions == 1                       # … and a missed name no description


def locref_harvey_addresses_are_whole() -> None:
    from tornado_dataset.locref import datasets as ds
    from tornado_dataset.locref.pipeline import references, scored_spans
    from tornado_dataset.locref.vote import Decision
    t = "HELP at 1280 Grant St. in Cypress, Texas 77249, near downtown Houston, at Cutten Rd."
    d = lambda x, kind="toponym", cat=None: Decision(kind, t.index(x), t.index(x) + len(x), x, True,   # noqa: E731
                                                     category=cat, id=x)
    refs = references([d("1280 Grant St."), d("Cypress"), d("Texas"), d("77249"), d("near downtown Houston", "description", "part_of"),
                       d("Houston"), d("Cutten Rd.")])
    got = [t[a:b] for a, b in scored_spans(refs, ds.SCORING["harvey2017"], t)]
    assert got == ["1280 Grant St. in Cypress, Texas 77249", "Houston", "Cutten Rd"], got


def locref_confidence_comes_from_the_text_tokens() -> None:
    import json as _j, math as _m
    from tornado_dataset.locref.extract import confidences
    from tornado_dataset.locref.llm import Answer
    out = {"mentions": [{"text": "Joplin", "level": "toponym", "usage": "literal", "category": "admin_unit",
                         "adjectival": False, "nested": []}]}
    text = _j.dumps(out)
    a, b = text.index("Joplin"), text.index("Joplin") + 6
    toks = [(len(text[:a].encode()), -0.1), (6, -1.0), (len(text[b:].encode()), -0.2)]
    top, nested = confidences(Answer(text, toks, "stop"), out["mentions"], "mean")
    assert abs(top[0] - _m.exp(-1.0)) < 1e-9 and nested == [[]]


def locref_matching_is_one_to_one() -> None:
    from tornado_dataset.locref.scoring import counts
    assert counts([(0, 6), (0, 6)], [(0, 6)], "strict") == (1, 1, 0)
    assert counts([(0, 10)], [(0, 4), (5, 10)], "relaxed") == (1, 0, 1)
    assert counts([(3, 8)], [(0, 6)], "relaxed") == (1, 0, 0)


def locref_tests_and_corrections_behave() -> None:
    from tornado_dataset.locref.stats import holm, mcnemar, cohen_kappa
    assert mcnemar([True] * 10, [True] * 10)["p"] == 1.0
    r = mcnemar([True] * 12, [False] * 12)
    assert r["method"] == "exact" and r["p"] < 0.001
    h = holm({"a": 0.001, "b": 0.02, "c": 0.04}, 0.01)    # 0.001 ≤ 0.01/3; 0.02 > 0.01/2
    assert h["a"]["reject"] and not h["b"]["reject"] and not h["c"]["reject"]
    assert abs(cohen_kappa(list("aabb"), list("aabb")) - 1.0) < 1e-12


def locref_isotonic_is_monotone() -> None:
    from tornado_dataset.locref.calibration import apply, fit_isotonic
    f = fit_isotonic([0.1, 0.2, 0.3, 0.4, 0.5, 0.6], [0, 1, 0, 1, 1, 1])
    vals = [apply(f, x) for x in (0.05, 0.15, 0.25, 0.35, 0.55, 0.9)]
    assert vals == sorted(vals) and vals[-1] == 1.0
    assert apply(fit_isotonic([1.0] * 10, [0] + [1] * 9), 1.0) == 0.9      # equal scores are pooled


def locref_bearings_are_computed_not_trusted() -> None:
    from tornado_dataset.locref.roles import bearing
    assert bearing("NNW") == (337.5, 16) and bearing("N") == (0.0, 4)
    assert bearing("northeast") == (45.0, 8) and bearing("NbE") == (11.25, 32)
    assert bearing("25°") == (25.0, None) and bearing("none") == (None, None)


def _role(cls: str, landmarks: list, **kw) -> dict:
    """One schema-v3 relation as a model answers it; a landmark is a name or (text, refers_to)."""
    lms = [{"text": x, "refers_to": ""} if isinstance(x, str) else {"text": x[0], "refers_to": x[1]} for x in landmarks]
    return {"indicator": "", "qualifiers": [], "distance": "", "direction": "", "part": "", "landmarks": lms,
            "junction": False, "class": cls, "ambiguous": False, **kw}


def locref_role_values_are_read_from_the_words() -> None:
    from tornado_dataset.locref.roles import bearing, measure, region
    for text, want in {
            "2 km": (2, None, None, "km"), "2km": (2, None, None, "km"), "1,500 yards": (1500, None, None, "yd"),
            "3 to 5 miles": (None, 3, 5, "mi"), "3-5 mi": (None, 3, 5, "mi"), "two or three blocks": (None, 2, 3, "block"),
            "two tenths of a mile": (.2, None, None, "mi"), "eight-tenths of a mile": (.8, None, None, "mi"),
            "a mile and a half": (1.5, None, None, "mi"), "half a mile": (.5, None, None, "mi"),
            "one-half mile": (.5, None, None, "mi"), "1 1/2 miles": (1.5, None, None, "mi"),
            "two and a half miles": (2.5, None, None, "mi"), "a quarter mile": (.25, None, None, "mi"),
            "three quarters of a mile": (.75, None, None, "mi"), "twenty-five miles": (25, None, None, "mi"),
            "1/2-1 mile": (None, .5, 1, "mi"), "2 3/4 miles": (2.75, None, None, "mi"),
            "two hundred yards": (200, None, None, "yd"), "one to two hundred yards": (None, 100, 200, "yd"),
            "two or three tenths of a mile": (None, .2, .3, "mi"), "a quarter to a half mile": (None, .25, .5, "mi"),
            "a quarter to three quarters of a mile": (None, .25, .75, "mi"),
            "five to one hundred yards": (None, 5, 100, "yd"), "one to one and a half miles": (None, 1, 1.5, "mi"),
            "a few hundred yards": (None, None, None, "yd"), "160 seven miles": (None, None, None, "mi"),
            "10 km (6 miles)": (10, None, None, "km"), "30 miles, or 48 kilometers": (30, None, None, "mi"),
            "3 to 5 miles (5 to 8 km)": (None, 3, 5, "mi"), "2 miles or 3 miles": (None, 2, 3, "mi"),
            "300 yards to 1 mile": (None, None, None, "mi"), "300 yards or 1 mile": (None, None, None, "mi"),
            "20 minutes": (20, None, None, "min"), "several miles": (None, None, None, "mi"),
            "1/0 mile": (None, None, None, "mi"), "far": (None, None, None, None)}.items():
        m = measure(text)
        assert (m["value"], m["min"], m["max"], m["unit"]) == want, (text, m)
    assert bearing("west southwest") == (247.5, 16) and bearing("north-northeast") == (22.5, 16)
    assert bearing("north west") == (315.0, 8) and bearing("upstream") == (None, None)
    assert [region(x) for x in ("northern", "southeast corner", "east side", "NW part", "downtown", "edge", "outskirts",
                                "portions", "north-central part", "north central", "central", "")] == [
        "N", "SE", "E", "NW", "centre", "edge", "outskirts", "other", "N", "N", "centre", None]


def locref_role_records_are_validated() -> None:
    import json
    import jsonschema
    from tornado_dataset.locref import settings as ls
    from tornado_dataset.locref.roles import postprocess, rule_class
    s = ls.load()
    schema = json.loads(s.resource(s["roles"]["schema"]).read_text())
    text = "The tornado hit Moore. Damage began about 2km NNW of Joplin, Missouri near I-44, and ended 3 km north."
    s0 = text.index("about")
    desc = {"start": s0, "end": text.index("I-44") + 4}
    data = {"relations": [
        _role("OFFSET", ["Joplin"], indicator="NNW of", qualifiers=["about"], distance="2km", direction="NNW"),
        _role("NEAR", ["I-44"], indicator="near")], "combine": "all", "path_trigger": "began", "path_role": "start"}
    jsonschema.validate(data, schema)
    tops = [{"id": "t1", "start": text.index("Joplin"), "end": text.index("Joplin") + 6, "usage": "literal"}]
    out = postprocess(text, desc, data, tops)
    r1, r2 = out["relations"]
    assert out["violations"] == [], out["violations"]
    assert r1["direction"]["degrees"] == 337.5 and r1["distance"]["value"] == 2 and r1["distance"]["unit"] == "km"
    assert r1["direction"]["span"][0] == r1["indicator"]["span"][0]     # the direction sits inside the indicator
    assert r1["landmarks"][0]["toponym_id"] == "t1" and r2["landmarks"][0]["toponym_id"] is None
    assert [r["locality_type"] for r in out["relations"]] == ["distance at a heading", "near a feature"]
    assert [rule_class(r) for r in out["relations"]] == ["OFFSET", "NEAR"]
    # a landmark that is left out is placed at the name it stands for
    d2 = {"start": text.index("3 km"), "end": text.index("north") + 5}
    left_out = postprocess(text, d2, {**data, "relations": [_role(
        "OFFSET", [("", "Joplin")], indicator="north", distance="3 km", direction="north")]}, tops)
    lm = left_out["relations"][0]["landmarks"][0]
    assert left_out["violations"] == [] and lm["span"] is None and lm["toponym_id"] == "t1", left_out
    # what the checks find
    bad = json.loads(json.dumps(data))
    bad["relations"][0].update({"class": "NEAR", "part": "northern"})
    bad["relations"][1].update(junction=True, landmarks=[{"text": "I-44", "refers_to": "Tulsa"}])
    bad["path_trigger"] = ""
    v = postprocess(text, desc, bad, [{**tops[0], "usage": "associative"}])["violations"]
    assert v == ["r1: part 'northern' not in description", "r1: landmark 'Joplin' is an associative toponym",
                 "r1: NEAR with a direction", "r2: refers_to 'Tulsa' not in article",
                 "r2: a junction needs two landmarks", "path_role start with trigger ''"], v
    one = {**data, "relations": data["relations"][:1], "combine": "any"}
    assert postprocess(text, desc, one, tops)["violations"] == ["combine 'any' with fewer than two relations"]
    # the same words twice get two places, and a name is not found inside another word
    t2 = "Mooreland, between Moore and south Moore"
    two = postprocess(t2, {"start": 0, "end": len(t2)}, {**data, "relations": [
        _role("BETWEEN", ["Moore", "Moore"], indicator="between")]}, [])
    assert [e["span"] for e in two["relations"][0]["landmarks"]] == [[19, 24], [35, 40]], two


def locref_two_distances_get_their_gbif_type() -> None:
    from tornado_dataset.locref.roles import postprocess, rule_class

    def types(text, *rels, combine="all"):
        out = postprocess(text, {"start": 0, "end": len(text)}, {
            "relations": list(rels), "combine": combine, "path_trigger": "", "path_role": "none"}, [])
        assert out["violations"] == [] and [rule_class(r) for r in out["relations"]] == ["OFFSET"] * 2, out
        return [r["locality_type"] for r in out["relations"]]

    def off(ind, dist, direction, lm):
        return _role("OFFSET", [lm], indicator=ind, distance=dist, direction=direction)

    east, north = off("east", "2 miles", "east", "Moore"), off("north of", "3 miles", "north", "Moore")
    t = "2 miles east and 3 miles north of Moore"
    assert types(t, east, north) == ["distance along orthogonal directions"] * 2
    assert types(t, east, north, combine="any") == ["distance at a heading"] * 2
    assert types("2 miles east of Highway 69 and 3 miles north of I-44", off("east of", "2 miles", "east", "Highway 69"),
                 off("north of", "3 miles", "north", "I-44")) == ["distances from two distinct paths"] * 2
    # two towns, or two directions that are not at a right angle, stay two single offsets
    assert types("2 miles east of Moore and 3 miles north of Norman", off("east of", "2 miles", "east", "Moore"),
                 off("north of", "3 miles", "north", "Norman")) == ["distance at a heading"] * 2
    assert types("2 miles northeast and 3 miles north of Moore", off("northeast", "2 miles", "northeast", "Moore"),
                 north) == ["distance at a heading"] * 2


def locref_role_prompt_examples_pass_the_checks() -> None:
    """The examples in the prompt (and in the annotation guide) are valid, and the instructions
    name every class, path role and field of the schema."""
    import json
    import jsonschema
    import re
    from tornado_dataset.locref import settings as ls
    from tornado_dataset.locref.readout import _roles_blocks
    from tornado_dataset.locref.roles import CLASSES, PATH_KEYS, SLOTS, RoleParser, postprocess
    s = ls.load()
    parser = RoleParser(s, None)
    pairs = re.findall(r'^"([^"]+)"( \(a bare place name\))? in: (.*)\n(\{.*\})$', parser.user, re.M)
    assert len(pairs) == 6, len(pairs)
    for ref, bare, context, answer in pairs:
        data = json.loads(answer)
        jsonschema.validate(data, parser.path_schema if bare else parser.schema)
        p = context.index(ref)
        rec = postprocess(context, {"start": p, "end": p + len(ref), "level": "toponym" if bare else "description"},
                          data, [])
        assert rec["violations"] == [], (ref, rec["violations"])
    block, hints = _roles_blocks(s)
    props = parser.schema["properties"]
    rel = props["relations"]["items"]["properties"]
    assert tuple(rel["class"]["enum"]) == CLASSES and all(hints.get(c) for c in CLASSES), hints
    assert all(hints.get(r) for r in props["path_role"]["enum"]) and "{" not in block
    assert all(re.search(rf"^- {f}:", block, re.M) for f in (*rel, *PATH_KEYS)) and set(SLOTS) <= set(rel)


def locref_role_rule_baseline_and_scores_follow_decisions_40_43() -> None:
    import json
    from tornado_dataset.locref import scoring
    from tornado_dataset.locref.roles import postprocess, rule_class
    for want, r in [
            ("BETWEEN", _role("OTHER", ["Moore", "Norman"], indicator="between")),
            ("BETWEEN", _role("OTHER", ["exit 4", "exit 6"], indicator="from")),
            ("OFFSET", _role("OTHER", ["Moore"], indicator="from", distance="5 km")),
            ("OFFSET", _role("OTHER", ["Moore"], indicator="north of", direction="north")),
            ("OFFSET_ALONG", _role("OTHER", ["Moore"], indicator="by road from", distance="10 miles")),
            ("NEAR", _role("OTHER", ["Moore"], indicator="within", distance="10 km")),
            ("NEAR", _role("OTHER", ["Moore"], indicator="outside")),
            ("NEAR", _role("OTHER", ["Main St", "3rd Ave"], indicator="near", junction=True)),
            ("ALONG", _role("OTHER", ["I-44"], indicator="southbound")),
            ("ALONG", _role("OTHER", ["Main St"])),
            ("ALONG", _role("OTHER", ["Highway 69"], part="west side")),
            ("ALONG", _role("OTHER", ["river"], part="west side")),
            ("ALONG", _role("OTHER", ["county line"], indicator="at")),
            ("NEAR", _role("OTHER", ["state line"], indicator="near")),
            ("IN", _role("OTHER", ["Moore"], part="west side")),
            ("IN", _role("OTHER", ["Main St", "3rd Ave"], junction=True)),
            ("IN", _role("OTHER", ["Joplin"], part="northern")),
            ("IN", _role("OTHER", ["Harris", "Fort Bend"])),
            ("OTHER", _role("OTHER", ["Moore"], indicator="unlike"))]:
        assert rule_class(r) == want, (want, rule_class(r), r)
    text = "It hit homes 2 miles north of Moore near I-35."
    d = {"start": text.index("2 miles"), "end": len(text) - 1}
    path = {"path_trigger": "hit", "path_role": "on_path"}
    gold = postprocess(text, d, {"relations": [
        _role("OFFSET", ["Moore"], indicator="north of", distance="2 miles", direction="north"),
        _role("NEAR", ["I-35"], indicator="near")], "combine": "all", **path}, [])
    same = scoring.roles_vs_gold(gold, gold)
    assert same["relations"] == {"core": [2, 0, 0], "complete": [2, 0, 0], "sprl": [2, 0, 0]}, same["relations"]
    assert same["fields"]["strict"]["direction"] == [1, 0, 0] and same["fields"]["strict"]["part"] == [0, 0, 0]
    assert [(x["class"], x["rule"], x["easy"]) for x in same["per_gold"]] == [
        ("OFFSET", "OFFSET", False), ("NEAR", "NEAR", False)]            # two relations: hard
    # a boundary slip keeps core and complete; a wrong number keeps only core
    slip = json.loads(json.dumps(gold))
    slip["relations"][0]["landmarks"][0]["span"][1] += 1
    assert scoring.roles_vs_gold(slip, gold)["relations"] == {"core": [2, 0, 0], "complete": [2, 0, 0], "sprl": [1, 1, 1]}
    slip["relations"][0]["distance"]["value"] = 3
    assert scoring.roles_vs_gold(slip, gold)["relations"]["complete"] == [1, 1, 1]
    slip["relations"][0]["class"] = "NEAR"
    got = scoring.roles_vs_gold(slip, gold)
    assert got["relations"]["core"] == [1, 1, 1] and got["per_gold"][0]["pred_class"] == "NEAR"
    assert scoring.roles_vs_gold(None, gold)["relations"]["core"] == [0, 0, 2]
    # GANDR: a compass relation is an OFFSET with its distance and direction
    g = scoring.roles_vs_gandr({"status": "ok", "relations": gold["relations"]},
                               {"relation": "north", "landmark": "Moore", "expression": "2.0 miles north of Moore"})
    assert all(g[k] for k in ("class_ok", "direction_ok", "distance_ok", "landmarks_ok")), g


def locref_path_roles_follow_decision_42() -> None:
    import json
    import jsonschema
    from types import SimpleNamespace
    from tornado_dataset.locref import scoring, settings as ls
    from tornado_dataset.locref.readout import role_items
    from tornado_dataset.locref.roles import RoleParser, references_to_parse
    s = ls.load()
    text = ("The tornado touched down in Moore, Oklahoma. It destroyed homes in northern Norman. "
            "Norman officials opened a shelter in Purcell.")

    def ref(t, level, usage=None, nth=0):
        p = -1
        for _ in range(nth + 1):
            p = text.index(t, p + 1)
        return {"id": f"{t}{nth}", "start": p, "end": p + len(t), "text": t, "level": level, "usage": usage}

    refs = [ref("Moore", "toponym", "literal"), ref("Oklahoma", "toponym", "literal"),
            ref("northern Norman", "description"), ref("Norman", "toponym", "literal"),
            ref("Norman", "toponym", "associative", 1), ref("Purcell", "toponym", "literal")]
    # nested and associative toponyms are left out; without toponyms only the description is left
    todo = references_to_parse(refs, True)
    assert [r["id"] for r in todo] == ["Moore0", "Oklahoma0", "northern Norman0", "Purcell0"], todo
    assert [r["level"] for r in references_to_parse(refs, False)] == ["description"]

    # one pass: the same prompt for both, the path-only schema for a place name
    full = {"relations": [_role("IN", ["Norman"], part="northern")], "combine": "all",
            "path_trigger": "destroyed", "path_role": "on_path"}

    class Fake:
        def complete_many(self, jobs, schema, max_tokens, progress=None):
            out = []
            for _, prompt in jobs:
                last = prompt.splitlines()[-1]
                assert "{" not in last, last
                if "location description" in last:
                    assert "relations" in schema["required"]
                    ans = full
                else:
                    assert "(place name, " in last and schema["required"] == ["path_trigger", "path_role"]
                    ans = ({"path_trigger": "touched down", "path_role": "start"} if '"Moore"' in last
                           else {"path_trigger": "", "path_role": "none"})
                jsonschema.validate(ans, schema)
                out.append(SimpleNamespace(ok=True, text=json.dumps(ans), error=None, finish_reason="stop"))
            return out

    recs = RoleParser(s, Fake()).run([({"doc_id": "d", "text": text}, r, []) for r in todo])
    assert [r["path_role"] for r in recs] == ["start", "none", "on_path", "none"]
    assert all(r["status"] == "ok" and not r["violations"] for r in recs), [r["violations"] for r in recs]
    assert text[slice(*recs[0]["path_trigger_span"])] == "touched down" and recs[0]["relations"] == []

    # start_and_end counts for both roles
    gold = json.loads(json.dumps(recs))
    gold[0]["path_role"] = "start_and_end"
    gold[3].update(path_role="on_path")
    sc = scoring.path_vs_gold(recs, gold)
    assert sc["roles"] == {"start": [1, 0, 0], "on_path": [1, 0, 1], "end": [0, 0, 1]} and len(sc["role"]) == 4, sc
    # the readout asks the class of a description with one relation, and every path role
    items = role_items(s, [({"doc_id": "d", "text": text}, r, g) for r, g in zip(todo, gold)],
                       json.loads(s.resource(s["roles"]["schema"]).read_text()))
    assert [(i.task, i.gold, len(i.options)) for i in items if i.id.startswith("d|28")] == [("path_role", "start_and_end", 5)]
    assert [(i.gold, len(i.options)) for i in items if i.task == "relation"] == [("IN", 7)] and len(items) == 5


def locref_step_table_and_runs_follow_decision_35() -> None:
    from tornado_dataset.locref import settings as ls, tuning
    from tornado_dataset.locref.experiments import run_name
    s = ls.load()
    rows = tuning.step_rows(s)
    assert [r[0] for r in rows][:2] == ["LLM alone, without examples", "+ three examples"]
    assert rows[0][1] == 0 and all(r[1] == tuning.FEWSHOT_K for r in rows[1:])
    assert rows[0][2] == dict.fromkeys(tuning.CLEAN_UP.values(), False) and rows[-3][2] == {"align.repeat_names": False} and rows[-2][2] == {}
    assert rows[-1] == ("+ NER members", tuning.FEWSHOT_K, {}, list(s["vote"]["members"]))
    # the run without examples has its own folder; the pipeline's folder is unchanged
    assert run_name("locref-gemma-4-31b+k0") == "locref-gemma-4-31b_k0"
    assert run_name("locref-gemma-4-31b+k3") == run_name("locref-gemma-4-31b") == "locref-gemma-4-31b"


def locref_split_modes_follow_q8_and_gritta_folds() -> None:
    from tornado_dataset.locref.splits import build, gwn_folds
    recs = [{"doc_id": f"geowebnews:{i}", "gold": []} for i in range(200)]
    folds = gwn_folds([r["doc_id"].split(":")[1] for r in recs])
    # Gritta et al.: sorted(string ids)[80:120] is the test fold ("170".."206" in string order)
    assert folds[3] == sorted(str(i) for i in range(200))[80:120] and len(folds[3]) == 40
    cfg = {"seed": 1, "ratios": {"train": .7, "dev": .1, "test": .2}, "geowebnews_test_fold": 3,
           "mode": {"geowebnews": "folds", "lgl": "whole_test"}}
    sp = build("geowebnews", recs, Path("/nonexistent"), cfg)
    assert sp["parts"]["test"] == sorted(folds[3]) and len(sp["parts"]["dev"]) == 160
    lgl = [{"doc_id": f"lgl:{i}", "gold": []} for i in range(10)]
    w = build("lgl", lgl, Path("/nonexistent"), cfg)
    assert w["mode"] == "whole_test" and len(w["parts"]["test"]) == 10 and not w["parts"]["dev"]


def locref_logreg_stacker_learns_and_cross_fits() -> None:
    import numpy as np
    from tornado_dataset.locref.stacking import LogReg, best_threshold, cross_fit
    rng = np.random.default_rng(0)
    X = rng.normal(size=(400, 3))
    y = (X[:, 0] + 0.2 * rng.normal(size=400) > 0).astype(int)
    p = LogReg().fit(X, y).predict_proba(X)[:, 1]
    assert ((p >= 0.5) == y).mean() > 0.9
    assert 0.1 < best_threshold(np.array([.1, .9]), np.array([0, 1]), 1) <= 0.9
    rows = [(f"d{i // 4}", X[i].tolist(), int(y[i])) for i in range(400)]
    out = cross_fit("logreg", rows, {f"d{i}": 0 for i in range(100)}, 5, 1)
    assert len(out) == 400 and np.mean(np.array([ok for _, ok in out]) == y) > 0.85
    flipped = [(d, x, -1 if d == "d0" else lab) for d, x, lab in rows]         # decided, not learned from
    assert len(cross_fit("logreg", flipped, {f"d{i}": 0 for i in range(100)}, 5, 1)) == 400


def locref_readout_reorders_and_normalises() -> None:
    from tornado_dataset.locref.llm import letter_probs
    from tornado_dataset.locref.readout import Item, metrics
    lp = letter_probs([{"token": "A", "logprob": -0.4}, {"token": " A", "logprob": -3.0},
                       {"token": "B", "logprob": -2.5}, {"token": "The", "logprob": -1.6}], ["A", "B"])
    assert abs(sum(lp["probs"].values()) - 1) < 1e-9 and lp["probs"]["A"] > 0.85 and lp["mass"] < 1
    it = Item("x", "t", "", "Q\n{options}", ["accept", "reject"], gold="accept")
    prompt, opts, labels = it.prompt(True)
    assert opts == ["reject", "accept"] and prompt.endswith("B. accept")
    m = metrics([it], {"x": {"probs": {"accept": .8, "reject": .2}}},
                {"x": {"probs": {"accept": .3, "reject": .7}}})
    assert m["accuracy"] == 1.0 and m["reorder_flip_share"] == 1.0


def locref_reasoning_traces_are_refused() -> None:
    from tornado_dataset.locref.llm import ThinkingOn, _no_thinking
    _no_thinking("m", {"content": '{"mentions": []}'}, '{"mentions": []}')
    for msg, text in (({"reasoning_content": "hmm"}, "{}"), ({}, "<think>x</think>{}")):
        try:
            _no_thinking("m", msg, text)
        except ThinkingOn:
            continue
        raise AssertionError("reasoning trace not refused")


def locref_published_scores_table_is_well_formed() -> None:
    import tomllib
    from tornado_dataset.locref.settings import RESOURCES
    rows = tomllib.loads((RESOURCES / "published_scores.toml").read_text())["score"]
    for r in rows:
        assert {"dataset", "paper", "system", "metric", "value", "match", "evaluated_on",
                "source"} <= set(r), r
        assert r["value"] == "PLACEHOLDER" or 0 < r["value"] <= 1, r


def locref_published_counting_rules_behave() -> None:
    from tornado_dataset.locref.scoring import protocol_counts
    t = "In the Houston area and Rosario in Santa Fe province, floods."
    h = (t.index("Houston"), t.index("Houston") + 7)
    the_h = (t.index("the"), h[1])
    ros = (t.index("Rosario"), t.index(" province") + 9)
    r1, r2 = (ros[0], ros[0] + 7), (t.index("Santa"), ros[1])
    # EUPEG: same string needed; "The Houston" is a miss and a false positive
    assert protocol_counts(t, [the_h], [h], "eupeg") == (0, 1, 1)
    assert protocol_counts(t, [h], [h], "eupeg") == (1, 0, 0)
    # survey: overlap costs half a FP and half a FN
    assert protocol_counts(t, [the_h], [h], "survey") == (0, 0.5, 0.5)
    # Cafferata: "the X" equals X (lower-case "the", as in their code); "Rosario" +
    # " in " + "Santa Fe province" are merged
    assert protocol_counts(t, [the_h, r1, r2], [h, ros], "cafferata_exact") == (2, 0, 0)
    assert protocol_counts(t, [r1], [ros], "cafferata_exact") == (0, 1, 1)
    assert protocol_counts(t, [r1], [ros], "cafferata_partial") == (1, 0, 0)


def _annotation_project(tmp, names=("kai", "julian"), practice=False):
    from tornado_dataset.locref import annotation as an
    return an, an.Project.create(Path(tmp) / "p", an.DEMO, list(names), practice)


def locref_annotation_help_and_practice_follow_the_schema() -> None:
    """Every example, practice and demo answer passes the parser's own checks, and no practice phrase stands in the
    guideline beside the form (it would give the answer away)."""
    import json

    from tornado_dataset.locref import annotation as an
    from tornado_dataset.locref.roles import postprocess
    for path in (an.PRACTICE, an.DEMO):
        arts = an.read_jsonl(path)
        an.check_articles(arts)
        for a in arts:
            for ref in a["gold"]:
                sol, why = an.practice_solution(a, ref)
                assert not an.problems(a, ref, sol) and not an.misplaced(a["text"], ref, sol), ref["text"]
                assert not an.differences(sol, sol, ref["level"]) and (why or path == an.DEMO), ref["text"]
    text = an.GUIDE.read_text(encoding="utf-8")
    shown = [g["text"] for a in an.read_jsonl(an.PRACTICE) for g in a["gold"] if g["level"] == "description"]
    assert not [t for t in shown if t in text]
    guide = json.loads(text)
    for step in guide["steps"].values():
        for e in step.get("examples", []):
            whole = e["pre"] + e["ref"]
            rec = postprocess(whole, {"start": len(e["pre"]), "end": len(whole), "level": "description"},
                              {"relations": e["relations"], "combine": e["combine"], "path_trigger": "",
                               "path_role": "none"}, [])
            assert not rec["violations"], (e["ref"], rec["violations"])
    # "near" or "close to" put into qualifiers leaves a relation without an indicator (decision 46): said in plain words
    arts = an.read_jsonl(an.PRACTICE)
    a, ref = next((a, g) for a in arts for g in a["gold"] if g["text"].startswith("close to"))
    sol, _ = an.practice_solution(a, ref)
    r = sol["relations"][0]
    r["qualifiers"], r["indicator"] = [r["indicator"]], None
    assert ["never stands alone" in p["text"] for p in an.problems(a, ref, sol)] == [True]
    enum = an.schema()["properties"]
    assert list(guide["classes"]) == enum["relations"]["items"]["properties"]["class"]["enum"]
    assert {*guide["roles"], "none"} == set(enum["path_role"]["enum"])


def locref_annotation_answers_are_never_lost() -> None:
    """Answer files only grow; a cut-off line, an old window, a wrong place and a changed article file are noticed."""
    import copy
    import json
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        an, p = _annotation_project(tmp)
        key = "demo:1|1"
        art, ref = p.find("main", key)
        ans, _ = an.practice_solution(art, ref)
        draft = {"relations": [], "combine": None, "path_trigger": None, "path_role": None}
        assert p.save("main", "kai", key, 0, "draft", draft)["n"] == 1
        assert p.save("main", "kai", key, 1, "done", ans)["n"] == 2
        path = p.root / "answers/kai.jsonl"
        assert [json.loads(l)["n"] for l in path.read_text().splitlines()] == [1, 2]
        for base in (0, 1, 3):                                       # a window that has not seen the newest save
            try:
                p.save("main", "kai", key, base, "done", ans)
                raise AssertionError("an old window overwrote a newer answer")
            except an.Conflict:
                pass
        with open(path, "a") as f:                                   # the power fails in the middle of a line
            f.write('{"key": "demo:1|1", "n": 3, "ans')
        fresh = an.Project(p.root)
        assert fresh.journal("main", "kai").latest()[key]["n"] == 2 and len(fresh.warnings()) == 1
        assert fresh.save("main", "kai", key, 2, "done", ans)["n"] == 3
        assert an.Project(p.root).journal("main", "kai").latest()[key]["n"] == 3

        def refused(status="done", note="", **change):
            bad = {**copy.deepcopy(ans), **change}
            try:
                fresh.save("main", "kai", key, 3, status, bad, note)
            except an.ProjectError:
                return True
            return False
        shifted = copy.deepcopy(ans["relations"])
        shifted[0]["landmarks"][0]["span"] = [0, 4]
        assert refused("draft", relations=shifted)                   # a text that is not at its place
        assert refused(path_role=None) and refused(note="x", path_role=None)         # unfinished
        nowhere = copy.deepcopy(ans["relations"])
        nowhere[0].update({"direction": None})
        assert refused(relations=nowhere)                            # OFFSET without distance or direction …
        assert not refused(relations=nowhere, note="see the text")   # … only with a note
        assert fresh.journal("main", "kai").latest()[key]["open"] == ["OFFSET needs a distance or a direction."]
        (p.root / "answers/kai (conflict copy).jsonl").write_text("")
        assert any("belongs to no annotator" in w for w in fresh.warnings())
        assert fresh.backup() and list((p.root / "backups").rglob("kai.jsonl.gz"))
        lock = an.only_one(p.root)
        try:
            an.only_one(p.root)
            raise AssertionError("served twice")
        except an.ProjectError:
            lock.close()
        an.only_one(p.root).close()
        with open(p.root / "articles.jsonl", "a") as f:
            f.write("\n")
        try:
            an.Project(p.root)
            raise AssertionError("a changed article file was accepted")
        except an.ProjectError:
            pass


def locref_annotation_is_compared_and_written_as_role_records() -> None:
    """Relations are paired whatever their order, triggers by overlap; the export scores as step-7 records."""
    import copy
    import tempfile

    from tornado_dataset.locref import scoring
    with tempfile.TemporaryDirectory() as tmp:
        an, p = _annotation_project(tmp)
        sol = {k: an.practice_solution(*p.find("main", k))[0] for k in p.keys("main")}
        two, trig, cls = "demo:2|1", "demo:1|4", "demo:1|1"
        other = copy.deepcopy(sol)
        other[two]["relations"].reverse()
        art = p.articles["main"]["demo:1"]["text"]
        at = art.index("damaged a school")
        other[trig]["path_trigger"] = {"text": "damaged a school", "span": [at, at + 16]}
        assert not an.differences(sol[two], other[two], "description")
        assert not an.differences(sol[trig], other[trig], "description")
        other[cls]["relations"][0]["class"] = "NEAR"
        assert [d["field"] for d in an.differences(sol[cls], other[cls], "description")] == ["class"]
        short = {**sol[two], "relations": sol[two]["relations"][1:]}
        assert [(d["field"], d["b"]) for d in an.differences(sol[two], short, "description")] == [("relation", "")]
        for k in p.keys("main"):
            p.save("main", "kai", k, 0, "done", sol[k])
            assert not p.all_done()
            p.save("main", "julian", k, 0, "done", other[k], "I read it as near" if k == cls else "")
        assert p.all_done() and [c["key"] for c in p.compared() if not c["agreed"]] == [cls]
        assert p.export()["gold"] == {"agreed": 8, "resolved": 0, "open": 1}
        p.save("resolved", "", cls, 0, "done", sol[cls], origin="kai")
        try:
            p.save("main", "julian", cls, 1, "done", sol[cls])
            raise AssertionError("an answer was changed after the comparison had started")
        except an.ProjectError:
            pass
        assert p.export()["gold"] == {"agreed": 8, "resolved": 1, "open": 0}
        gold = an.read_jsonl(p.root / "export/gold.jsonl")
        kai = an.read_jsonl(p.root / "export/kai.jsonl")
        assert len(gold) == len(kai) == 9
        for g, a in zip(gold, kai):
            assert not g["violations"] and g["status"] == "ok"
            if g["level"] == "description":
                core = scoring.roles_vs_gold(a, g)["relations"]["core"]
                assert core[0] == len(g["relations"]) and core[1:] == [0, 0]
        first = next(g for g in gold if g["text"] == "2 miles east and 3 miles north of Salina")
        assert first["relations"][0]["distance"]["value"] == 2 and first["relations"][0]["direction"]["degrees"] == 90
        julian = next(r for r in an.read_jsonl(p.root / "export/julian.jsonl") if r["text"] == "just east of Enid")
        assert julian["note"] == "I read it as near" and julian["violations"] == ["r1: NEAR with a direction"]


def locref_annotators_stay_blind_and_nothing_leaves_the_computer() -> None:
    """Personal links: no answers of others, no comparison before everyone has finished, no outside address."""
    import tempfile

    from tornado_dataset.viewer.annotate import create_annotation_app
    with tempfile.TemporaryDirectory() as tmp:
        an, p = _annotation_project(tmp, practice=True)
        web = create_annotation_app(p).test_client()
        kai, julian, both = p.meta["annotators"]["kai"], p.meta["annotators"]["julian"], p.meta["coordinator"]
        assert web.get("/a/wrong/").status_code == web.get("/a/wrong/api/me").status_code == web.get("/").status_code == 404
        page = web.get(f"/a/{kai}/")
        policy = page.headers["Content-Security-Policy"]
        assert page.status_code == 200 and "default-src 'none'" in policy and "http" not in policy
        assert web.get(f"/a/{kai}/api/set/main").status_code == 403           # the practice comes first
        assert web.get(f"/a/{both}/api/compare").status_code == 403            # nobody has finished
        for kind in ("practice", "main"):
            for k in p.keys(kind):
                art, ref = p.find(kind, k)
                sol = an.practice_solution(art, ref)[0]
                r = web.post(f"/a/{kai}/api/save/{kind}", json={"key": k, "base": 0, "status": "done", "answer": sol})
                assert r.status_code == 200 and (kind == "main" or r.json["differences"] == []), r.json
        r = web.post(f"/a/{kai}/api/save/main", json={"key": k, "base": 0, "status": "done", "answer": sol})
        assert r.status_code == 409
        mine = web.get(f"/a/{julian}/api/me").get_data(as_text=True) + web.get(f"/a/{julian}/api/set/practice").get_data(as_text=True)
        assert '"kai"' not in mine and '"saved":null' in mine.replace(" ", "") and '"status"' not in mine
        assert '"solutions"' not in mine and '"why"' not in mine
        assert web.get(f"/a/{julian}/api/compare").status_code == 404
        assert web.post(f"/a/{julian}/api/save/resolved", json={}).status_code == 403
        p.articles["main"] = dict.fromkeys(f"doc:{i}" for i in range(20))     # two articles could fall in the same order by chance
        one, two = p.order("main", "kai"), p.order("main", "julian")
        assert one != two and sorted(one) == sorted(two) == sorted(p.articles["main"])
    static = Path(an.__file__).parents[1] / "viewer"
    for f in ("static/annotate.js", "static/annotate_roles.js", "static/annotate_places.js", "static/annotate_art.js",
              "static/annotate.css", "templates/annotate.html",
              "templates/annotate_nolink.html"):
        body = (static / f).read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
        assert "http://" not in body and "https://" not in body, f


def _marks(art, *skip):
    """The guide's marks of a practice or demo article, in the shape in which the form sends them."""
    return [{k: m[k] for k in ("start", "end", "text", "level", "usage", "category", "adjectival")}
            for m in art["gold"] if m["text"] not in skip]


def locref_marking_help_and_practice_follow_the_rules() -> None:
    """Practice and demo marks pass the form's own checks and carry a reason; no practice phrase stands in the help."""
    import json

    from tornado_dataset.locref import marking as mk
    from tornado_dataset.locref.annotation import read_jsonl
    from tornado_dataset.locref.datasets import TOPONYM_CATEGORIES, verify
    text = mk.GUIDE.read_text(encoding="utf-8")
    for path in (mk.PRACTICE, mk.DEMO):
        arts = read_jsonl(path)
        mk.MarkProject.check_articles(arts)
        for a in arts:
            assert not verify(a) and not mk.check_marks(a["text"], a["gold"]), a["doc_id"]
            for m in a["gold"] + a["not"]:
                assert a["text"][m["start"]:m["end"]] == m["text"] and (m["why"] or path == mk.DEMO), m["text"]
            assert path == mk.DEMO or not [m for m in a["gold"] if m["level"] == "description" and m["text"] in text]
    guide = json.loads(text)
    assert set(guide["kinds"]) == set(TOPONYM_CATEGORIES) and set(guide["stands"]) == set(mk.STANDS)
    # what the check says about each kind of mistake; only the first group stops an answer
    t = "The Joplin, Missouri, police met in Joplin near the Joplin High School in Moore. People. They hid at the west side of Moore."

    def m(words, level="toponym", nth=0, **k):
        at = -1
        for _ in range(nth + 1):
            at = t.index(words, at + 1)
        return {"start": at, "end": at + len(words), "text": words, "level": level, "adjectival": False,
                "usage": "literal" if level == "toponym" else None,
                "category": "admin_unit" if level == "toponym" else None, **k}

    def said(*marks):
        return [(p["look"], p["text"]) for p in mk.check_marks(t, list(marks))]
    school = m("Joplin High School", category="poi")
    for marks, look, words in (
            ([m("Joplin", nth=2), school], False, "overlap"),
            ([m("Joplin", category=None)], False, "no kind"),
            ([m("Joplin", usage="literal", adjectival=True)], False, "no kind or no meaning"),
            ([school, m("near the Joplin", "description")], False, "cuts the name"),
            ([m("Moore"), m("Moore", "description")], False, "only a name"),
            ([m(",")], False, "no letter"),
            ([], True, "Nothing is marked"),
            ([m("Joplin"), school], True, "“Joplin” is not marked here"),
            ([m("The Joplin")], True, "starts with"),
            ([m("People.")], True, "full stop"),
            ([m("Moore"), m("in Moore", "description")], True, "says no more than"),
            ([m("Moore", nth=1), m("at the west side of Moore", "description")], True, "starts with “at”"),
            ([m("Moore", nth=1), m("west side of Moore", "description")], True, "starts after “the”")):
        got = said(*marks)
        assert [x for x in got if x[0] is look and words in x[1]], (words, got)
        assert look or not [x for x in got if x[0]], got
    right = said(m("Moore"), m("Moore", nth=1), m("the west side of Moore", "description"))
    assert not right, right
    enid = next(a for a in read_jsonl(mk.PRACTICE) if a["text"].startswith("The Enid"))        # one clear hint, not two
    hints = mk.check_marks(enid["text"], [g for g in enid["gold"] if g["start"] != 4])
    assert len(hints) == 1 and "If the organisation acts" in hints[0]["text"], hints
    assert not mk.unmarked_again("a mobile home in MOBILE", [{"text": "Mobile", "start": 17, "end": 23}])


def locref_marks_are_compared_and_written_as_gold() -> None:
    """Two people's marks meet spot by spot; the export is scored for agreement and starts the project for the roles."""
    import copy
    import tempfile

    from tornado_dataset.locref import annotation as an
    from tornado_dataset.locref import marking as mk
    from tornado_dataset.locref.datasets import verify
    with tempfile.TemporaryDirectory() as tmp:
        p = mk.MarkProject.create(Path(tmp) / "p", mk.DEMO, ["kai", "julian"], False)
        assert isinstance(an.open_project(p.root), mk.MarkProject)
        try:
            an.Project(p.root)
            raise AssertionError("a project for marks was opened as one for roles")
        except an.ProjectError:
            pass
        one, two = p.keys("main")
        A = {d: _marks(p.articles["main"][d]) for d in (one, two)}
        B = copy.deepcopy(A)
        B[one] = [m for m in B[one] if m["text"] != "U.S. 60"]
        next(m for m in B[one] if m["text"] == "Lake Ponca")["category"] = "poi"
        next(m for m in B[one] if m["text"] == "Kay County")["usage"] = "literal"
        long = next(m for m in B[two] if m["text"].startswith("along the"))
        cut = long["text"].index(" south")
        long.update(end=long["start"] + cut, text=long["text"][:cut])
        for bad in ([{**A[one][0], "start": 1}], [{**A[one][0], "category": None}]):
            try:
                p.save("main", "kai", one, 0, "done", {"marks": bad, "passed": []})
                raise AssertionError("a wrong mark was accepted")
            except an.ProjectError:
                pass
        for d in (one, two):
            p.save("main", "kai", d, 0, "done", {"marks": A[d], "passed": []})
            p.save("main", "julian", d, 0, "done", {"marks": B[d], "passed": []})
        open_ = {c["key"]: c["differences"]["julian"] for c in p.compared() if not c["agreed"]}
        assert sorted(x for v in open_.values() for x in v) == ["found", "kind", "stands", "words"]
        assert p.export()["articles"] == 0
        for key in open_:
            _, spot = p.find("resolved", key)
            p.save("resolved", "", key, 0, "done", {"marks": spot["marks"]["kai"]}, origin="kai")
        far = next(m for m in A[two] if m["text"] == "Kansas")
        try:
            p.save("resolved", "", key, 1, "done", {"marks": [far]}, origin="marked again")
            raise AssertionError("a final mark somewhere else was accepted")
        except an.ProjectError:
            pass
        rep = p.export()
        assert rep["articles"] == 2 and rep["gold"]["open"] == 0 and rep["gold"]["resolved"] == 4 and not rep["problems"]
        gold = an.read_jsonl(p.root / "export/gold.jsonl")
        want = [(m["start"], m["end"], m["level"], m["category"], m["usage"]) for d in (one, two) for m in mk.ordered(A[d])]
        assert [(m["start"], m["end"], m["level"], m["category"], m["usage"]) for a in gold for m in a["gold"]] == want
        assert not [x for a in gold for x in verify(a)]
        roles = an.Project.create(Path(tmp) / "r", p.root / "export/gold.jsonl", ["kai"], False)
        assert len(roles.keys("main")) == sum(len(an.references_to_parse(a["gold"], True)) for a in gold) > 0


def locref_markers_see_no_marks_but_their_own() -> None:
    """Marks that come with the articles, the solutions and other people's marks never reach the page."""
    import tempfile

    from tornado_dataset.locref import marking as mk
    from tornado_dataset.viewer.annotate import create_annotation_app
    with tempfile.TemporaryDirectory() as tmp:
        p = mk.MarkProject.create(Path(tmp) / "p", mk.DEMO, ["kai", "julian"], True)
        web = create_annotation_app(p).test_client()
        kai, julian = p.meta["annotators"]["kai"], p.meta["annotators"]["julian"]
        def answer(link, kind):
            for d in p.keys(kind):
                r = web.post(f"/a/{link}/api/save/{kind}", json={"key": d, "base": 0, "status": "done", "answer": {
                    "marks": _marks(p.articles[kind][d]), "passed": ["names", "descriptions"]}})
                assert r.status_code == 200 and (kind == "main" or r.json["differences"] == []), r.json
        assert web.get(f"/a/{julian}/api/set/main").status_code == 403            # the practice comes first
        answer(kai, "practice")
        answer(kai, "main")
        for kind in ("practice", "main"):
            r = web.get(f"/a/{julian}/api/set/{kind}")
            seen = r.get_data(as_text=True) + web.get(f"/a/{julian}/api/me").get_data(as_text=True).replace('"not":[["', "")
            assert r.status_code == 200 and all(set(a) == {"title", "date", "text", "doc", "refs"} for a in r.json["articles"])
            assert not [w for w in ('"gold"', '"why"', '"not"', '"marks"', '"kai"') if w in seen]
            if kind == "practice":
                answer(julian, "practice")
        assert p.practice_score("kai")["same"] == p.practice_score("kai")["marks"] == 44
        assert web.get(f"/a/{p.meta['coordinator']}/api/compare").status_code == 403


for name, fn in [
    ("locref: published counting rules behave", locref_published_counting_rules_behave),
    ("locref: step table and runs without examples follow decision 35", locref_step_table_and_runs_follow_decision_35),
    ("locref: split modes follow Q8 and Gritta's folds", locref_split_modes_follow_q8_and_gritta_folds),
    ("locref: logistic stacker learns and cross-fits", locref_logreg_stacker_learns_and_cross_fits),
    ("locref: readout reorders and normalises", locref_readout_reorders_and_normalises),
    ("locref: reasoning traces are refused", locref_reasoning_traces_are_refused),
    ("locref: published scores table is well formed", locref_published_scores_table_is_well_formed),
    ("locref: NFC offsets round-trip", locref_nfc_offsets_round_trip),
    ("locref: gold repair is unique or dropped", locref_gold_repair_is_unique_or_dropped),
    ("locref: FGLOCTweet reader handles BIOES and duplicates", locref_fgloctweet_reader_handles_bioes_and_duplicates),
    ("locref: units view follows the FGLOCTweet definition", locref_units_view_follows_fgloctweet_definition),
    ("locref: member package runs on Python 3.7", locref_member_package_runs_on_python_37),
    ("locref: member commands parse in the member CLI", locref_member_commands_parse_in_the_member_cli),
    ("locref: member errors fail the run", locref_member_errors_fail_the_run),
    ("locref: member spans repair only normalised forms", locref_member_spans_repair_only_normalised_forms),
    ("locref: client refuses names without our prefix", locref_client_refuses_names_without_our_prefix),
    ("locref: token logprobs skip the end-of-turn token", locref_token_logprobs_skip_the_end_of_turn_token),
    ("locref: per-model template options; whitespace in the cache key", locref_per_model_template_options_and_whitespace_key),
    ("locref: GazPNE2 offsets map back from its ASCII text", locref_gazpne2_offsets_map_back_from_its_ascii_text),
    ("locref: GazPNE2 halves only pieces that are too long", locref_gazpne2_halves_only_pieces_that_are_too_long),
    ("locref: cut-off answers are not reused under a larger limit", locref_cut_off_answers_are_not_reused_under_a_larger_limit),
    ("locref: article metadata; no empty title/date lines in prompts", locref_article_metadata_and_empty_prompt_lines),
    ("locref: R1 macro bootstrap and ties", locref_r1_macro_bootstrap_and_ties),
    ("locref: R3 length cap", locref_r3_length_cap),
    ("locref: choices are made once for all models", locref_choices_are_made_once_for_all_models),
    ("locref: R3 few-shot checker", locref_r3_fewshot_checker),
    ("locref: screen subset is fixed and scorable", locref_screen_subset_is_fixed_and_scorable),
    ("locref: splits are seeded, disjoint, grouped", locref_splits_are_seeded_disjoint_and_grouped),
    ("locref: alignment is exact and monotone", locref_alignment_is_exact_and_monotone),
    ("locref: clean-up and vote follow decision 29", locref_clean_up_and_vote_follow_decision_29),
    ("locref: names follow the guidelines", locref_names_follow_the_guidelines),
    ("locref: the final test follows each dataset's definition",
     locref_final_test_is_scored_by_each_dataset_s_definition),
    ("locref: the new test set has two results", locref_new_test_set_has_two_results),
    ("locref: Harvey2017 addresses are whole", locref_harvey_addresses_are_whole),
    ("locref: confidence comes from the text tokens", locref_confidence_comes_from_the_text_tokens),
    ("locref: matching is one-to-one", locref_matching_is_one_to_one),
    ("locref: tests and corrections behave", locref_tests_and_corrections_behave),
    ("locref: isotonic calibration is monotone", locref_isotonic_is_monotone),
    ("locref: bearings are computed, not trusted", locref_bearings_are_computed_not_trusted),
    ("locref: role values are read from the words", locref_role_values_are_read_from_the_words),
    ("locref: two distances get their GBIF type", locref_two_distances_get_their_gbif_type),
    ("locref: role records are validated", locref_role_records_are_validated),
    ("locref: role prompt examples pass the checks", locref_role_prompt_examples_pass_the_checks),
    ("locref: role rule baseline and scores follow decisions 40, 43", locref_role_rule_baseline_and_scores_follow_decisions_40_43),
    ("locref: path roles follow decision 42", locref_path_roles_follow_decision_42),
    ("locref: annotation help and practice follow the schema", locref_annotation_help_and_practice_follow_the_schema),
    ("locref: annotation answers are never lost", locref_annotation_answers_are_never_lost),
    ("locref: annotations are compared and written as role records",
     locref_annotation_is_compared_and_written_as_role_records),
    ("locref: annotators stay blind, nothing leaves the computer",
     locref_annotators_stay_blind_and_nothing_leaves_the_computer),
    ("locref: marking help and practice follow the rules", locref_marking_help_and_practice_follow_the_rules),
    ("locref: marks are compared and written as gold", locref_marks_are_compared_and_written_as_gold),
    ("locref: markers see no marks but their own", locref_markers_see_no_marks_but_their_own),
]:
    check(name, fn)

# ── verdict ─────────────────────────────────────────────────────────────────
print()
if failures:
    print(f"{len(failures)} of {checks} checks FAILED\n")
    for failure in failures:
        print(f"  - {failure}")
    print("\nRe-run with --verbose for tracebacks.")
    sys.exit(1)
print(f"all {checks} checks passed — the environment is usable.")
print("No data was read; see HANDOVER.md for how to obtain data/.")
