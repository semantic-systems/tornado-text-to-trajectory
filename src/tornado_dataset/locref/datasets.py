"""Public datasets as one article format with exact character offsets (step 1, D2).

Every dataset is read into the same record (:func:`article`): the NFC text, its
metadata, and the gold spans in the study's vocabulary (``level``, ``usage``,
``category``) together with the dataset's own label (``source_type``), so a
mapping can always be checked against the original annotation.

**Offsets are verified, and repaired only where the repair is unambiguous.**
The exit criterion of phase 1 is that every gold span maps back to its exact
text. Three published files do not meet it as distributed (measured on the
pinned copies, 30 Nov 2026): every GeoVirus span is shifted by one character,
117 of 1,319 TR-News spans by 1–10 characters (19 articles), and five
GeoWebNews spans carry negative offsets. A span whose text is not at its stated
offset is moved to the nearest exact occurrence within ``REPAIR_WINDOW``
characters; a span with no such occurrence, or with two equally near ones, is
dropped. Every repair and every drop is counted per dataset and written to the
ingest report, so the reported gold totals can be reconciled with the survey's
dataset table.

**Each dataset keeps its own place definition** (guide §4). :data:`SCORING`
states, per dataset, which predictions are compared with its gold spans; the
scorer prints that mapping with every table.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Iterable

from .text import normalise

REPAIR_WINDOW = 20

# ── where each public dataset comes from (fetched by scripts/60_fetch_locref_data.py)
# LGL, GeoVirus and TR-News come from EUPEG (Wang & Hu 2019, guide §4).
# Measured 30 Nov 2026: EUPEG's lgl.xml and TR-News.xml are byte-identical
# to Gritta et al.'s copies; its GeoVirus.xml differs only by an XML
# declaration (same articles and spans). GeoVirus holds 229 articles: the 238
# <article> strings in the file include 9 empty, commented-out template records
# after </articles>, which an XML parser never sees — there are no duplicates.
# GeoWebNews is NOT taken from EUPEG: EUPEG's GWN.xml (5 Sep 2019) predates
# Gritta et al.'s commit 6947d46 (9 Nov 2019, "few character indices corrected"),
# and differs from it in exactly those six spans, five of them visibly truncated
# ("amaica Cancer Society", "Zimbabwe Tourism Authorit"). The corrected file is used.
EUPEG_REPO = "geoai-lab/EUPEG"
EUPEG_SHA = "97d5b6c74887fa3e7ab515899b625fc586e7ba5f"
GRITTA_REPO = "milangritta/Pragmatic-Guide-to-Geoparsing-Evaluation"
GRITTA_SHA = "6947d464da1904e5ce68e90ea906997eb02ea73f"
HARVEY_REPO = "geoai-lab/Geo-knowledge-guided-GPT-models-for-disaster-response"
HARVEY_SHA = "de6fadaa73784fbaeeebf6ed8b1919faf73a839c"
HUMSET_REPO = "jian01/llm-fair-geolocation-extraction-WWW2026"
HUMSET_SHA = "6dee1dbc16097c87de7da32b38363582dfca6ee2"


def _gh(repo: str, sha: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{sha}/{path}"


SOURCES: dict[str, dict[str, Any]] = {
    "lgl": {"url": _gh(EUPEG_REPO, EUPEG_SHA, "corpora/lgl.xml"), "file": "eupeg/lgl.xml",
            "sha256": "d251018853e8d0f7f8bf49ca6e042418a26f4718f85e1e5393a5b4ef9ae5f007",
            "licence": "as distributed in EUPEG (GPL-3.0 repository licence)"},
    "geovirus": {"url": _gh(EUPEG_REPO, EUPEG_SHA, "corpora/GeoVirus.xml"),
                 "file": "eupeg/GeoVirus.xml",
                 "sha256": "06a77cb97f8c36bed47717f49571cbe465d5d61a0995cafa8a5d798c8f47c986",
                 "licence": "WikiNews CC BY 2.5; EUPEG repository GPL-3.0"},
    "trnews": {"url": _gh(EUPEG_REPO, EUPEG_SHA, "corpora/TR-News.xml"),
               "file": "eupeg/TR-News.xml",
               "sha256": "a1b256661e16b51fa02e7d617dc131e01237dd252872cf13fe92b0d26f5823e5",
               "licence": "as distributed in EUPEG (GPL-3.0 repository licence)"},
    "geowebnews": {"url": _gh(GRITTA_REPO, GRITTA_SHA, "data/GWN.xml"), "file": "gritta/GWN.xml",
                   "sha256": "655fcf2abe9f2d12627bd22908c3675920f00d2a02ab30950a3faa68a345d687",
                   "licence": "CC BY 4.0 (Cambridge repository record); repository GPL-3.0"},
    "harvey2017": {"url": _gh(HARVEY_REPO, HARVEY_SHA, "data/tweetTextAndAnnotation_combined.txt"),
                   "file": "harvey2017/tweetTextAndAnnotation_combined.txt",
                   "sha256": "6b25f0d3a0461c35a4807952e14b455623f349738cd50986eac7c8e9419d124a",
                   "licence": "GPL-3.0 (repository)"},
    "humset467": {"url": _gh(HUMSET_REPO, HUMSET_SHA, "data/tagged/gt_filtered_v2.json"),
                  "file": "humset467/gt_filtered_v2.json",
                  "sha256": "ab20a2caa154f54161675e2ecc89c347be85423752fbe474a55ae3facd9e3eb3",
                  "licence": "no licence in the repository: used, not redistributed (guide §4)"},
    "gandr": {"url": "https://zenodo.org/api/records/15612556/files/gandr.json/content",
              "file": "gandr/gandr.json",
              "sha256": "05d4579e642a091d3e4f409de6cb592903ecd615cc99b29f0603e21257008529",
              "licence": "CC BY 4.0"},
    # Placed by hand (no stable download URL); checksum of the copy inspected 1 Dec 2026.
    "fgloctweet": {"url": None, "file": "fgloctweet/full_copus_FGLOCTweet.txt",
                   "sha256": "184c8fd12f8881dabc1f9c00004144ab7c4d1a86d4edd8df63f743d15f8c9d78",
                   "licence": "CC BY-NC-ND 3.0 ES — download by hand from "
                              "https://ruja.ujaen.es/items/244f1823-1a6b-404e-962d-7f2dcc5f81de"},
}

# ── the study's category vocabulary (guide §5 breakdown; extractor schema) ──
TOPONYM_CATEGORIES = ("admin_unit", "traffic_way", "natural_feature", "poi", "address",
                      "postal_code", "highway_exit", "other")
DESCRIPTION_CATEGORIES = ("intersection", "road_segment", "multiple_areas", "offset",
                          "direction", "proximity", "between", "part_of", "path", "other")

# Harvey2017 categories (Hu & Wang 2021): which are toponyms and which are
# location descriptions under D1. Intersections, road segments and multiple
# areas are descriptions; house-number addresses and highway exits are
# fine-grained toponyms.
HARVEY_CATEGORIES = {
    "C1": ("toponym", "address"), "C2": ("toponym", "traffic_way"),
    "C3": ("toponym", "traffic_way"), "C4": ("toponym", "highway_exit"),
    "C5": ("description", "intersection"), "C6": ("toponym", "natural_feature"),
    "C7": ("toponym", "poi"), "C8": ("toponym", "poi"), "C9": ("toponym", "admin_unit"),
    "C10": ("description", "multiple_areas"), "C11": ("description", "road_segment"),
}

# GeoWebNews types (Gritta et al. 2020, pragmatic taxonomy) → study vocabulary.
# Literal toponyms: Literal, Mixed, Coercion, Embedded_Literal, Literal_Modifier.
# Associative: Metonymic, Demonym, Non_Literal_Modifier, Embedded_Non_Lit,
# Homonym, Language. Location expressions and non-toponyms are not toponyms.
# Mixed and Coercion count as literal, as ambiguous readings do under D1.
GWN_TYPES = {
    "Literal": ("toponym", "literal"), "Mixed": ("toponym", "literal"),
    "Coercion": ("toponym", "literal"), "Embedded_Literal": ("toponym", "literal"),
    "Literal_Modifier": ("toponym", "literal"),
    "Metonymic": ("toponym", "associative"), "Demonym": ("toponym", "associative"),
    "Non_Literal_Modifier": ("toponym", "associative"),
    "Embedded_Non_Lit": ("toponym", "associative"), "Homonym": ("toponym", "associative"),
    "Language": ("toponym", "associative"),
    "Literal_Expression": ("expression", "literal"),
    "Non_Lit_Expression": ("expression", "associative"),
    "Non_Toponym": ("non_toponym", None),
}
GWN_ADJECTIVAL = {"Demonym", "Language"}


@dataclass(frozen=True)
class Scoring:
    """Which predictions a dataset's gold spans are compared with (guide §4).

    view:      "toponyms" (every accepted toponym, nested ones included),
               "descriptions", "outermost" (descriptions plus the toponyms no
               accepted description contains) or "units" (outermost, but a
               description whose category is not in ``whole_categories`` is
               replaced by the toponyms it contains; a description with none is
               kept whole, so it still counts as a prediction).
    usage:     "all" or "literal" — predictions kept by usage label.
    adjectival: keep adjectival forms ("American") — only where the dataset
               annotates them.
    gold_levels: gold levels that count.
    partial_gold: only one span per article is annotated (GANDR): the score is
               accuracy, the share of annotated spans recognised; precision is
               undefined.
    whole_categories: description categories kept whole under view "units".
    whole_if_single: categories also kept whole under "units" when they hold exactly one
               accepted toponym and none of ``outside_words`` (a marker plus one name:
               "southbound I-91", "east coast of Honshu").
    outside_words: relation words a dataset leaves outside its spans ("on US-60").
    whole_addresses: an address is one span with the city, state and postal code after it.
    ignore_final_stop: a full stop at the end of a span does not count.
    drop_categories: categories the dataset does not annotate.
    source:    where the mapping comes from; printed under every table.
    """

    view: str
    usage: str = "all"
    adjectival: bool = False
    gold_levels: tuple[str, ...] = ("toponym",)
    gold_usage: str = "all"
    partial_gold: bool = False
    source: str = ""
    drop_categories: tuple[str, ...] = ()
    whole_categories: tuple[str, ...] = ()
    whole_if_single: tuple[str, ...] = ()
    outside_words: tuple[str, ...] = ()
    whole_addresses: bool = False
    ignore_final_stop: bool = False

    def trim(self, text: str, span: tuple[int, int]) -> tuple[int, int]:
        a, b = span
        return (a, b - 1) if self.ignore_final_stop and text[b - 1:b] == "." else (a, b)


SCORING: dict[str, Scoring] = {
    "lgl": Scoring("toponyms", "all", adjectival=True,
                   source="Gritta et al. 2020, §2.1: LGL has some adjectival forms and demonyms as "
                          "ordinary toponyms and does not distinguish usage; guide §4."),
    "geovirus": Scoring("toponyms", "all", adjectival=False,
                        drop_categories=("poi", "traffic_way", "address", "postal_code", "highway_exit"),
                        source="Gritta et al. 2018, §4.3: buildings, POIs, street names and rivers are not "
                               "annotated (rivers stay: our category holds other natural features too); "
                               "Gritta et al. 2020, §4.6: no adjectival toponyms."),
    "trnews": Scoring("toponyms", "all", adjectival=True,
                      source="Gritta et al. 2020, §2.1: adjectival toponyms, facilities and place names "
                             "inside other names are annotated, and usage is not distinguished; demonyms "
                             "and languages are not, but our output has one flag for all of them."),
    "geowebnews": Scoring("toponyms", "all", adjectival=True,
                          source="GWN type → literal/associative mapping after Gritta et al. 2020 "
                                 "(GWN_TYPES)."),
    "harvey2017": Scoring("units", "all", adjectival=False,
                          gold_levels=("toponym", "description"),
                          whole_categories=("intersection", "multiple_areas", "road_segment"),
                          whole_addresses=True, ignore_final_stop=True,
                          source="Hu et al. 2023, Table 1 (LOCREF.md decision 29): an address is one unit "
                                 "with its city, state and postal code (C1); intersections (C5), multiple "
                                 "areas (C10) and road segments (C11) are kept whole; everything else is a "
                                 "name without 'near', 'downtown' or 'area'. Final full stops are annotated "
                                 "inconsistently and do not count."),
    "humset467": Scoring("outermost", "literal", adjectival=False,
                         gold_levels=("reference",),
                         source="HumSet-467 spans include modifiers and lists ('central Mali'); "
                                "scored against outermost literal references."),
    "gandr": Scoring("descriptions", "all", adjectival=False, gold_levels=("description",),
                     partial_gold=True),
    "fgloctweet": Scoring("units", "all", adjectival=False, gold_levels=("reference",),
                          whole_categories=("offset", "direction"),
                          # Movement and part markers sit inside FGLOCTweet spans ("M1
                          # northbound", "RT 1 NB": 160 spans; "coast of Guatemala",
                          # "Northern Luzon"), but "along", "on", "near", "at", "between"
                          # never do (0 spans; 257 spans follow "along/on/up/down").
                          whole_if_single=("path", "part_of"),
                          outside_words=("along", "on", "up", "down", "near", "at", "in",
                                         "between", "by", "via", "through", "across"),
                          source="FGLOCTweet's unit (Fernández-Martínez 2022, §3 and Fig. 1): one "
                                 "proper-noun reference with an optional distance, direction, "
                                 "movement or time marker ('16 KM ESE of Shimoda', 'south of "
                                 "Madrid'); lists, hierarchies and intersections are separate "
                                 "references (Table 1: '48 St' and '32 Ave NE'). So offset and "
                                 "direction descriptions are kept whole and every other "
                                 "description is scored through its toponyms, except a path or part-of "
                                 "description with one name and a marker inside FGLOCTweet's "
                                 "spans ('southbound I-91'). Gold is LORE "
                                 "output revised by hand, no agreement reported."),
    # The new news test set: names and descriptions are two results (decision 49).
    "test": Scoring("toponyms", "all", adjectival=True,
                    source="Recognition guidelines v1.0: every place name counts, also inside a "
                           "description, whatever it stands for, peoples and adjectives included."),
    "test-descriptions": Scoring("descriptions", "all", gold_levels=("description",),
                                 source="Recognition guidelines v1.0: the whole phrase. The NER members "
                                        "find names only, so they have no row here."),
}

# Results that are scored on the articles and outputs of another dataset, beside its main result.
SAME_ARTICLES = {"test-descriptions": "test"}


def results_of(dataset: str) -> list[str]:
    """The keys of SCORING under which ``dataset`` is reported; one each, two for the new test set."""
    return [dataset, *(k for k, v in SAME_ARTICLES.items() if v == dataset)]


# Which part of each dataset is held out is set by ``[splits.mode]`` (splits.py, Q8).

# Members trained on a dataset, which therefore never vote on it in development
# (their single-member score is still reported, marked). nLORE was built and
# evaluated on FGLOCTweet (Fernández-Martínez 2022, §4; Fernández-Martínez and
# Periñán-Pascual 2021b), so its FGLOCTweet output would inflate member selection,
# weights and calibration.
TRAINED_ON: dict[str, tuple[str, ...]] = {"fgloctweet": ("nlore",)}


def members_for(dataset: str, members: Iterable[str]) -> list[str]:
    """The members allowed to vote on ``dataset`` (those not trained on it)."""
    return [m for m in members if m not in TRAINED_ON.get(dataset, ())]


# ── record construction ────────────────────────────────────────────────────
@dataclass
class IngestStats:
    dataset: str
    articles: int = 0
    gold: int = 0
    exact: int = 0
    repaired: int = 0
    dropped: int = 0
    nfc_changed: int = 0
    repair_shifts: dict[int, int] = field(default_factory=dict)
    dropped_examples: list[dict[str, Any]] = field(default_factory=list)
    with_title: int = 0
    with_date: int = 0
    date_unparsed: int = 0                     # a date value that is not a calendar day (kept raw)
    date_unparsed_examples: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items()}


def _repair(text: str, start: int, end: int, phrase: str) -> tuple[int, int] | None:
    """Nearest exact occurrence of ``phrase`` around the stated offset, if unique."""
    if 0 <= start <= end <= len(text) and text[start:end] == phrase:
        return start, end
    if not phrase:
        return None
    best: list[int] = []
    for d in range(1, REPAIR_WINDOW + 1):
        for s in (start - d, start + d):
            if 0 <= s and text[s:s + len(phrase)] == phrase:
                best.append(s)
        if best:
            break
    if len(best) != 1:
        return None
    return best[0], best[0] + len(phrase)


# Field names under which a source may hold an article's title and date, in order of
# preference. Every reader looks its fields up through `metadata`, so a new dataset whose
# records use any of these names gets its title and date without a reader change.
TITLE_FIELDS = ("title", "headline", "heading", "head", "subject")
DATE_FIELDS = ("date", "pub_date", "publish_date", "publication_date", "published",
               "published_at", "pubdate", "datePublished", "created_at", "timestamp",
               "dltime")                      # dltime: LGL/TR-News download time (61b)
_MONTH_NAME_FORMATS = ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%B %d %Y",
                       "%b. %d, %Y", "%A, %B %d, %Y")


def metadata(get: Callable[[str], Any]) -> dict[str, Any]:
    """Title and date of one source record, from the first field name that has a value.

    ``get`` reads a field (``record.get`` for JSON, ``element.findtext`` for XML). The field the
    date came from is kept as ``date_field``, so a download time is never mistaken for a
    publication date later."""
    out: dict[str, Any] = {}
    for name in TITLE_FIELDS:
        v = get(name)
        if v is not None and str(v).strip():
            out["title"] = v
            break
    for name in DATE_FIELDS:
        v = get(name)
        if v is not None and str(v).strip():
            out["date"], out["date_field"] = v, name
            break
    return out


def clean_title(value: Any) -> str:
    """NFC, whitespace (also line breaks) collapsed to single spaces, stripped."""
    if value is None:
        return ""
    return " ".join(unicodedata.normalize("NFC", str(value)).split())


def iso_date(value: Any) -> str:
    """The calendar day of a source date as YYYY-MM-DD, or "" if it is not unambiguous.

    Accepts date and datetime objects, ISO 8601 with or without time and time zone
    ("2009-03-20 12:24:52.002364-05"), YYYYMMDD, YYYY/MM/DD, RFC 2822 ("Tue, 20 Mar 2009
    12:00:00 GMT"), month names ("March 20, 2009", "20 Mar 2009") and Unix time in seconds
    or milliseconds. The day is the one written in the source: no time zone is converted.
    Numeric day/month orders ("03/04/2019") are ambiguous and give "". Years outside
    1900-2100 give ""."""
    if value is None:
        return ""
    if isinstance(value, dt.datetime):
        d = value.date()
    elif isinstance(value, dt.date):
        d = value
    else:
        s = " ".join(str(value).split())
        d = None
        if re.fullmatch(r"\d{10}(\d{3})?(\.\d+)?", s):                  # Unix time
            sec = float(s) / (1000 if len(s.split(".")[0]) == 13 else 1)
            d = dt.datetime.fromtimestamp(sec, tz=dt.timezone.utc).date()
        else:
            m = (re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:$|[T\s])", s)
                 or re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
                 or re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", s))
            if m:
                try:
                    d = dt.date(*map(int, m.groups()))
                except ValueError:
                    return ""
            else:
                try:
                    d = parsedate_to_datetime(s).date()
                except (TypeError, ValueError, IndexError):
                    for fmt in _MONTH_NAME_FORMATS:
                        try:
                            d = dt.datetime.strptime(s, fmt).date()
                            break
                        except ValueError:
                            continue
        if d is None:
            return ""
    return d.isoformat() if 1900 <= d.year <= 2100 else ""


def article(dataset: str, doc_id: str, text: str, gold: Iterable[dict[str, Any]],
            stats: IngestStats, **meta: Any) -> dict[str, Any]:
    """Build one article record: NFC text, mapped and verified gold spans."""
    norm, omap = normalise(text)
    if not omap.identity:
        stats.nfc_changed += 1
    spans = []
    for k, g in enumerate(gold):
        stats.gold += 1
        fixed = _repair(text, g["start"], g["end"], g["text"])
        if fixed is None:
            stats.dropped += 1
            if len(stats.dropped_examples) < 20:
                stats.dropped_examples.append({"doc_id": doc_id, **{x: g[x] for x in
                                                                     ("start", "end", "text")}})
            continue
        if fixed != (g["start"], g["end"]):
            stats.repaired += 1
            shift = fixed[0] - g["start"]
            stats.repair_shifts[shift] = stats.repair_shifts.get(shift, 0) + 1
        else:
            stats.exact += 1
        s, e = omap.to_norm(*fixed)
        rec = {"id": f"g{k}", "start": s, "end": e, "text": norm[s:e],
               "level": g.get("level", "toponym"), "usage": g.get("usage"),
               "category": g.get("category"), "adjectival": bool(g.get("adjectival", False)),
               "source_type": g.get("source_type"), "attrs": g.get("attrs", {})}
        spans.append(rec)
    spans.sort(key=lambda r: (r["start"], -r["end"]))
    stats.articles += 1
    title = clean_title(meta.pop("title", None))
    raw_date = meta.pop("date", None)
    date = iso_date(raw_date)
    stats.with_title += bool(title)
    stats.with_date += bool(date)
    if not date and raw_date not in (None, "") and str(raw_date).strip():
        stats.date_unparsed += 1
        meta["date_raw"] = str(raw_date)
        if len(stats.date_unparsed_examples) < 10:
            stats.date_unparsed_examples.append(str(raw_date)[:80])
    meta = {k: v for k, v in meta.items() if v is not None}
    rec = {"doc_id": f"{dataset}:{doc_id}", "dataset": dataset, "text": norm,
           "title": title, "date": date,
           "source": str(meta.pop("source", "") or ""), "url": str(meta.pop("url", "") or ""),
           "meta": meta, "gold": spans}
    if not omap.identity:
        rec["text_original"] = text
    return rec


def verify(rec: dict[str, Any]) -> list[str]:
    """Problems with one record; an empty list means every gold span is exact."""
    out = []
    for g in rec["gold"]:
        if rec["text"][g["start"]:g["end"]] != g["text"]:
            out.append(f"{rec['doc_id']} {g['id']}: offset text differs")
        if not (0 <= g["start"] < g["end"] <= len(rec["text"])):
            out.append(f"{rec['doc_id']} {g['id']}: offsets out of range")
    return out


# ── readers ────────────────────────────────────────────────────────────────
def _xml_text(el: ET.Element | None) -> str:
    return "" if el is None or el.text is None else el.text


def read_lgl_like(path: Path, dataset: str) -> tuple[list[dict], IngestStats]:
    """LGL and TR-News share one XML layout (docid, title, text, toponyms)."""
    stats = IngestStats(dataset)
    out = []
    root = ET.parse(path).getroot()
    for i, a in enumerate(root.findall("article")):
        text = _xml_text(a.find("text"))
        gold = []
        for t in a.iter("toponym"):
            gold.append({"start": int(t.findtext("start")), "end": int(t.findtext("end")),
                         "text": t.findtext("phrase") or "", "level": "toponym",
                         "source_type": "toponym",
                         "attrs": {"geonameid": (t.find("gaztag").get("geonameid")
                                                 if t.find("gaztag") is not None else None)}})
        doc_id = a.get("docid") or f"{i:04d}"
        out.append(article(dataset, doc_id, text, gold, stats,
                           **metadata(a.findtext),
                           source=(a.findtext("domain") or "").strip(),
                           url=(a.findtext("url") or "").strip()))
    return out, stats


def read_geovirus(path: Path) -> tuple[list[dict], IngestStats]:
    stats = IngestStats("geovirus")
    out = []
    root = ET.parse(path).getroot()
    for i, a in enumerate(root.findall("article")):
        text = _xml_text(a.find("text"))
        gold = [{"start": int(l.findtext("start")), "end": int(l.findtext("end")),
                 "text": l.findtext("name") or "", "level": "toponym",
                 "source_type": "location", "attrs": {"page": l.findtext("page")}}
                for l in a.iter("location")]
        out.append(article("geovirus", f"{i:04d}", text, gold, stats, **metadata(a.findtext),
                           url=(a.findtext("source") or "").strip(), source="wikinews"))
    return out, stats


def read_geowebnews(path: Path) -> tuple[list[dict], IngestStats]:
    stats = IngestStats("geowebnews")
    out = []
    root = ET.parse(path).getroot()
    for a in root.findall("article"):
        text = _xml_text(a.find("text"))
        gold = []
        for t in a.iter("toponym"):
            typ = t.findtext("type") or ""
            level, usage = GWN_TYPES.get(typ, ("unknown", None))
            gold.append({"start": int(t.findtext("start")), "end": int(t.findtext("end")),
                         "text": t.findtext("extractedName") or "", "level": level,
                         "usage": usage, "adjectival": typ in GWN_ADJECTIVAL
                         or (t.findtext("modifierType") == "Adjective"),
                         "source_type": typ,
                         "attrs": {"modifierType": t.findtext("modifierType") or "",
                                   "nonLocational": t.findtext("nonLocational") or ""}})
        out.append(article("geowebnews", a.get("file"), text, gold, stats, **metadata(a.findtext),
                           url=(a.findtext("link") or "").strip()))
    return out, stats


def read_harvey(path: Path) -> tuple[list[dict], IngestStats]:
    stats = IngestStats("harvey2017")
    out = []
    lines = path.read_text(encoding="utf-8").split("\n")
    if not lines[0].startswith("tweetFileID||"):
        raise ValueError(f"{path}: unexpected header {lines[0][:60]!r}")
    for line in lines[1:]:
        if not line.strip():
            continue
        fid, text, ann = line.split("||")
        gold = []
        for x in json.loads(ann):
            level, cat = HARVEY_CATEGORIES[x["locationCate"]]
            gold.append({"start": x["startIndex"], "end": x["endIndex"], "text": x["locationDesc"],
                         "level": level, "category": cat, "source_type": x["locationCate"]})
        out.append(article("harvey2017", fid.removesuffix(".txt"), text, gold, stats,
                           source="twitter"))
    return out, stats


def read_humset(path: Path) -> tuple[list[dict], IngestStats]:
    stats = IngestStats("humset467")
    out = []
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in sorted(data, key=lambda k: int(k) if str(k).isdigit() else k):
        doc = data[key]
        gold = [{"start": t["start"], "end": t["end"], "text": t["text"], "level": "reference",
                 "usage": "literal", "source_type": "literal_toponym"} for t in doc["tags"]]
        out.append(article("humset467", str(key), doc["text"], gold, stats, **metadata(doc.get)))
    return out, stats


_BOLD = re.compile(r"\*\*")


def read_gandr(path: Path) -> tuple[list[dict], IngestStats]:
    """GANDR: one annotated description per synthetic report (silver, exact by construction).

    All markdown bold markers are removed (guide §4 asks for the bold around the
    description; removing every ``**`` also leaves no other formatting cue). The
    gold span is the occurrence of ``locative_expression`` that was bold in the
    report; where it was not bold verbatim, the first occurrence; where it does
    not occur at all, the report is kept without a gold span and counted.
    """
    stats = IngestStats("gandr")
    out = []
    data = json.loads(path.read_text(encoding="utf-8"))
    anchors = {"bold": 0, "first": 0, "absent": 0, "multiple": 0}
    for i, r in enumerate(data):
        raw = r["disaster_news_article"]
        le = r["locative_expression"]
        # Map positions in the bold-free text while finding the bold occurrence.
        text = _BOLD.sub("", raw)
        start = None
        bold_at = raw.find("**" + le + "**")
        if bold_at >= 0:
            start = len(_BOLD.sub("", raw[:bold_at]))
            anchors["bold"] += 1
        elif le in text:
            start = text.find(le)
            anchors["first"] += 1
        else:
            anchors["absent"] += 1
        if text.count(le) > 1:
            anchors["multiple"] += 1
        rel = r["spatial_relation"]
        attrs = {"relation": rel, "landmark": r["landmark_name"],
                 "landmark_2": r.get("between_landmark_2"),
                 "distance_m": r.get("distance_to_landmark"), "azimuth": r.get("azimuth"),
                 "landmark_feature_code": r.get("landmark_feature_code"),
                 "occurrences": [m.start() for m in re.finditer(re.escape(le), text)],
                 "gandr_index": i}
        gold = [] if start is None else [{"start": start, "end": start + len(le), "text": le,
                                          "level": "description", "category": (
                                              "between" if rel == "between" else
                                              "proximity" if rel == "near" else "offset"),
                                          "source_type": rel, "attrs": attrs}]
        out.append(article("gandr", f"{i:04d}", text, gold, stats, **metadata(r.get),
                           hazard=r.get("natural_disaster"), gandr_anchor=(
                               "bold" if bold_at >= 0 else "first" if start is not None else "absent")))
    stats.repair_shifts = {}
    stats.dropped_examples.append({"anchors": anchors})
    return out, stats


FGLOC_TAGS = {"B_LOCATION", "M_LOCATION", "E_LOCATION", "S_LOCATION", "O"}


def read_fgloctweet(path: Path) -> tuple[list[dict], IngestStats]:
    """FGLOCTweet: one token per line, tab-separated, BIOES tags in the last field.

    Format of the pinned copy (inspected 1 Dec 2026): CRLF lines, a blank line
    between tweets, fields ``token  POS  f1  f2  f3  tag``; 1,063 tweets carry one
    numeric field fewer, and one row has four fields (a damaged character swallowed
    a tab), so the token is always the first field and the tag the last. There is
    no tweet id and no original text, so:

    * the text is the tokens joined by single spaces (no detokenisation is
      attempted, so nothing is guessed), and offsets refer to that text;
    * ``doc_id`` is the tweet's position in the file (five digits, counted before
      duplicates are removed, so ids stay stable).

    The file is not valid UTF-8: 21 bytes in 14 tokens are remains of characters
    the distribution already replaced by "?" ("Petr?\x83??polis"). It is decoded as
    Latin-1, which keeps every byte, and the affected tweets are counted.

    BIOES is read leniently, as conlleval does: B or S opens a span; M or E with no
    open span opens one; E or S closes it; O, B or S while a span is open closes
    the open span at the previous token. Each such repair is counted (15 in the
    pinned copy). Exact duplicate tweets (same tokens; 89 copies of 24 texts,
    mostly "user … url") are dropped, keeping the first, so a duplicate cannot sit
    on both sides of a split; a duplicate whose tags differ is counted.
    """
    stats = IngestStats("fgloctweet")
    raw = path.read_bytes()
    text_all = raw.decode("latin-1")
    tweets: list[list[list[str]]] = []
    cur: list[list[str]] = []
    for line in text_all.replace("\r\n", "\n").split("\n"):
        if not line.strip():
            if cur:
                tweets.append(cur)
                cur = []
            continue
        cur.append(line.split("\t"))
    if cur:
        tweets.append(cur)

    notes = {"tweets_in_file": len(tweets), "rows_not_6_fields": 0, "bioes_repairs": 0,
             "duplicates_dropped": 0, "duplicates_with_other_tags": 0,
             "tweets_with_damaged_bytes": 0}
    seen: dict[str, tuple[str, ...]] = {}
    out = []
    for i, rows in enumerate(tweets):
        tokens = [r[0] for r in rows]
        tags = [r[-1].strip() for r in rows]
        notes["rows_not_6_fields"] += sum(1 for r in rows if len(r) != 6)
        unknown = set(tags) - FGLOC_TAGS
        if unknown:
            raise ValueError(f"{path}: tweet {i}: unknown tags {sorted(unknown)}")
        text = " ".join(tokens)
        if text in seen:
            notes["duplicates_dropped"] += 1
            if seen[text] != tuple(tags):
                notes["duplicates_with_other_tags"] += 1
            continue
        seen[text] = tuple(tags)
        if any(ord(c) > 127 for c in text):
            notes["tweets_with_damaged_bytes"] += 1

        starts, pos = [], 0
        for t in tokens:
            starts.append(pos)
            pos += len(t) + 1
        spans: list[tuple[int, int]] = []
        open_at: int | None = None

        def close(last: int) -> None:
            spans.append((starts[open_at], starts[last] + len(tokens[last])))

        for k, tag in enumerate(tags):
            p = tag[0]
            if open_at is not None and p in "OBS":
                notes["bioes_repairs"] += 1
                close(k - 1)
                open_at = None
            if p in "BS" or (p in "ME" and open_at is None):
                if p in "ME":
                    notes["bioes_repairs"] += 1
                open_at = k
            if p in "ES":
                close(k)
                open_at = None
        if open_at is not None:
            notes["bioes_repairs"] += 1
            close(len(tokens) - 1)

        gold = [{"start": s, "end": e, "text": text[s:e], "level": "reference",
                 "usage": None, "source_type": "LOCATION"} for s, e in spans]
        out.append(article("fgloctweet", f"{i:05d}", text, gold, stats, source="twitter"))
    stats.dropped_examples.append({"format": notes})
    return out, stats


READERS: dict[str, Callable[[Path], tuple[list[dict], IngestStats]]] = {
    "lgl": lambda p: read_lgl_like(p, "lgl"),
    "trnews": lambda p: read_lgl_like(p, "trnews"),
    "geovirus": read_geovirus,
    "geowebnews": read_geowebnews,
    "harvey2017": read_harvey,
    "humset467": read_humset,
    "gandr": read_gandr,
    "fgloctweet": read_fgloctweet,
}


def read(dataset: str, raw_dir: Path) -> tuple[list[dict], IngestStats]:
    path = raw_dir / SOURCES[dataset]["file"]
    if not path.exists():
        raise FileNotFoundError(f"{path} — run scripts/60_fetch_locref_data.py "
                                f"(or place {dataset} there by hand)")
    return READERS[dataset](path)


# ── JSONL helpers ──────────────────────────────────────────────────────────
def write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    tmp.replace(path)
    return n


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]
