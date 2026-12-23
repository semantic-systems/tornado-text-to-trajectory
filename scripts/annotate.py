"""The annotation form — a tool, not a pipeline stage. Two tasks: marking the places of an article (decision 48) and
labelling the roles of the marked places (decision 45).

    python scripts/annotate.py demo places                                  # try it, made-up texts only
    python scripts/annotate.py demo roles
    python scripts/annotate.py new test --task places --articles FILE --annotators kai julian
    python scripts/annotate.py serve test                                   # prints one personal link per person
    python scripts/annotate.py status test
    python scripts/annotate.py export test                                  # each person's answers and the final ones
    python scripts/annotate.py new test_roles --task roles --articles data/annotation/test/export/gold.jsonl --annotators kai julian

FILE holds articles in the step-1 format (``doc_id``, ``title``, ``date``, ``text``). For ``places`` the form shows the plain
text; marks in the file (``gold``) are never shown and never exported. For ``roles`` it needs them: ``export`` of a finished
``places`` project writes such a file. Projects are kept in ``data/annotation/<name>/``, outside git, because they hold
article text. ``demo`` uses the packaged practice and demo articles, all made up.

The server listens on this computer only. ``--host 0.0.0.0`` opens it to the local network: only in a network you trust,
because the links and texts travel unencrypted. Two people on two computers need no common server: copy the project folder
before the start, let each use their own link, and copy ``answers/<name>.jsonl`` and ``practice/<name>.jsonl`` back.
"""

from __future__ import annotations

import argparse
import socket
import sys
from pathlib import Path

import _bootstrap  # noqa: F401

from tornado_dataset import config
from tornado_dataset.locref import annotation as an, marking as mk

PORT = 8810
TASKS = {"places": (mk.MarkProject, mk.DEMO, "demo_places"), "roles": (an.Project, an.DEMO, "demo")}


def status(p: an.Project) -> None:
    for n in p.names:
        a, b = p.progress("practice", n), p.progress("main", n)
        print(f"  {n:<16} practice {a['done']}/{a['of']}   annotation {b['done']}/{b['of']}")
    for w in p.warnings():
        print(f"  ! {w}")


def serve(p: an.Project, host: str, port: int | None) -> int:
    import logging

    from werkzeug.serving import make_server

    from tornado_dataset.viewer.annotate import create_annotation_app
    logging.getLogger("werkzeug").setLevel(logging.ERROR)   # the request log would repeat the personal links
    lock = an.only_one(p.root)                               # held until the process ends
    saved = p.backup()
    app = create_annotation_app(p)
    for port in ([port] if port else range(PORT, PORT + 10)):       # another project may be open on the first one
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
            except OSError:
                continue
        server = make_server(host, port, app, threaded=True)
        break
    else:
        print("the port is in use; choose another one with --port")
        return 2
    shown = host
    if host == "0.0.0.0":
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            try:
                s.connect(("192.0.2.1", 9))                  # sends nothing; asks which address would be used
                shown = s.getsockname()[0]
            except OSError:
                shown = "127.0.0.1"
    print(f"\n  Project {p.meta['name']} ({p.TASK})   {p.root}")
    if saved:
        print(f"  Backup  {saved}")
    status(p)
    print("\n  Personal links (one for each person, do not share them further):")
    for n, t in p.meta["annotators"].items():
        print(f"    {n:<16} http://{shown}:{port}/a/{t}/")
    print(f"    {'comparison':<16} http://{shown}:{port}/a/{p.meta['coordinator']}/")
    print("\n  Stop with Ctrl+C. Every answer is already saved.\n", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        lock.close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=config.DATA_DIR / "annotation", help="folder of the projects")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("new")
    c.add_argument("name")
    c.add_argument("--task", choices=TASKS, required=True)
    c.add_argument("--articles", type=Path, required=True)
    c.add_argument("--annotators", nargs="+", required=True)
    c.add_argument("--no-practice", action="store_true", help="do not ask for the practice articles first")
    for name in ("demo", "serve"):
        c = sub.add_parser(name)
        c.add_argument(*(("name",) if name == "serve" else ("task",)), **({} if name == "serve" else {"choices": TASKS}))
        c.add_argument("--host", default="127.0.0.1")
        c.add_argument("--port", type=int, help=f"default: the first free one from {PORT}")
    for name in ("status", "export"):
        sub.add_parser(name).add_argument("name")
    a = ap.parse_args()
    try:
        if a.cmd == "new":
            p = TASKS[a.task][0].create(a.root / a.name, a.articles, a.annotators, not a.no_practice)
            print(f"made {p.root}: {len(p.articles['main'])} articles" + ("" if a.task == "places" else f", {len(p.keys('main'))} marked references"))
            return 0
        if a.cmd == "demo":
            cls, articles, name = TASKS[a.task]
            root = a.root / name
            p = cls(root) if (root / "project.json").exists() else cls.create(root, articles, ["kai", "julian"])
            return serve(p, a.host, a.port)
        p = an.open_project(a.root / a.name)
        if a.cmd == "serve":
            return serve(p, a.host, a.port)
        status(p)
        if a.cmd == "export":
            r = p.export()
            g = r["gold"]
            print(f"  written to {p.root / 'export'}: " + ", ".join(f"{n} {k}" for n, k in r["annotators"].items())
                  + f"; final {'marks' if p.TASK == 'places' else 'answers'} {g['agreed']} agreed, {g['resolved']} resolved, {g['open']} still differ"
                  + (f"; {r['articles']} finished articles in gold.jsonl" if p.TASK == "places" else ""))
            for x in r.get("problems", []):
                print(f"  ! {x} This article is not in gold.jsonl.")
        return 0
    except an.ProjectError as exc:
        print(f"error: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
