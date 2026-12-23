"""Hand annotation: storage, checks and comparison (decision 45), and the task of labelling roles (schema v3).

The form itself is ``viewer/annotate.py``. This module knows nothing about the web: it keeps the
answers safe and turns them into step-7 records. Marking the places, the step before the roles, is
:mod:`.marking` and uses the same storage; ``task`` in ``project.json`` says which of the two a project is.

**A project is one folder**, outside git because it holds article text::

    project.json            annotators, their personal links, versions, checksum of the articles
    articles.jsonl          the articles with marked references (step-1 format), never changed
    practice_articles.jsonl the made-up practice articles with their solutions, as they were at the start
    answers/<who>.jsonl     one file per annotator
    practice/<who>.jsonl    the same for the practice articles
    resolved/resolved.jsonl final answers where the annotators differed
    backups/<time>/         compressed copies of all answer files

**Nothing is ever overwritten.** An answer file only grows: every save adds one line and is
written through to the disk before it is confirmed. The newest line of a reference counts, the
older ones stay as its history. A line cut off by a crash is reported and passed over. Because
every annotator has a file of their own, the folder can also be used on two computers, and the
files are joined by copying.

**Answers** have the shape of a finished record: every copied text with its place in the article,
``{"text": "2 km", "span": [31, 35]}``. ``finish`` computes the rest with the parser's own
``postprocess``, so hand-made and predicted records can be scored against each other directly.
"""

from __future__ import annotations

import gzip
import hashlib
import itertools
import json
import os
import re
import secrets
import shutil
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import jsonschema

try:
    import fcntl
except ImportError:                      # Windows
    fcntl = None
    import msvcrt

from .roles import LEVEL_NAMES, SLOTS, postprocess, references_to_parse
from .settings import RESOURCES, file_sha256

FORM_VERSION = "2"                       # raise it when a question, its order or its help text changes
SCHEMA = RESOURCES / "schemas/roles_v3.json"
GUIDE = RESOURCES / "annotation/guide_v3.json"
PRACTICE = RESOURCES / "annotation/practice_v3.jsonl"
DEMO = RESOURCES / "annotation/demo_v3.jsonl"
BACKUPS_KEPT = 48
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,30}")
SETS = ("practice", "main")


class ProjectError(ValueError):
    pass


class Conflict(ValueError):
    """The reference was saved elsewhere since this window loaded it."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_through(fd: int) -> None:
    os.fsync(fd)
    if hasattr(fcntl, "F_FULLFSYNC"):                    # macOS: fsync alone may stop at the drive's cache
        try:
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
        except OSError:                                  # not offered by every file system
            pass


# ── one annotator's answers ────────────────────────────────────────────────
class Journal:
    """A file that only grows; the newest line of a reference counts."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self._seen: tuple[int, int] | None = None
        self._latest: dict[str, dict[str, Any]] = {}
        self.broken: list[int] = []

    def lines(self) -> list[dict[str, Any]]:
        """Every readable save, oldest first."""
        out = []
        for line in self.path.read_bytes().split(b"\n") if self.path.exists() else []:
            try:
                rec = json.loads(line)
                rec["key"], rec["n"]
                out.append(rec)
            except (ValueError, KeyError, TypeError):
                pass
        return out

    def latest(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            try:
                st = self.path.stat()
            except FileNotFoundError:
                self._seen, self._latest, self.broken = None, {}, []
                return {}
            if (st.st_mtime_ns, st.st_size) != self._seen:
                latest, broken = {}, []
                for n, line in enumerate(self.path.read_bytes().split(b"\n"), 1):
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                        key, k = rec["key"], rec["n"]
                    except (ValueError, KeyError, TypeError):
                        broken.append(n)
                        continue
                    if key not in latest or k >= latest[key]["n"]:
                        latest[key] = rec
                self._seen, self._latest, self.broken = (st.st_mtime_ns, st.st_size), latest, broken
            return dict(self._latest)

    def append(self, key: str, base: int, body: dict[str, Any]) -> dict[str, Any]:
        """Add one save. ``base`` is the number of the save the window started from."""
        with self._lock:
            have = self.latest().get(key, {}).get("n", 0)
            if have != base:
                raise Conflict(f"{key}: save {have} exists, the window started from {base}")
            rec = {"key": key, "n": base + 1, "saved_at": now(), **body}
            line = json.dumps(rec, ensure_ascii=False).encode("utf-8") + b"\n"
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "ab+") as f:
                f.seek(0, os.SEEK_END)
                if f.tell():
                    f.seek(-1, os.SEEK_END)
                    if f.read(1) != b"\n":               # a line cut off by a crash: keep it, start a new one
                        line = b"\n" + line
                f.write(line)
                f.flush()
                write_through(f.fileno())
                st = os.fstat(f.fileno())
            self._latest[key], self._seen = rec, (st.st_mtime_ns, st.st_size)      # not read again after every save
            return rec


# ── answers ↔ records ──────────────────────────────────────────────────────
_schema = None


def schema() -> dict[str, Any]:
    global _schema
    if _schema is None:
        _schema = json.loads(SCHEMA.read_text())
    return _schema


def _text(v: dict[str, Any] | None) -> str:
    return (v or {}).get("text") or ""


def to_schema(ans: dict[str, Any], level: str) -> dict[str, Any]:
    """The answer as a model would give it: strings only. A missing choice fails the schema."""
    path = {"path_trigger": _text(ans.get("path_trigger")), "path_role": ans.get("path_role")}
    if level == "toponym":
        return path
    return {"relations": [{
        **{f: _text(r.get(f)) for f in SLOTS},
        "qualifiers": [_text(q) for q in r.get("qualifiers") or []],
        "landmarks": [{"text": _text(x), "refers_to": x.get("refers_to") or ""} for x in r.get("landmarks") or []],
        "junction": bool(r.get("junction")), "class": r.get("class"), "ambiguous": bool(r.get("ambiguous")),
    } for r in ans.get("relations") or []], "combine": ans.get("combine") or "all", **path}


def from_record(rec: dict[str, Any]) -> dict[str, Any]:
    """The answer inside a finished record, for the practice solutions."""
    cut = lambda v: v and {"text": v["text"], "span": v["span"]}                          # noqa: E731
    return {"relations": [{
        **{f: cut(r[f]) for f in SLOTS}, "qualifiers": [cut(q) for q in r["qualifiers"]],
        "landmarks": [{"text": x["text"], "span": x["span"], "refers_to": x["refers_to"]} for x in r["landmarks"]],
        "junction": r["junction"], "class": r["class"], "ambiguous": r["ambiguous"]} for r in rec["relations"]],
        "combine": rec["combine"],
        "path_trigger": rec["path_trigger"] and {"text": rec["path_trigger"], "span": rec["path_trigger_span"]},
        "path_role": rec["path_role"]}


def misplaced(text: str, ref: dict[str, Any], ans: dict[str, Any]) -> list[str]:
    """Copied texts that do not stand where the answer says. The form cannot produce them."""
    bad = []

    def look(v, what, lo=0, hi=len(text)):
        if v and v.get("span") is not None:
            a, b = v["span"]
            if not (lo <= a < b <= hi) or text[a:b] != v["text"]:
                bad.append(what)
        elif _text(v):
            bad.append(what)

    for r in ans.get("relations") or []:
        for f in SLOTS:
            look(r.get(f), f, ref["start"], ref["end"])
        for q in r.get("qualifiers") or []:
            look(q, "qualifiers", ref["start"], ref["end"])
        for x in r.get("landmarks") or []:
            look(x, "landmarks", ref["start"], ref["end"])
            if x.get("refers_to") and x["refers_to"] not in text:
                bad.append("refers_to")
    look(ans.get("path_trigger"), "path_trigger")
    return bad


def finish(article: dict[str, Any], ref: dict[str, Any], ans: dict[str, Any]) -> dict[str, Any]:
    """The step-7 record of an answer. Texts stay where the annotator marked them; ``refers_to``
    is placed by the parser's rule (nearest mention before the description)."""
    level = ref["level"]
    data = to_schema(ans, level)
    sch = schema()
    if level == "toponym":
        keys = ("path_trigger", "path_role")
        sch = {**sch, "required": list(keys), "properties": {k: sch["properties"][k] for k in keys}}
    jsonschema.validate(data, sch)
    tops = [g for g in article["gold"] if g["level"] == "toponym"]
    rec = postprocess(article["text"], ref, data, tops)
    for r, a in zip(rec["relations"], ans.get("relations") or []):
        for f in SLOTS:
            if r[f]:
                r[f]["span"] = list(a[f]["span"])
        for q, p in zip(r["qualifiers"], a["qualifiers"]):
            q["span"] = list(p["span"])
        for x, p in zip(r["landmarks"], a["landmarks"]):
            if p.get("span"):
                x["span"] = list(p["span"])
            at = x["refers_to_span"] or x["span"]
            hit = next((t for t in tops if at and t["start"] < at[1] and at[0] < t["end"]), None)
            x["toponym_id"] = hit and hit["id"]
    if rec["path_trigger"]:
        rec["path_trigger_span"] = list(ans["path_trigger"]["span"])
    return rec


_PLAIN = [                                               # violation → what to tell the annotator, and where to fix it
    (r"(\w+) needs a landmark", "{0} needs a landmark. Mark it, or say that it is left out.", "words"),
    (r"BETWEEN needs two landmarks", "BETWEEN needs two landmarks.", "words"),
    (r"a junction needs two landmarks", "A junction needs two landmarks.", "words"),
    (r"BETWEEN with a junction", "A place between two landmarks is not at a junction.", "class"),
    (r"OFFSET needs a distance or a direction", "OFFSET needs a distance or a direction.", "words"),
    (r"OFFSET_ALONG needs a distance", "OFFSET_ALONG needs a distance.", "words"),
    (r"(\w+) with a distance", "{0} cannot have a distance. With a distance the class is OFFSET, OFFSET_ALONG or NEAR.", "class"),
    (r"(\w+) with a direction", "{0} cannot have a direction. With a direction the class is usually OFFSET.", "class"),
    (r"a qualifier that stands alone", "A qualifier never stands alone. If only the landmark is left without the word, it is the "
     "indicator.", "words"),
    (r"landmark (.+) is an associative toponym", "The landmark {0} is only part of another name.", "words"),
]


def problems(article: dict[str, Any], ref: dict[str, Any], ans: dict[str, Any]) -> list[dict[str, Any]]:
    """What is still missing or does not fit, in plain words, with the step where it is fixed."""
    out = []
    say = lambda text, step, r=None: out.append({"text": text, "step": step, "relation": r})   # noqa: E731
    if ref["level"] == "description":
        rels = ans.get("relations") or []
        if not rels:
            say("There is no relation yet.", "count")
        for i, r in enumerate(rels):
            if not r.get("class"):
                say("The class is missing.", "class", i)
        if len(rels) > 1 and not ans.get("combine"):
            say("It is not said how the relations work together.", "combine")
    if not ans.get("path_role"):
        say("The role in the path is missing.", "role" if ans.get("path_trigger") else "trigger")
    if out:
        return out
    for v in finish(article, ref, ans)["violations"]:
        m = re.match(r"r(\d+): (.*)", v)
        i, v = (int(m[1]) - 1, m[2]) if m else (None, v)
        for pat, plain, step in _PLAIN:
            hit = re.fullmatch(pat, v)
            if hit:
                say(plain.format(*hit.groups()), step, i)
                break
        else:
            say(v, "trigger" if v.startswith("path") else "combine" if v.startswith("combine") else "words", i)
    return out


# ── two answers side by side ───────────────────────────────────────────────
REL_FIELDS = ("class", "landmarks", "refers_to", "indicator", "qualifiers", "distance", "direction", "part",
              "junction", "ambiguous")


def _value(rel: dict[str, Any], f: str) -> tuple:
    if f in SLOTS:
        v = rel.get(f)
        return (_text(v), tuple(v["span"])) if v else ()
    if f == "qualifiers":
        return tuple(sorted((q["text"], tuple(q["span"])) for q in rel.get(f) or []))
    if f == "landmarks":
        return tuple(sorted((x["text"], tuple(x["span"] or ())) for x in rel.get(f) or []))
    if f == "refers_to":
        return tuple(sorted(x.get("refers_to") or "" for x in rel.get("landmarks") or [] if x.get("refers_to")))
    return (rel.get(f) or False,)


def shown(rel: dict[str, Any], f: str) -> str:
    if f in SLOTS:
        return _text(rel.get(f))
    if f == "qualifiers":
        return ", ".join(q["text"] for q in rel.get(f) or [])
    if f == "landmarks":
        return ", ".join(x["text"] or "left out" for x in rel.get(f) or [])
    if f == "refers_to":
        return ", ".join(x["refers_to"] for x in rel.get("landmarks") or [] if x.get("refers_to"))
    v = rel.get(f)
    return v if isinstance(v, str) else "yes" if v else "no"


def align(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> list[tuple[int | None, int | None]]:
    """The pairing of two lists of relations with the most equal fields; order does not count."""
    same = [[sum(_value(x, f) == _value(y, f) for f in REL_FIELDS) + 5 * (_value(x, "landmarks") == _value(y, "landmarks"))
             for y in b] for x in a]
    small, big = (range(len(a)), range(len(b))) if len(a) <= len(b) else (range(len(b)), range(len(a)))
    score = lambda p: sum(same[i][j] if len(a) <= len(b) else same[j][i] for i, j in zip(small, p))   # noqa: E731
    best = max(itertools.permutations(big, len(small)), key=score, default=())
    pairs = [(i, j) if len(a) <= len(b) else (j, i) for i, j in zip(small, best)]
    left = {x for x, _ in pairs}, {y for _, y in pairs}
    return sorted(pairs) + [(i, None) for i in range(len(a)) if i not in left[0]] + \
        [(None, j) for j in range(len(b)) if j not in left[1]]


def differences(a: dict[str, Any], b: dict[str, Any], level: str) -> list[dict[str, Any]]:
    """The fields in which two answers differ. Triggers count as equal if they overlap: how many
    words belong to a trigger is not fixed by the guide."""
    out = []
    if level == "description":
        ra, rb = a.get("relations") or [], b.get("relations") or []
        for i, j in align(ra, rb):
            if i is None or j is None:
                only = ra[i] if j is None else rb[j]
                text = " ".join(x for x in (only["class"], shown(only, "indicator"), shown(only, "landmarks")) if x)
                out.append({"field": "relation", "relation": i if j is None else j,
                            "a": text if j is None else "", "b": "" if j is None else text})
                continue
            out += [{"field": f, "relation": i, "a": shown(ra[i], f), "b": shown(rb[j], f)}
                    for f in REL_FIELDS if _value(ra[i], f) != _value(rb[j], f)]
        if len(ra) == len(rb) > 1 and a.get("combine") != b.get("combine"):
            out.append({"field": "combine", "relation": None, "a": a.get("combine"), "b": b.get("combine")})
    ta, tb = a.get("path_trigger"), b.get("path_trigger")
    if bool(ta) != bool(tb) or (ta and not (ta["span"][0] < tb["span"][1] and tb["span"][0] < ta["span"][1])):
        out.append({"field": "path_trigger", "relation": None, "a": _text(ta), "b": _text(tb)})
    if a.get("path_role") != b.get("path_role"):
        out.append({"field": "path_role", "relation": None, "a": a.get("path_role"), "b": b.get("path_role")})
    return out


# ── the project ────────────────────────────────────────────────────────────
def check_articles(arts: list[dict[str, Any]]) -> None:
    seen = set()
    for a in arts:
        if a["doc_id"] in seen:
            raise ProjectError(f"{a['doc_id']} is there twice")
        seen.add(a["doc_id"])
        ids = [g["id"] for g in a["gold"]]
        if len(ids) != len(set(ids)):
            raise ProjectError(f"{a['doc_id']}: a reference id is used twice")
        for g in a["gold"]:
            if g["level"] not in LEVEL_NAMES:
                raise ProjectError(f"{a['doc_id']} {g['id']}: unknown level {g['level']!r}")
            if a["text"][g["start"]:g["end"]] != g["text"]:
                raise ProjectError(f"{a['doc_id']} {g['id']}: the text is not at its place")
    if not any(references_to_parse(a["gold"], True) for a in arts):
        raise ProjectError("no marked reference in these articles")


def view(line: dict[str, Any] | None) -> dict[str, Any] | None:
    """What the form gets of one save."""
    return line and {k: line[k] for k in ("n", "status", "answer", "note", "flag", "seconds", "saved_at")}


class Project:
    """A folder with the articles, each person's answers and the final decisions. This class holds the task
    "roles", with one answer per marked reference; ``marking.MarkProject`` holds the task "places"."""

    TASK, FORM, GUIDE, PRACTICE = "roles", FORM_VERSION, GUIDE, PRACTICE

    def __init__(self, root: Path):
        self.root = Path(root)
        try:
            self.meta = json.loads((self.root / "project.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ProjectError(f"no project in {self.root}") from None
        if self.meta.get("task", "roles") != self.TASK:
            raise ProjectError(f"{self.root} is a project for the task {self.meta['task']!r}, not {self.TASK!r}")
        self.articles = {}
        for kind, name in (("main", "articles"), ("practice", "practice_articles")):
            path = self.root / f"{name}.jsonl"
            if not path.exists() or file_sha256(path) != self.meta[f"{name}_sha256"]:
                raise ProjectError(f"{path.name} is missing or was changed after the project was made; the marked places "
                                   "could be wrong now. Put the original file back.")
            self.articles[kind] = {a["doc_id"]: a for a in read_jsonl(path)}
        self._journals: dict[Path, Journal] = {}
        self._backed_up = 0.0
        self._lock = threading.Lock()

    # ── making one ──
    @classmethod
    def create(cls, root: Path, articles: Path, annotators: list[str], practice: bool = True) -> "Project":
        root = Path(root)
        if root.exists() and any(root.iterdir()):
            raise ProjectError(f"{root} exists already and is not empty")
        for n in annotators:
            if not NAME.fullmatch(n) or n == "resolved":
                raise ProjectError(f"{n!r}: use small letters, digits, - and _ for a name")
        if len(set(annotators)) != len(annotators) or not annotators:
            raise ProjectError("every annotator needs a name of their own")
        cls.check_articles(read_jsonl(articles))
        root.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(articles, root / "articles.jsonl")
        shutil.copyfile(cls.PRACTICE, root / "practice_articles.jsonl")
        meta = {"name": root.name, "task": cls.TASK, "created_at": now(), "form": cls.FORM, "practice_first": practice,
                **cls.versions(), "guide_sha256": file_sha256(cls.GUIDE),
                "articles_sha256": file_sha256(root / "articles.jsonl"),
                "practice_articles_sha256": file_sha256(root / "practice_articles.jsonl"),
                "annotators": {n: secrets.token_urlsafe(9) for n in annotators},
                "coordinator": secrets.token_urlsafe(9)}
        tmp = root / "project.json.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(meta, indent=1, ensure_ascii=False))
            f.flush()
            write_through(f.fileno())
        os.replace(tmp, root / "project.json")
        return cls(root)

    @property
    def names(self) -> list[str]:
        return list(self.meta["annotators"])

    def who(self, token: str) -> str | None:
        """The annotator of a personal link, "" for the coordinator, None for nobody."""
        same = lambda t: secrets.compare_digest(t.encode(), token.encode())               # noqa: E731
        if same(self.meta["coordinator"]):
            return ""
        return next((n for n, t in self.meta["annotators"].items() if same(t)), None)

    def journal(self, kind: str, who: str = "resolved") -> Journal:
        folder = {"main": "answers", "practice": "practice", "resolved": "resolved"}[kind]
        return self._journals.setdefault(p := self.root / folder / f"{who}.jsonl", Journal(p))

    # ── the task ──
    check_articles = staticmethod(check_articles)
    DATA = {"schema": SCHEMA.name}                       # what every save records besides the form version

    @classmethod
    def versions(cls) -> dict[str, str]:
        return {"schema": SCHEMA.name, "schema_sha256": file_sha256(SCHEMA)}

    def changed(self) -> list[tuple[str, bool]]:
        return [("schema", self.meta["schema_sha256"] == file_sha256(SCHEMA))]

    def misplaced(self, art, ref, answer) -> list[str]:
        return misplaced(art["text"], ref, answer)

    def problems(self, art, ref, answer) -> list[dict[str, Any]]:
        return problems(art, ref, answer)

    def may_stay_open(self, ref, answer) -> bool:
        """True if an answer that breaks a rule can be saved with a note."""
        return answer_complete(answer, ref["level"])

    def payload(self, kind: str, who: str) -> list[dict[str, Any]]:
        """The articles for the form, with this person's own answers."""
        have = self.journal(kind, who).latest() if who else {}
        return [{**{k: a.get(k) for k in ("title", "date", "text")}, "doc": d,
                 "refs": [{"key": f"{d}|{r['id']}", **{k: r[k] for k in ("start", "end", "text", "level")},
                           "saved": view(have.get(f"{d}|{r['id']}"))} for r in self.refs(kind, d)]}
                for d in self.order(kind, who) for a in [self.articles[kind][d]]]

    def feedback(self, key: str, answer: dict[str, Any]) -> dict[str, Any]:
        art, ref = self.find("practice", key)
        sol, why = practice_solution(art, ref)
        return {"solution": sol, "why": why, "differences": differences(answer, sol, ref["level"])}

    def comparison(self) -> list[dict[str, Any]]:
        """The articles for the coordinator, with both answers and the final one."""
        rows = {c["key"]: c for c in self.compared()}
        arts = self.payload("main", "")
        for r in (r for a in arts for r in a["refs"]):
            c = rows.get(r["key"])
            r["compare"] = c and {**{k: c[k] for k in ("names", "agreed", "differences")},
                                  "answers": {n: view(x) for n, x in c["answers"].items()},
                                  "resolved": c["resolved"] and {**view(c["resolved"]), "origin": c["resolved"].get("origin")}}
        return arts

    # ── what is to be done ──
    def order(self, kind: str, who: str) -> list[str]:
        """Practice from easy to hard; the articles in an order of each annotator's own, so that
        practice and tiredness do not fall on the same articles for everyone."""
        docs = list(self.articles[kind])
        if kind == "practice" or not who:
            return docs
        return sorted(docs, key=lambda d: hashlib.sha256(f"{who}\n{d}".encode()).hexdigest())

    def refs(self, kind: str, doc: str) -> list[dict[str, Any]]:
        return references_to_parse(self.articles[kind][doc]["gold"], True)

    def keys(self, kind: str) -> list[str]:
        return [f"{d}|{r['id']}" for d in self.articles[kind] for r in self.refs(kind, d)]

    def find(self, kind: str, key: str) -> tuple[dict[str, Any], dict[str, Any]]:
        doc, _, rid = key.rpartition("|")
        kind = "main" if kind == "resolved" else kind
        art = self.articles[kind].get(doc)
        ref = next((r for r in self.refs(kind, doc) if str(r["id"]) == rid), None) if art else None
        if ref is None:
            raise ProjectError(f"unknown reference {key!r}")
        return art, ref

    def progress(self, kind: str, who: str) -> dict[str, int]:
        have, keys = self.journal(kind, who).latest(), self.keys(kind)
        return {"done": sum(have.get(k, {}).get("status") == "done" for k in keys), "of": len(keys)}

    def practice_score(self, who: str) -> dict[str, int]:
        """Practice places done, and how many were like the guide at the first try, before the solution was shown."""
        same, seen = 0, set()
        for line in self.journal("practice", who).lines():
            if line["status"] == "done" and line["key"] not in seen:
                seen.add(line["key"])
                art, ref = self.find("practice", line["key"])
                same += not differences(line["answer"], practice_solution(art, ref)[0], ref["level"])
        return {**self.progress("practice", who), "same": same}

    def unlocked(self, who: str) -> bool:
        p = self.progress("practice", who)
        return not self.meta.get("practice_first", True) or p["done"] == p["of"]

    def all_done(self) -> bool:
        return all((p := self.progress("main", n))["done"] == p["of"] for n in self.names)

    def closed(self) -> bool:
        """The first final decision closes the answers: agreement must rest on what each person decided alone."""
        return bool(self.journal("resolved").latest())

    # ── saving ──
    def save(self, kind: str, who: str, key: str, base: int, status: str, answer: dict[str, Any],
             note: str = "", flag: bool = False, seconds: float = 0, origin: str | None = None) -> dict[str, Any]:
        """Check and store one answer. A draft may be incomplete; a finished answer needs a note
        if a check still fails."""
        art, ref = self.find(kind, key)
        if kind == "main" and self.closed():
            raise ProjectError("the comparison has started, so the answers are closed")
        if status not in ("draft", "done"):
            raise ProjectError(f"unknown status {status!r}")
        wrong = self.misplaced(art, ref, answer)
        if wrong:
            raise ProjectError("the marked words are not at their place: " + ", ".join(wrong))
        note = note.strip()
        open_points = [p for p in self.problems(art, ref, answer) if not p.get("look")] if status == "done" else []
        if open_points and not (note and self.may_stay_open(ref, answer)):
            raise ProjectError("; ".join(p["text"] for p in open_points))
        body = {"annotator": who or "resolved", "status": status, "answer": answer, "note": note, "flag": bool(flag),
                "seconds": round(float(seconds), 1), "form": self.FORM, **self.DATA}
        if origin:
            body["origin"] = origin
        if open_points:
            body["open"] = [p["text"] for p in open_points]
        rec = self.journal(kind, who or "resolved").append(key, base, body)
        self.backup(every=3600)
        return rec

    def backup(self, every: float = 0) -> Path | None:
        """A compressed copy of all answer files, at most one per ``every`` seconds; the newest 48 are kept."""
        with self._lock:
            t = datetime.now().timestamp()
            if every and t - self._backed_up < every:
                return None
            files = [p for d in ("answers", "practice", "resolved") for p in sorted((self.root / d).glob("*.jsonl"))]
            self._backed_up = t
            if not files:
                return None
            base = self.root / "backups"
            to = base / datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
            for p in files:
                (to / p.parent.name).mkdir(parents=True, exist_ok=True)
                with open(p, "rb") as src, gzip.open(to / p.parent.name / f"{p.name}.gz", "wb") as dst:
                    shutil.copyfileobj(src, dst)
            for old in sorted(x for x in base.iterdir() if re.fullmatch(r"\d{4}-\d\d-\d\dT[\d-]{8}", x.name))[:-BACKUPS_KEPT]:
                shutil.rmtree(old)
            return to

    def warnings(self) -> list[str]:
        """What someone should look at before going on: a form that changed, unreadable lines, files of
        unknown origin."""
        out = [f"The {what} changed after this project was made, so later answers were given under other conditions."
               for what, same in (("questions", self.meta["form"] == self.FORM),
                                  ("guideline texts", self.meta["guide_sha256"] == file_sha256(self.GUIDE)),
                                  *self.changed()) if not same]
        for d in ("answers", "practice", "resolved"):
            for p in sorted((self.root / d).glob("*")):
                known = p.suffix == ".jsonl" and (p.stem in self.names if d != "resolved" else p.stem == "resolved")
                if not known:
                    out.append(f"The file {d}/{p.name} belongs to no annotator and is not read. A sync program may have made it.")
                    continue
                j = self.journal("main" if d == "answers" else d, p.stem)
                j.latest()
                if j.broken:
                    out.append(f"The file {d}/{p.name} has an unreadable line ({', '.join(map(str, j.broken))}). The "
                               "save before it counts.")
        return out

    # ── comparing and writing out ──
    def compared(self) -> list[dict[str, Any]]:
        """Every reference finished by at least two annotators, with the first pair's differences.
        A flag also asks for a look."""
        have = {n: self.journal("main", n).latest() for n in self.names}
        final = self.journal("resolved").latest()
        out = []
        for key in self.keys("main"):
            got = {n: have[n][key] for n in self.names if have[n].get(key, {}).get("status") == "done"}
            if len(got) < 2:
                continue
            _, ref = self.find("main", key)
            names = list(got)
            diffs = {n: differences(got[names[0]]["answer"], got[n]["answer"], ref["level"]) for n in names[1:]}
            out.append({"key": key, "names": names, "answers": got, "differences": diffs,
                        "agreed": not any(diffs.values()) and not any(g["flag"] for g in got.values()),
                        "resolved": final.get(key)})
        return out

    def export(self) -> dict[str, Any]:
        """Step-7 records: one file per annotator, and ``gold.jsonl`` with the agreed and resolved ones."""
        report: dict[str, Any] = {"annotators": {}, "gold": {"agreed": 0, "resolved": 0, "open": 0}}

        def record(key, line, **more):
            art, ref = self.find("main", key)
            rec = finish(art, ref, line["answer"])
            return {"description_id": ref["id"], "doc_id": art["doc_id"], "level": ref["level"],
                    "span": [ref["start"], ref["end"]], "text": ref["text"], "status": "ok", **rec,
                    "note": line["note"], "flag": line["flag"], "seconds": line["seconds"], "form": line["form"],
                    "schema": line["schema"], **more}

        for n in self.names:
            have = self.journal("main", n).latest()
            recs = [record(k, have[k], annotator=n) for k in self.keys("main") if have.get(k, {}).get("status") == "done"]
            self.write(n, recs)
            report["annotators"][n] = len(recs)
        gold = []
        for c in self.compared():
            fin = c["resolved"]
            if fin and fin["status"] == "done":
                gold.append(record(c["key"], fin, source="resolved", origin=fin.get("origin")))
                report["gold"]["resolved"] += 1
            elif c["agreed"]:
                gold.append(record(c["key"], c["answers"][c["names"][0]], source="agreed"))
                report["gold"]["agreed"] += 1
            else:
                report["gold"]["open"] += 1
        self.write("gold", gold)
        return report

    def write(self, name: str, recs: list[dict[str, Any]]) -> None:
        to = self.root / "export"
        to.mkdir(exist_ok=True)
        tmp = to / f"{name}.jsonl.tmp"
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
        os.replace(tmp, to / f"{name}.jsonl")


def open_project(root: Path) -> Project:
    """The project in a folder, for the task it was made for."""
    from .marking import MarkProject
    try:
        task = json.loads((Path(root) / "project.json").read_text(encoding="utf-8")).get("task", "roles")
    except FileNotFoundError:
        raise ProjectError(f"no project in {root}") from None
    return (MarkProject if task == "places" else Project)(root)


def answer_complete(ans: dict[str, Any], level: str) -> bool:
    """Every choice is made, so that a record can be built even if a check fails."""
    try:
        data = to_schema(ans, level)
        if level == "description":
            jsonschema.validate(data, schema())
            return bool(data["relations"]) and (len(data["relations"]) < 2 or bool(ans.get("combine")))
        return data["path_role"] in schema()["properties"]["path_role"]["enum"]
    except jsonschema.ValidationError:
        return False


def only_one(root: Path):
    """An exclusive lock on this computer, so that a project is never served twice. Kept outside the
    folder, because the folder may be synced. Released when the process ends."""
    name = hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()[:16]
    f = open(Path(tempfile.gettempdir()) / f"annotate-{name}.lock", "w")
    try:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        raise ProjectError("this project is already open in another window of the terminal") from None
    return f


def practice_solution(art: dict[str, Any], ref: dict[str, Any]) -> tuple[dict[str, Any], str]:
    sol = art["solutions"][str(ref["id"])]
    data = {"relations": [], "combine": "all", **{k: v for k, v in sol.items() if k != "why"}}
    tops = [g for g in art["gold"] if g["level"] == "toponym"]
    return from_record(postprocess(art["text"], ref, data, tops)), sol["why"]
