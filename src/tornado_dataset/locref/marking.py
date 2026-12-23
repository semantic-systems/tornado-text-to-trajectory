"""Marking the places of an article by hand: rules, comparison and export (guidelines v1.0, decision 48).

The step before the roles. An annotator reads an article without any marks, marks every place name
(level ``toponym``), then every location description. Storage, links, practice, comparison and
export are those of :mod:`.annotation`; only the task differs, so a project of this kind has one
answer per article: ``{"marks": [{start, end, text, level, usage, category, adjectival}], "passed": [steps]}``.

* **Nothing is suggested.** The form shows the plain text. No system's output goes into it, because
  the test set must not favour the system it tests.
* **What is computed.** Which names stand inside a description follows from the positions. The
  category of a description is not asked: step 7 records its relation class.
* **Two people** are compared spot by spot: a spot is a group of marks of one level that touch each
  other. Marks that are the same count as agreed, every other spot needs a final decision.
* **Export**: step-1 articles with ``gold``. They can be scored with ``66_score_locref.py agreement``
  and are the input of a project for the roles.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from .annotation import Project, ProjectError, view
from .datasets import TOPONYM_CATEGORIES
from .settings import RESOURCES

FORM_VERSION = "4"                       # raise it when a question, its order or its help text changes
GUIDELINES = "recognition guidelines v1.0"
GUIDE = RESOURCES / "annotation/places_guide_v1.json"
PRACTICE = RESOURCES / "annotation/places_practice_v1.jsonl"
DEMO = RESOURCES / "annotation/places_demo_v1.jsonl"
LEVELS = ("toponym", "description")
STEP = {"toponym": "names", "description": "descriptions"}
# What a name stands for → usage and adjectival. Peoples, languages and adjectives are associative,
# as in GeoWebNews (types Demonym and Language).
STANDS = {"place": ("literal", False), "other": ("associative", False), "people": ("associative", True)}
_EDGE = re.compile(r"(?:the|an?)\s", re.I)
_ONLY_IN = re.compile(r"(?:in|at|to|from|into|through)\s+", re.I)
# "at the corner of …": the description starts after "at"; not so in "in front of" or "at least 3 miles"
_BEFORE = re.compile(r"(?:at|in|on)\s+(?!(?:front|top|between|back|line|least|most|and|or)\b)", re.I)
_SHORT = re.compile(r"(?:\b\w|\b(?:St|Ave|Rd|Hwy|Mt|Ft|Dr|Blvd|Rte|Ln|Pkwy|Co|Ala|Ariz|Ark|Calif|Colo|Conn|Del|Fla|Ga|Ill|Ind|Kans?|"
                    r"Ky|La|Md|Mass|Mich|Minn|Miss|Mo|Mont|Nebr?|Nev|Okla|Ore|Pa|Tenn|Tex|Va|Vt|Wash|Wis|Wyo))\.$")


def ordered(marks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(marks, key=lambda m: (m["start"], -m["end"], m["level"]))


def labels(m: dict[str, Any]) -> tuple:
    return (m.get("category"), m.get("usage"), bool(m.get("adjectival")))


def labelled(m: dict[str, Any]) -> bool:
    if m["level"] == "description":
        return True
    return m.get("category") in TOPONYM_CATEGORIES and labels(m)[1:] in STANDS.values()


def _around(text: str, a: int, b: int) -> bool:
    """True if text[a:b] is not part of a longer word."""
    return not (a and text[a - 1].isalnum() and text[a].isalnum()) and \
        not (b < len(text) and text[b].isalnum() and text[b - 1].isalnum())


def unmarked_again(text: str, names: list[dict[str, Any]]) -> dict[str, list[list[int]]]:
    """Names the person has marked → places where the same name stands without a mark. Capitals may
    differ ("MOORE"), but "mobile" is not "Mobile"."""
    out: dict[str, list[list[int]]] = {}
    seen: set[str] = set()
    for m in names:
        if m["text"].casefold() in seen:
            continue
        seen.add(m["text"].casefold())
        for hit in re.finditer(re.escape(m["text"]), text, re.I):
            a, b = hit.span()
            if _around(text, a, b) and not (text[a].islower() and m["text"][0].isupper()) \
                    and not any(n["start"] < b and a < n["end"] for n in names):
                out.setdefault(m["text"], []).append([a, b])
    return out


def check_marks(text: str, marks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What does not fit, in plain words, with the step and the places. ``look``: only worth a second
    look, the annotator decides."""
    out: list[dict[str, Any]] = []

    def say(what, level, at, look=False):
        out.append({"text": what, "step": STEP[level], "at": [list(x) for x in at], "look": look})

    names, descs = ([m for m in ordered(marks) if m["level"] == lv] for lv in LEVELS)
    span = lambda m: (m["start"], m["end"])                                               # noqa: E731
    for group in (names, descs):
        for a, b in zip(group, group[1:]):
            if b["start"] < a["end"]:
                say(f"“{a['text']}” and “{b['text']}” overlap. Keep one of them.", a["level"], [span(a), span(b)])
    for m in names + descs:
        if not re.search(r"\w", m["text"]):
            say(f"“{m['text']}” has no letter and no number. Remove the mark.", m["level"], [span(m)])
    for m in names:
        if not labelled(m):
            say(f"“{m['text']}” has no kind or no meaning yet.", "toponym", [span(m)])
    for d in descs:
        for n in names:
            if n["start"] <= d["start"] and d["end"] <= n["end"]:
                say(f"“{d['text']}” is only a name. A location description needs more than the name.", "description", [span(d)])
            elif d["start"] < n["end"] and n["start"] < d["end"] and not (d["start"] <= n["start"] and n["end"] <= d["end"]):
                say(f"The phrase “{d['text']}” cuts the name “{n['text']}”.", "description", [span(d)])
    if out:
        return out
    if not marks:
        say("Nothing is marked. Does the article really name no place?", "toponym", [], True)
    again = unmarked_again(text, names)
    sites = {m["text"] for m in names if m["category"] == "poi"}
    for name, at in again.items():
        others = [q for n, qs in again.items() if n != name for q in qs]
        at = [p for p in at if not any(q[0] <= p[0] and p[1] <= q[1] for q in others)]       # one hint per place: the longer name
        if not at:
            continue
        where = "here" if len(at) == 1 else f"at {len(at)} places"
        if name in sites and any(p[0] <= q[0] and q[1] <= p[1] for q in others for p in at):
            say(f"“{name}” is not marked {where}. If the building is meant, mark the full name. If the organisation acts, "
                "mark only the place in it.", "toponym", at, True)
        else:
            say(f"“{name}” is not marked {where}. Every mention counts.", "toponym", at, True)
    for m in names:
        if _EDGE.match(m["text"]):
            say(f"“{m['text']}” starts with “{m['text'].split()[0]}”. Leave it out, unless it belongs to the name.",
                "toponym", [span(m)], True)
        if re.search(r"['’]s$", m["text"]):
            say(f"“{m['text']}” ends with “{m['text'][-2:]}”. Leave it out, unless it belongs to the name.",
                "toponym", [span(m)], True)
    for m in names + descs:
        if m["text"].endswith(".") and not _SHORT.search(m["text"]):
            say(f"“{m['text']}” ends with a full stop. Keep it only if it belongs to an abbreviation.", m["level"], [span(m)], True)
    kinds = defaultdict(set)
    for m in names:
        kinds[m["text"]].add(m["category"])
    for name, ks in kinds.items():
        if len(ks) > 1:
            say(f"“{name}” has two different kinds. Is that right?", "toponym", [span(m) for m in names if m["text"] == name], True)
    for d in descs:
        inside = [n for n in names if d["start"] <= n["start"] and n["end"] <= d["end"]]
        if len(inside) == 1 and inside[0]["end"] == d["end"] and _ONLY_IN.fullmatch(text[d["start"]:inside[0]["start"]]):
            say(f"“{d['text']}” says no more than “{inside[0]['text']}”. Then it is no description.", "description", [span(d)], True)
        elif _BEFORE.match(d["text"]):
            say(f"“{d['text']}” starts with “{d['text'].split()[0]}”. Leave that word out. If the rest only says "
                "what is there, like “the airport”, it is no description.", "description", [span(d)], True)
        elif re.search(r"\bthe\s+$", text[:d["start"]], re.I):
            say(f"“{d['text']}” starts after “the”. Take “the” in, if it belongs to the phrase.", "description", [span(d)], True)
        elif len(inside) > 1 and inside[-1]["end"] == d["end"] \
                and re.fullmatch(r",\s*", text[inside[-2]["end"]:inside[-1]["start"]]):
            say(f"“{d['text']}” ends with “{inside[-1]['text']}”. A larger region stays outside.",
                "description", [span(d)], True)
    return out


# ── several people side by side ────────────────────────────────────────────
def spots(marks: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Groups of touching marks of one level, in text order, with the marks of each person."""
    out: list[dict[str, Any]] = []
    for level in LEVELS:
        rows = sorted(((m["start"], m["end"], who, m) for who, ms in marks.items() for m in ms if m["level"] == level),
                      key=lambda x: x[:2])
        for a, b, who, m in rows:
            if not out or out[-1]["level"] != level or a >= out[-1]["end"]:
                out.append({"level": level, "start": a, "end": b, "marks": {w: [] for w in marks}})
            out[-1]["end"] = max(out[-1]["end"], b)
            out[-1]["marks"][who].append(m)
    return sorted(out, key=lambda s: (s["start"], -s["end"], LEVELS.index(s["level"])))


def differ(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> list[str]:
    """How two people's marks at one spot differ: found, words, kind, stands. Empty if they are the same."""
    if not a or not b:
        return ["found"]
    if [(m["start"], m["end"]) for m in a] != [(m["start"], m["end"]) for m in b]:
        return ["words"]
    pairs = [(labels(x), labels(y)) for x, y in zip(a, b)]
    return [f for f, same in (("kind", all(x[0] == y[0] for x, y in pairs)),
                              ("stands", all(x[1:] == y[1:] for x, y in pairs))) if not same]


def gold(marks: list[dict[str, Any]], source: dict[int, str] | None = None) -> list[dict[str, Any]]:
    """Marks as the ``gold`` of a step-1 article."""
    out = []
    for k, m in enumerate(ordered(marks)):
        name = m["level"] == "toponym"
        out.append({"id": f"g{k}", "start": m["start"], "end": m["end"], "text": m["text"], "level": m["level"],
                    "usage": m["usage"] if name else None, "category": m["category"] if name else None,
                    "adjectival": bool(name and m["adjectival"]), "source_type": None,
                    "attrs": {"source": source[id(m)]} if source else {}})
    return out


# ── the project ────────────────────────────────────────────────────────────
class MarkProject(Project):
    """One answer per article; the final decisions are made per spot (``<doc>|toponym:12-18``)."""

    TASK, FORM, GUIDE, PRACTICE = "places", FORM_VERSION, GUIDE, PRACTICE
    DATA = {"guidelines": GUIDELINES}

    @staticmethod
    def check_articles(arts):
        docs = Counter(a["doc_id"] for a in arts)
        twice = [d for d, n in docs.items() if n > 1]
        if twice:
            raise ProjectError(f"{twice[0]} is there twice")
        if not arts:
            raise ProjectError("no article in this file")
        empty = [a["doc_id"] for a in arts if not (a.get("text") or "").strip()]
        if empty:
            raise ProjectError(f"{empty[0]} has no text")

    @classmethod
    def versions(cls):
        return dict(cls.DATA)

    def changed(self):
        return [("guidelines", self.meta["guidelines"] == GUIDELINES)]

    def keys(self, kind):
        return list(self.articles[kind])

    def find(self, kind, key):
        """(article, what is asked): the whole article, or one spot of it for a final decision."""
        doc, _, at = key.rpartition("|") if kind == "resolved" else (key, "", "")
        art = self.articles["main" if kind == "resolved" else kind].get(doc)
        if art and kind != "resolved":
            return art, {"level": "article"}
        spot = next((s for s in self.of_article(doc) if s["key"] == key), None) if art else None
        if spot is None:
            raise ProjectError(f"unknown article or place {key!r}")
        return art, spot

    def misplaced(self, art, ref, answer):
        bad, text = [], art["text"]
        for m in answer.get("marks") or []:
            ok = m.get("level") in LEVELS and all(type(m.get(k)) is int for k in ("start", "end")) and \
                0 <= m["start"] < m["end"] <= len(text) and text[m["start"]:m["end"]] == m.get("text")
            if ok and ref["level"] != "article" and not (m["level"] == ref["level"] and m["start"] < ref["end"]
                                                         and ref["start"] < m["end"]):
                raise ProjectError(f"“{m['text']}” does not touch the place in question. Remove it and mark again.")
            if not ok:
                bad.append(str(m.get("text")))
        return bad

    def problems(self, art, ref, answer):
        marks = answer.get("marks") or []
        if ref["level"] == "article":
            return check_marks(art["text"], marks)
        rest, _, _ = self.final(art["doc_id"], but=ref["key"])
        at = [[m["start"], m["end"]] for m in marks]
        return [p for p in check_marks(art["text"], rest + marks) if not p["look"] and any(x in at for x in p["at"])]

    def may_stay_open(self, ref, answer):
        return False                                     # marks that overlap or cut each other can never be scored

    def practice_score(self, who):
        """Practice articles done, and how many of the guide's marks were the same at the first try."""
        same = marks = extra = 0
        seen = set()
        for line in self.journal("practice", who).lines():
            if line["status"] == "done" and line["key"] not in seen:
                seen.add(line["key"])
                art, _ = self.find("practice", line["key"])
                for s in spots({"you": line["answer"]["marks"], "guide": art["gold"]}):
                    marks += len(s["marks"]["guide"])
                    extra += not s["marks"]["guide"]
                    same += 0 if differ(s["marks"]["you"], s["marks"]["guide"]) else len(s["marks"]["guide"])
        return {**self.progress("practice", who), "same": same, "marks": marks, "extra": extra}

    # ── for the form ──
    def payload(self, kind, who):
        have = self.journal(kind, who).latest() if who else {}
        return [{**{k: a.get(k) for k in ("title", "date", "text")}, "doc": d, "refs": [{"key": d, "saved": view(have.get(d))}]}
                for d in self.order(kind, who) for a in [self.articles[kind][d]]]

    def feedback(self, key, answer):
        art, _ = self.find("practice", key)
        rows = []
        for s in spots({"you": answer["marks"], "guide": art["gold"]}):
            how = differ(s["marks"]["you"], s["marks"]["guide"])
            if how:
                why = " ".join(dict.fromkeys(m["why"] for m in s["marks"]["guide"])) or \
                    next((x["why"] for x in art["not"] if x["start"] < s["end"] and s["start"] < x["end"]), "")
                rows.append({**s, "how": how, "why": why})
        return {"solution": {"marks": art["gold"]}, "differences": rows}

    # ── comparing and writing out ──
    def of_article(self, doc: str) -> list[dict[str, Any]]:
        """Every spot of one article that at least two people have finished."""
        got = {n: x["answer"]["marks"] for n in self.names
               for x in [self.journal("main", n).latest().get(doc)] if x and x["status"] == "done"}
        if len(got) < 2:
            return []
        first, *others = got
        fin = self.journal("resolved").latest()
        out = []
        for s in spots(got):
            key = f"{doc}|{s['level']}:{s['start']}-{s['end']}"
            diffs = {n: differ(s["marks"][first], s["marks"][n]) for n in others}
            out.append({**s, "key": key, "names": list(got), "differences": diffs, "agreed": not any(diffs.values()),
                        "resolved": fin.get(key)})
        return out

    def compared(self):
        return [{**s, "doc": d} for d in self.keys("main") for s in self.of_article(d)]

    def final(self, doc: str, but: str = "") -> tuple[list[dict[str, Any]], dict[int, str], int]:
        """The agreed and decided marks of an article, where each comes from, and how many spots are open."""
        marks, source, still = [], {}, 0
        for s in self.of_article(doc):
            if s["key"] == but:
                continue
            if s["resolved"] and s["resolved"]["status"] == "done":
                got, why = s["resolved"]["answer"]["marks"], "resolved"
            elif s["agreed"]:
                got, why = s["marks"][s["names"][0]], "agreed"
            else:
                still += 1
                continue
            marks += got
            source.update({id(m): why for m in got})
        return marks, source, still

    def comparison(self):
        arts = self.payload("main", "")
        have = {n: self.journal("main", n).latest() for n in self.names}
        for a in arts:
            a["refs"] = [{**{k: s[k] for k in ("key", "level", "start", "end", "names", "marks", "differences", "agreed")},
                          "resolved": s["resolved"] and {**view(s["resolved"]), "origin": s["resolved"].get("origin")}}
                         for s in self.of_article(a["doc"])]
            a["notes"] = [{"name": n, "note": x["note"], "flag": x["flag"]} for n in self.names
                          for x in [have[n].get(a["doc"])] if x and (x["note"] or x["flag"])]
        return arts

    def export(self):
        """Step-1 articles with ``gold``: one file per annotator, and ``gold.jsonl`` with the articles in
        which nothing is open and no final mark overlaps another."""
        report: dict[str, Any] = {"annotators": {}, "gold": {"agreed": 0, "resolved": 0, "open": 0}, "articles": 0,
                                  "problems": []}
        for n in self.names:
            have = self.journal("main", n).latest()
            recs = [{**self.articles["main"][d], "gold": gold(x["answer"]["marks"]),
                     "annotation": {"annotator": n, "note": x["note"], "flag": x["flag"], "seconds": x["seconds"],
                                    "form": x["form"], "guidelines": x["guidelines"]}}
                    for d in self.keys("main") for x in [have.get(d)] if x and x["status"] == "done"]
            self.write(n, recs)
            report["annotators"][n] = len(recs)
        whole = []
        for d in self.keys("main"):
            people = [x for n in self.names for x in [self.journal("main", n).latest().get(d)] if x and x["status"] == "done"]
            if len(people) < 2:
                continue
            marks, source, still = self.final(d)
            for s in source.values():
                report["gold"][s] += 1
            report["gold"]["open"] += still
            wrong = [p["text"] for p in check_marks(self.articles["main"][d]["text"], marks) if not p["look"]]
            if wrong:
                report["problems"].append(f"{d}: {wrong[0]}")
            if not still and not wrong:
                whole.append({**self.articles["main"][d], "gold": gold(marks, source),
                              "annotation": {"annotators": [x["annotator"] for x in people], "guidelines": GUIDELINES,
                                             "flags": [x["annotator"] for x in people if x["flag"]]}})
        self.write("gold", whole)
        report["articles"] = len(whole)
        return report
