"""Step 7 — the role parser: what a location reference says about a place (D8, schema v3).

One pass, one schema, one record per location reference. A location description gets its
relations, how they combine, and its role in the tornado's path; a literal toponym outside
every description gets only its role in the path (``PATH_KEYS``; decision 42).

The model copies words and makes three kinds of choice: the class, two yes/no flags and the
path role. What follows from the copied words by a fixed rule is computed here (decision 43):

* **offsets** — each copied text is placed inside the description, ``refers_to`` at its
  nearest mention before the description, the path trigger near the reference;
* **numbers** — ``measure`` reads value, range and unit; nothing is converted;
* **bearings** — ``bearing`` reads degrees and compass resolution (``NNW`` → 337.5°, 16-point);
* **parts** — ``region`` reads the compass side, centre, edge … of a part;
* **the GBIF locality type** — ``locality_type``, from the class and the filled fields, and
  ``pair_types`` for two distances that only together give the place;
* **links** — a landmark gets the ``toponym_id`` of the accepted toponym it covers.

Not computed: how exact a number is ("about" stays a copied qualifier) and what kind of thing a
landmark is (it comes from the recognised category or the gazetteer).

Checks. A failed check is recorded in ``violations``, never repaired:
1. every copied text is in the description; ``refers_to`` and ``path_trigger`` are in the article;
2. the class has what it needs, and no qualifier stands alone (``class_problems``); a model's share of relations failing this
   check is its self-consistency rate (decision 40);
3. a landmark is not an associative toponym;
4. ``any`` joins at least two relations;
5. a path role has a trigger, and a trigger has a role.

``rule_class`` is the rule baseline of decision 40: the class from the filled fields and a
closed list of indicator words.
"""

from __future__ import annotations

import json
import re
from typing import Any

import jsonschema

from .extract import fill, load_prompt
from .llm import Client
from .settings import Settings

COMPASS = ["N", "NbE", "NNE", "NEbN", "NE", "NEbE", "ENE", "EbN", "E", "EbS", "ESE", "SEbE", "SE",
           "SEbS", "SSE", "SbE", "S", "SbW", "SSW", "SWbS", "SW", "SWbW", "WSW", "WbS", "W", "WbN",
           "WNW", "NWbW", "NW", "NWbN", "NNW", "NbW"]
WORDS = {"north": "N", "south": "S", "east": "E", "west": "W", "northeast": "NE",
         "northwest": "NW", "southeast": "SE", "southwest": "SW"}
CLASSES = ("BETWEEN", "OFFSET_ALONG", "OFFSET", "NEAR", "ALONG", "IN", "OTHER")
SLOTS = ("indicator", "distance", "direction", "part")          # one copied text each
PATH_KEYS = ("path_trigger", "path_role")
LEVEL_NAMES = {"description": "location description", "toponym": "place name"}


def references_to_parse(refs: list[dict[str, Any]], toponyms: bool) -> list[dict[str, Any]]:
    """What step 7 reads of one article, in text order: every description and, with ``toponyms``,
    every toponym outside the descriptions that is not associative (decision 42).

    ``refs``: dicts with id, start, end, text, level and usage."""
    descs = [r for r in refs if r["level"] == "description"]
    tops = [r for r in refs if toponyms and r["level"] == "toponym" and r.get("usage") != "associative"
            and not any(d["start"] < r["end"] and r["start"] < d["end"] for d in descs)]
    return sorted(descs + tops, key=lambda r: (r["start"], r["end"]))


# ── what is computed from the copied words ─────────────────────────────────
def _compass_words(s: str) -> str | None:
    """"west southwest", "north-northeast", "northern" → WSW, NNE, N; None if a word is no compass word."""
    pts = []
    for w in re.split(r"[\s\-]+", s.lower().strip()):
        w = re.sub(r"(ern|erly|wards?)$", "", w)
        if w not in WORDS:
            return None
        pts.append(WORDS[w])
    return "".join(pts) if "".join(pts) in COMPASS else None


def bearing(value: str) -> tuple[float | None, int | None]:
    """Degrees and point resolution (4, 8, 16, 32) of a compass point or degree string."""
    v = (value or "").strip()
    if not v:
        return None, None
    words = _compass_words(v)
    if words:
        v = words
    else:
        v = v.upper().replace(" ", "").replace("-", "").replace(".", "")
        v = v.replace("BY", "b")
        if len(v) in (3, 4) and "B" in v[1:-1]:
            v = v[:1] + v[1:-1].replace("B", "b") + v[-1:]
    if v in COMPASS:
        i = COMPASS.index(v)
        res = 4 if i % 8 == 0 else 8 if i % 4 == 0 else 16 if i % 2 == 0 else 32
        return i * 11.25, res
    try:
        return float(v.rstrip("°")) % 360.0, None
    except ValueError:
        return None, None


_REGIONS = (("centre", r"cent(?:re|er|ral)|downtown|middle|heart"), ("edge", r"edge|limits?|border|boundary"),
            ("outskirts", r"outskirts|fringes?|suburbs?"), ("mouth", r"mouth"),
            ("headwaters", r"headwaters|source|upper reaches"))


def region(part: str) -> str | None:
    """The side a part names (N, NE …), or centre, edge, outskirts, mouth, headwaters, other."""
    if not (part or "").strip():
        return None
    for w in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)?", re.sub(r"(?i)-(?=central)", " ", part)):   # north-central: N
        point = _compass_words(w) or (w if w in COMPASS else None)
        if point:
            return point
    return next((name for name, pat in _REGIONS if re.search(rf"\b(?:{pat})\b", part, re.I)), "other")


_UNITS = [("km", r"km|kilomet(?:er|re)s?"), ("mi", r"mi|miles?"), ("yd", r"yds?|yards?"),
          ("ft", r"ft|feet|foot"), ("block", r"blocks?"), ("min", r"min|mins|minutes?"),
          ("h", r"h|hrs?|hours?"), ("m", r"m|met(?:er|re)s?")]
_UNIT = re.compile(r"(?<![A-Za-z])(?:" + "|".join(f"(?P<{u}>{p})" for u, p in _UNITS) + r")(?![A-Za-z])", re.I)
_NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
            "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_NUMBERS.update(twenty=20, thirty=30, forty=40, fifty=50, sixty=60, seventy=70, eighty=80, ninety=90)
_PARTS = {"half": .5, "halves": .5, "third": 1 / 3, "thirds": 1 / 3, "quarter": .25, "quarters": .25,
          "fourth": .25, "fourths": .25, "eighth": .125, "eighths": .125, "tenth": .1, "tenths": .1}


def _number(s: str) -> float | None:
    """"2.5", "1 1/2", "two and a half", "two hundred", "eight-tenths of a" → a number; None if anything
    is left over, or if two numbers stand side by side ("1/2 1", "160 seven")."""
    s = re.sub(r"\s+of(\s+an?)?$|(?<=half)\s+an?$", "", s.lower().replace("-", " ").strip())
    total, cur, digits = 0.0, None, False
    for t in s.split():
        if re.fullmatch(r"\d+/[1-9]\d*", t):
            a, b = t.split("/")
            total, cur = total + (cur or 0) + int(a) / int(b), None
        elif re.fullmatch(r"\d*\.?\d+", t) and cur is None and not total:
            cur, digits = float(t), True
        elif t in ("a", "an") and cur is None:
            cur = 1.0
        elif t in _NUMBERS and not digits and (cur is None or (cur >= 20 and cur % 10 == 0 and _NUMBERS[t] < 10)):
            cur = (cur or 0) + _NUMBERS[t]
        elif t == "hundred" and cur is not None and cur < 20:
            cur *= 100
        elif t in _PARTS:
            total, cur = total + (1 if cur is None else cur) * _PARTS[t], None
        elif t == "and" and cur is not None:
            total, cur = total + cur, None
        else:
            return None
    return None if not s else round(total + (cur or 0), 6)


_METRES = {"km": 1000, "mi": 1609.344, "yd": .9144, "ft": .3048, "m": 1}


def _same_length(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Whether two readings in different units give one length, up to the rounding of news text (25%)."""
    fa, fb = _METRES.get(a["unit"]), _METRES.get(b["unit"])
    x, y = a["value"] or a["max"], b["value"] or b["max"]
    return bool(fa and fb and fa != fb and x and y) and abs(x * fa - y * fb) <= .25 * x * fa


def measure(text: str) -> dict[str, Any]:
    """value, or min and max, and unit of a distance as written. Vague amounts ("several miles")
    have a unit and no value. The unit is a short form of the written one; nothing is converted."""
    out: dict[str, Any] = {"value": None, "min": None, "max": None, "unit": None}
    s = re.sub(r"(?<=\d),(?=\d{3})", "", (text or "").replace("–", "-").replace("—", "-"))
    units = list(_UNIT.finditer(s))
    if not units:
        return out
    # the same distance again in another unit, "10 km (6 miles)" or "30 miles, or 48 km": the first counts
    again = re.match(r"\s*(?:\(|/|,?\s*\bor\b)\s*(.+)", s[units[0].end():])
    if again and len(units) == 2 and _same_length(measure(s[:units[0].end()]), measure(again[1])):
        return measure(s[:units[0].end()])
    out["unit"] = units[-1].lastgroup
    head, tail = s[:units[0].start()].strip(" -"), s[units[-1].end():]
    if len({u.lastgroup for u in units}) > 1:                # "300 yards to 1 mile": no single unit, no number
        return out
    if len(units) > 1:                                       # "2 miles to 3 miles"
        head += " " + s[units[0].end():units[-1].start()].strip(" -")
    extra = re.match(r"\s+and\s+(an?\s+\w+)", tail)          # "a mile and a half"
    more = _number(extra[1]) if extra else 0
    v = _number(head)
    if v is not None:
        out["value"] = round(v + (more or 0), 6)
        return out
    m = re.fullmatch(r"(.+?)\s*(?:\bto\b|\bor\b|-)\s*(.+)", head)
    lo, hi = (_number(m[1]), _number(m[2])) if m else (None, None)
    if lo is not None and hi is not None:
        last = re.fullmatch(r"\S+[\s-]+(hundred|tenths?|eighths?|quarters?|thirds?)(?:\s+of(?:\s+an?)?)?", m[2].strip(), re.I)
        own = re.search(r"hundred|half|third|quarter|fourth|eighth|tenth|/", m[1], re.I)
        shared = _number(f"{m[1]} {last[1]}") if last and not own else None    # "one to two hundred yards"
        lo = shared if shared is not None and shared < hi else lo
        out.update(min=min(lo, hi), max=max(lo, hi))
    return out


def _txt(rel: dict[str, Any], slot: str) -> str:
    """A slot's text, from a model answer (a string) or from a finished record (a dict)."""
    v = rel.get(slot)
    return (v.get("text") if isinstance(v, dict) else v) or ""


def locality_type(rel: dict[str, Any]) -> str | None:
    """The GBIF locality type (Zermoglio et al. 2020) whose procedure the geocoder runs; a part of
    a feature is our addition. The class and the filled fields decide it."""
    c = rel["class"]
    if c == "OFFSET":
        d, a = _txt(rel, "distance"), _txt(rel, "direction")
        return ("distance at a heading" if d and a else "distance only" if d
                else "heading only" if a else None)
    if c == "IN":
        return "junction" if rel.get("junction") else "part of a feature" if _txt(rel, "part") else "feature"
    return {"BETWEEN": "between features", "OFFSET_ALONG": "distance along a path",
            "NEAR": "near a feature", "ALONG": "path"}.get(c)


def pair_types(rels: list[dict[str, Any]]) -> None:
    """GBIF's two offset types with two distances, set on both OFFSET relations of a pair that holds
    for the same place: "2 miles east and 3 miles north of Moore" (one landmark, directions at a right
    angle: the offsets are added) and "2 miles east of Highway 69 and 3 miles north of I-44" (two roads:
    the offsets are intersected)."""
    off = [r for r in rels if r["class"] == "OFFSET" and r["distance"] and (r["direction"] or {}).get("degrees") is not None]
    names = lambda r: [(x["refers_to"] or x["text"]).lower() for x in r["landmarks"]]      # noqa: E731
    for i, a in enumerate(off):
        for b in off[i + 1:]:
            na, nb = names(a), names(b)
            if na == nb and (a["direction"]["degrees"] - b["direction"]["degrees"]) % 180 == 90:
                a["locality_type"] = b["locality_type"] = "distance along orthogonal directions"
            elif na != nb and len(na) == len(nb) == 1 and all(
                    _ROAD.search(x["refers_to"] or x["text"]) for r in (a, b) for x in r["landmarks"]):
                a["locality_type"] = b["locality_type"] = "distances from two distinct paths"


def class_problems(rel: dict[str, Any]) -> list[str]:
    """What the class needs and the record lacks, or has and the class cannot use (check 2)."""
    c, n = rel["class"], len(rel.get("landmarks") or [])
    d, a = bool(_txt(rel, "distance")), bool(_txt(rel, "direction"))
    out = []
    if c != "OTHER" and not n:
        out.append(f"{c} needs a landmark")
    if (c == "BETWEEN" or rel.get("junction")) and n == 1:
        out.append(("BETWEEN" if c == "BETWEEN" else "a junction") + " needs two landmarks")
    if c == "BETWEEN" and rel.get("junction"):
        out.append("BETWEEN with a junction")
    if c == "OFFSET" and not (d or a):
        out.append("OFFSET needs a distance or a direction")
    if c == "OFFSET_ALONG" and not d:
        out.append("OFFSET_ALONG needs a distance")
    if d and c in ("IN", "ALONG", "BETWEEN"):
        out.append(f"{c} with a distance")
    if a and c in ("IN", "ALONG", "BETWEEN", "NEAR"):
        out.append(f"{c} with a direction")
    if rel.get("qualifiers") and not (d or a or _txt(rel, "indicator") or _txt(rel, "part")):
        out.append("a qualifier that stands alone")             # "near" copied as a qualifier (decision 46)
    return out


# The closed word lists of the rule baseline (decision 40).
_W_BETWEEN = r"between|from .* to"
_W_ALONG_DIST = r"by road|by river|up|down|along|upstream|downstream|upriver|downriver"
_W_NEAR = (r"near|nearby|close|around|vicinity|not far|next|off|beside|adjacent|bordering|alongside|outside|"
           r"across from|by|within")
_W_ALONG = r"along|\w+bound|up|down"
_W_ON = r"on|in|at|through|across|over"
_ROAD = re.compile(r"\b(?:I-?\s?\d+|U\.?S\.?|SR|FM|CR|Hwy|Highway|Interstate|Route|Road|Rd|Street|St|Avenue|Ave|"
                   r"Boulevard|Blvd|Drive|Dr|Lane|Ln|Parkway|Turnpike|River|Creek|Freeway|"
                   r"road|street|avenue|highway|interstate|freeway|river|creek|[Bb]order|"
                   r"(?:[Cc]ounty|[Ss]tate) [Ll]ine)\b")


def rule_class(rel: dict[str, Any]) -> str:
    """Rule baseline (decision 40): the filled fields first, then the indicator's words."""
    ind = " " + re.sub(r"\s+", " ", _txt(rel, "indicator").lower()) + " "
    has = lambda pat: bool(re.search(rf"\b(?:{pat})\b", ind))                              # noqa: E731
    lms = rel.get("landmarks") or []
    d, a = _txt(rel, "distance"), _txt(rel, "direction")
    if has(_W_BETWEEN) or (has("from") and len(lms) > 1 and not d and not a):
        return "BETWEEN"
    if d and (has(_W_ALONG_DIST) or re.search(r"stream|river", a)):
        return "OFFSET_ALONG"
    if d and not a and has("within"):
        return "NEAR"
    if d or a:
        return "OFFSET"
    if has(_W_NEAR):
        return "NEAR"
    if not rel.get("junction"):
        roads = lms and all(_ROAD.search(_txt(x, "text")) for x in lms)
        if has(_W_ALONG) or (roads and (not ind.strip() or has(_W_ON))):
            return "ALONG"
    return "IN" if lms and (not ind.strip() or has(_W_ON) or rel.get("junction")) else "OTHER"


# ── placing the copied texts ───────────────────────────────────────────────
def _place(text: str, s: str, lo: int, hi: int, taken: set[tuple[int, int]] = frozenset()
           ) -> tuple[int, int] | None:
    """The first occurrence of ``s`` in [lo, hi) as whole words, else anywhere; one already used by
    the same field of another relation is passed over while another is left."""
    if not s:
        return None
    hits = [(p.start(), p.start() + len(s)) for p in re.finditer(f"(?={re.escape(s)})", text[:hi])
            if p.start() >= lo and p.start() + len(s) <= hi]
    whole = [(a, b) for a, b in hits if not (a and text[a - 1].isalnum() and text[a].isalpha())
             and not (b < len(text) and text[b].isalnum() and text[b - 1].isalpha())]
    hits = whole or hits
    return next((h for h in hits if h not in taken), hits[0] if hits else None)


def path_fields(text: str, ref: dict[str, Any], data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The path part of a record and its violations (checks 1 and 5). The trigger is placed at its
    occurrence nearest to the reference."""
    trig, role = (data.get(k) for k in PATH_KEYS)
    span, bad = None, []
    if trig:
        hits = [m.start() for m in re.finditer(re.escape(trig), text)]
        if hits:
            p = min(hits, key=lambda x: max(ref["start"] - (x + len(trig)), x - ref["end"], 0))
            span = [p, p + len(trig)]
        else:
            bad.append(f"path_trigger {trig!r} not in article")
    if bool(trig) != (role != "none"):
        bad.append(f"path_role {role} with trigger {trig!r}")
    return {"path_trigger": trig or None, "path_trigger_span": span, "path_role": role}, bad


def postprocess(text: str, desc: dict[str, Any], data: dict[str, Any],
                toponyms: list[dict[str, Any]]) -> dict[str, Any]:
    """The finished record of one reference: copied texts placed, values computed, checks run."""
    if desc.get("level") == "toponym":                   # the place name is its own footprint
        path, bad = path_fields(text, desc, data)
        return {"combine": None, "relations": [], **path, "violations": bad}
    lo, hi = desc["start"], desc["end"]
    bad: list[str] = []
    taken: dict[str, set[tuple[int, int]]] = {}
    relations = []
    for n, r in enumerate(data["relations"], 1):
        rid = f"r{n}"

        def put(slot: str, s: str, a: int = lo, b: int = hi) -> dict[str, Any] | None:
            if not s:
                return None
            span = _place(text, s, a, b, taken.setdefault(slot, set()))
            if span is None and (a, b) != (lo, hi):
                span = _place(text, s, lo, hi, taken[slot])
            if span is None:
                bad.append(f"{rid}: {slot} {s!r} not in description")
                return {"text": s, "span": None}
            taken[slot].add(span)
            return {"text": s, "span": list(span)}

        rel: dict[str, Any] = {"id": rid, "class": r["class"]}
        rel["indicator"] = put("indicator", r["indicator"])
        rel["qualifiers"] = [put("qualifiers", q) for q in r["qualifiers"] if q]
        rel["distance"] = put("distance", r["distance"])
        ind = rel["indicator"]
        inside = ind["span"] if ind and ind["span"] and r["direction"] in ind["text"] else (lo, hi)
        rel["direction"] = put("direction", r["direction"], *inside)
        rel["part"] = put("part", r["part"])
        if rel["distance"]:
            rel["distance"].update(measure(r["distance"]))
        if rel["direction"]:
            deg, res = bearing(r["direction"])
            rel["direction"].update(degrees=deg, resolution=res)
        if rel["part"]:
            rel["part"]["region"] = region(r["part"])
        rel["landmarks"] = []
        for lm in r["landmarks"]:
            e = put("landmarks", lm["text"]) or {"text": "", "span": None}
            e.update(refers_to=lm["refers_to"] or None, refers_to_span=None, toponym_id=None)
            if lm["refers_to"]:
                p = text.rfind(lm["refers_to"], 0, lo)
                p = text.find(lm["refers_to"]) if p < 0 else p
                if p >= 0:
                    e["refers_to_span"] = [p, p + len(lm["refers_to"])]
                else:
                    bad.append(f"{rid}: refers_to {lm['refers_to']!r} not in article")
            at = e["refers_to_span"] or e["span"]
            hit = next((t for t in toponyms if at and t["start"] < at[1] and at[0] < t["end"]), None)
            if hit:
                e["toponym_id"] = hit["id"]
                if hit.get("usage") == "associative":
                    bad.append(f"{rid}: landmark {lm['text'] or lm['refers_to']!r} is an associative toponym")
            rel["landmarks"].append(e)
        rel.update(junction=r["junction"], ambiguous=r["ambiguous"])
        rel["locality_type"] = locality_type(rel)
        bad += [f"{rid}: {p}" for p in class_problems(rel)]
        relations.append(rel)
    if data["combine"] == "all":
        pair_types(relations)
    if not relations:
        bad.append("no relation")
    if data["combine"] == "any" and len(relations) < 2:
        bad.append("combine 'any' with fewer than two relations")
    path, more = path_fields(text, desc, data)
    return {"combine": data["combine"], "relations": relations, **path, "violations": bad + more}


# ── the parser ─────────────────────────────────────────────────────────────
class RoleParser:
    def __init__(self, settings: Settings, client: Client):
        self.s = settings
        self.client = client
        self.system, self.user = load_prompt(settings.resource(settings["roles"]["prompt"]))
        self.schema = json.loads(settings.resource(settings["roles"]["schema"]).read_text())
        self.path_schema = {**self.schema, "required": list(PATH_KEYS),
                            "properties": {k: self.schema["properties"][k] for k in PATH_KEYS}}
        self.max_tokens = int(settings["llm"]["max_tokens_roles"])
        n = int(settings["roles"]["n_fewshot"])
        self.fewshot = ""
        if n:
            path = settings.resource(settings["roles"]["fewshot"])
            ex = [json.loads(l) for l in path.read_text().splitlines() if l.strip()][:n]
            self.fewshot = "".join(f"\"{e['description']}\" in: {e['context']}\n{json.dumps(e['output'])}\n" for e in ex)

    def prompt(self, article: dict[str, Any], desc: dict[str, Any]) -> tuple[str, str]:
        return self.system, fill(self.user, fewshot=self.fewshot, title=article.get("title") or "",
                                 date=article.get("date") or "", text=article["text"],
                                 start=str(desc["start"]), end=str(desc["end"]),
                                 level=LEVEL_NAMES[desc.get("level", "description")],
                                 description=desc["text"])

    def run(self, items: list[tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]],
            progress=None) -> list[dict[str, Any]]:
        """items: (article, reference, accepted toponyms of the article). A reference without a
        ``level`` is a description. ``description_id`` in the output is the reference's id."""
        answers: list[Any] = [None] * len(items)
        levels = [d.get("level", "description") for _, d, _ in items]
        for level, schema in (("description", self.schema), ("toponym", self.path_schema)):
            idx = [i for i, x in enumerate(levels) if x == level]
            if idx:
                got = self.client.complete_many([self.prompt(*items[i][:2]) for i in idx], schema,
                                                self.max_tokens, progress)
                for i, ans in zip(idx, got):
                    answers[i] = ans
        out = []
        for (article, desc, toponyms), ans, level in zip(items, answers, levels):
            schema = self.schema if level == "description" else self.path_schema
            rec = {"description_id": desc["id"], "doc_id": article["doc_id"], "level": level,
                   "span": [desc["start"], desc["end"]], "text": desc["text"], "status": "ok"}
            try:
                if not ans.ok:
                    raise ValueError(ans.error or f"finish_reason={ans.finish_reason}")
                data = json.loads(ans.text)
                jsonschema.validate(data, schema)
            except (ValueError, TypeError, jsonschema.ValidationError) as exc:
                rec.update(status="invalid", error=str(exc)[:300], combine=None, relations=[],
                           path_trigger=None, path_role=None, violations=["unparsed"])
                out.append(rec)
                continue
            rec.update(postprocess(article["text"], desc, data, toponyms))
            out.append(rec)
        return out
