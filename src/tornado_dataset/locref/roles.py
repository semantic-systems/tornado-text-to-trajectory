"""Step 7 — the role parser: spatial roles, relation class and parameters per description (D8).

A separate pass of the extractor model over each accepted description, with
the whole article for context. The model copies element texts; this module
adds what the model should not be trusted with:

* **offsets** — each element text is placed verbatim inside the description
  span (monotone, as in step 3); an implicit element has no span; a
  coreference or implicit landmark's ``antecedent_text`` is placed at its
  nearest occurrence before the description;
* **bearings** — degrees and compass resolution are computed from the compass
  point (``NNW`` → 337.5°, 16-point), never taken from the model;
* **links** — a toponym landmark gets the ``toponym_id`` of the accepted
  toponym (step 4/6) whose span it covers;
* **validation** — the rules below; a violated rule is recorded on the record
  (``violations``), never silently repaired, so the evaluation can count them.

Validation rules
1. every element with text is placed inside the description;
2. every relation names existing element ids, and has the elements its class
   requires (schema §4);
3. a toponym landmark of a geospatial relation has usage = literal;
4. a DISTANCE's number occurs in its text (no invented numbers);
5. ``combine`` is ``single`` exactly when there is one relation.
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
         "northwest": "NW", "southeast": "SE", "southwest": "SW", "north-northwest": "NNW",
         "north-northeast": "NNE", "south-southwest": "SSW", "south-southeast": "SSE",
         "east-northeast": "ENE", "east-southeast": "ESE", "west-northwest": "WNW",
         "west-southwest": "WSW", "north-east": "NE", "north-west": "NW", "south-east": "SE",
         "south-west": "SW"}

# Required elements per class (schema §4): (min landmarks, needs distance, needs direction,
# needs specifier, needs second distance/direction)
REQUIRED = {
    "CONTAINED_AT": (1, False, False, False, False), "PART_OF": (1, False, False, True, False),
    "NEAR": (1, False, False, False, False), "ADJACENT": (1, False, False, False, False),
    "OUTSIDE_DISTANCE": (1, False, False, False, False),
    "DIRECTION_FROM": (1, False, True, False, False),
    "OFFSET_HEADING": (1, True, True, False, False),
    "OFFSET_ORTHOGONAL": (1, True, True, False, True),
    "ALONG_PATH_OFFSET": (2, True, False, False, False), "ON_PATH": (1, False, False, False, False),
    "BETWEEN": (2, False, False, False, False), "JUNCTION": (2, False, False, False, False),
    "OTHER": (0, False, False, False, False),
}


def bearing(value: str) -> tuple[float | None, int | None]:
    """Degrees and point resolution (4, 8, 16, 32) of a compass point or degree string."""
    v = (value or "").strip()
    if not v or v.lower() == "none":
        return None, None
    if v.lower() in WORDS:
        v = WORDS[v.lower()]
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
        deg = float(v.rstrip("°"))
        return deg % 360.0, None
    except ValueError:
        return None, None


class RoleParser:
    def __init__(self, settings: Settings, client: Client):
        self.s = settings
        self.client = client
        self.system, self.user = load_prompt(settings.resource(settings["roles"]["prompt"]))
        self.schema = json.loads(settings.resource(settings["roles"]["schema"]).read_text())
        self.max_tokens = int(settings["llm"]["max_tokens_roles"])
        n = int(settings["roles"]["n_fewshot"])
        self.fewshot = ""
        if n:
            path = settings.resource(settings["roles"]["fewshot"])
            ex = [json.loads(l) for l in path.read_text().splitlines() if l.strip()][:n]
            self.fewshot = "\nExamples\n" + "\n\n".join(
                f"Description: \"{e['description']}\"\nAnswer:\n{json.dumps(e['output'])}" for e in ex) + "\n"

    def prompt(self, article: dict[str, Any], desc: dict[str, Any]) -> tuple[str, str]:
        return self.system, fill(self.user, fewshot=self.fewshot, title=article.get("title") or "",
                                 date=article.get("date") or "", text=article["text"],
                                 start=str(desc["start"]), end=str(desc["end"]),
                                 description=desc["text"])

    def run(self, items: list[tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]],
            progress=None) -> list[dict[str, Any]]:
        """items: (article, description, accepted toponyms of the article)."""
        jobs = [self.prompt(a, d) for a, d, _ in items]
        answers = self.client.complete_many(jobs, self.schema, self.max_tokens, progress)
        out = []
        for (article, desc, toponyms), ans in zip(items, answers):
            rec = {"description_id": desc["id"], "doc_id": article["doc_id"],
                   "span": [desc["start"], desc["end"]], "text": desc["text"], "status": "ok"}
            try:
                if not ans.ok:
                    raise ValueError(ans.error or f"finish_reason={ans.finish_reason}")
                data = json.loads(ans.text)
                jsonschema.validate(data, self.schema)
            except (ValueError, TypeError, jsonschema.ValidationError) as exc:
                rec.update(status="invalid", error=str(exc)[:300], combine=None, elements=[],
                           relations=[], violations=["unparsed"])
                out.append(rec)
                continue
            rec.update(postprocess(article["text"], desc, data, toponyms))
            out.append(rec)
        return out


def _place(text: str, s: str, lo: int, hi: int, cursor: int) -> tuple[int, int] | None:
    if not s:
        return None
    p = text.find(s, cursor, hi)
    if p < 0:
        p = text.find(s, lo, hi)
    return (p, p + len(s)) if p >= 0 else None


_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def postprocess(text: str, desc: dict[str, Any], data: dict[str, Any],
                toponyms: list[dict[str, Any]]) -> dict[str, Any]:
    lo, hi = desc["start"], desc["end"]
    violations: list[str] = []
    elements = []
    ids = set()
    cursor = lo
    for e in data["elements"]:
        el: dict[str, Any] = {"id": e["id"], "type": e["type"], "text": e["text"]}
        ids.add(e["id"])
        span = _place(text, e["text"], lo, hi, cursor)
        if e["text"] and span is None:
            violations.append(f"{e['id']}: text not in description")
        if span:
            el["span"] = list(span)
            cursor = span[0]
        else:
            el["span"] = None
        t = e["type"]
        if t == "LANDMARK":
            el.update(kind=e["kind"], dimensionality=e["dimensionality"])
            if e["kind"] == "toponym" and span:
                hit = [tp for tp in toponyms if tp["start"] <= span[0] and span[1] <= tp["end"]
                       or (span[0] <= tp["start"] and tp["end"] <= span[1])]
                el["toponym_id"] = hit[0]["id"] if hit else None
                el["usage"] = hit[0].get("usage") if hit else None
            if e["kind"] in ("coreference", "implicit") and e["antecedent_text"]:
                p = text.rfind(e["antecedent_text"], 0, lo)
                el["antecedent"] = {"text": e["antecedent_text"],
                                    "span": [p, p + len(e["antecedent_text"])] if p >= 0 else None}
                if p >= 0:
                    hit = [tp for tp in toponyms if tp["start"] <= p < tp["end"]]
                    el["antecedent_id"] = hit[0]["id"] if hit else None
        elif t == "TRAJECTOR":
            el["kind"] = e["kind"]
        elif t == "SPATIAL_INDICATOR":
            el.update(geospatial=e["geospatial"], normalized=e["normalized"])
        elif t in ("DISTANCE", "EXTENT"):
            el.update(value=e["value"], min=e["min"], max=e["max"], unit=e["unit"],
                      verbatim=e["text"], approx=e["approx"])
            if t == "DISTANCE":
                el.update(mode=e["mode"], travel_mode=e["travel_mode"] or None)
            else:
                el.update(measure=e["measure"], of=e["of"] or None)
            nums = {float(n.replace(",", "")) for n in _NUM.findall(e["text"].replace(",", ""))}
            for key in ("value", "min", "max"):
                if e[key] is not None and float(e[key]) not in nums:
                    violations.append(f"{e['id']}: {key} {e[key]} not stated in {e['text']!r}")
        elif t == "DIRECTION":
            deg, res = bearing(e["direction"])
            el.update(value=e["direction"], degrees=deg, resolution=res, frame=e["frame"],
                      sense=e["sense"])
        elif t == "SPATIAL_SPECIFIER":
            el["part"] = e["part"]
        elif t == "SPATIAL_QUALIFIER":
            el["effect"] = e["effect"]
        elements.append(el)

    by_id = {e["id"]: e for e in elements}
    relations = []
    for r in data["relations"]:
        rel = {k: (r[k] or None) if isinstance(r[k], str) and k not in ("id", "class", "geospatial")
               else r[k] for k in r}
        for k in ("indicator", "trajector", "distance", "direction", "distance_2", "direction_2",
                  "specifier", "qualifier", "motion"):
            if rel[k] is not None and rel[k] not in ids:
                violations.append(f"{r['id']}: {k} {rel[k]!r} is not an element")
        for lm in rel["landmarks"]:
            if lm not in ids:
                violations.append(f"{r['id']}: landmark {lm!r} is not an element")
        n_lm, need_d, need_dir, need_spec, need_2 = REQUIRED[r["class"]]
        if len(rel["landmarks"]) < n_lm:
            violations.append(f"{r['id']}: {r['class']} needs {n_lm} landmark(s)")
        if need_d and not rel["distance"]:
            violations.append(f"{r['id']}: {r['class']} needs a distance")
        if need_dir and not rel["direction"]:
            violations.append(f"{r['id']}: {r['class']} needs a direction")
        if need_spec and not rel["specifier"]:
            violations.append(f"{r['id']}: {r['class']} needs a specifier")
        if need_2 and not (rel["distance_2"] and rel["direction_2"]):
            violations.append(f"{r['id']}: {r['class']} needs a second distance and direction")
        if rel["geospatial"] == "geospatial":
            for lm in rel["landmarks"]:
                e = by_id.get(lm)
                if e and e.get("kind") == "toponym" and e.get("usage") not in (None, "literal"):
                    violations.append(f"{r['id']}: landmark {lm} is an associative toponym")
        relations.append(rel)
    combine = data["combine"]
    if (combine == "single") != (len(relations) == 1):
        violations.append(f"combine={combine!r} with {len(relations)} relation(s)")
    return {"combine": combine, "elements": elements, "relations": relations,
            "violations": violations}
