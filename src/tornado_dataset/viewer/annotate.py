"""The annotation form: marking the places of an article (decision 48) and their roles (decision 45).

A small local web app: one article at a time, one question at a time, with the rules and
examples that belong to the question beside it. Storage and checks are in ``locref/annotation.py``
(roles) and ``locref/marking.py`` (places); the texts of the help are in
``locref/resources/annotation/``. Both tasks share these addresses; the page loads the script of
the project's task.

* **Personal links.** ``/a/<token>/`` opens the form as one annotator. The token stands in every
  address, so two people can work in two tabs of one browser without mixing up their answers. An
  annotator never receives another annotator's answers. The coordinator's link opens the
  comparison, and only after everybody has finished.
* **Nothing leaves the computer.** Every file comes from this server, and the browser is told to
  refuse any other address (Content-Security-Policy).
"""

from __future__ import annotations

import json

from flask import Flask, abort, jsonify, render_template, request

from ..locref import annotation as an


def create_annotation_app(project: an.Project) -> Flask:
    app = Flask(__name__)
    app.config.update(SEND_FILE_MAX_AGE_DEFAULT=0, MAX_CONTENT_LENGTH=2_000_000)
    guide = json.loads(project.GUIDE.read_text(encoding="utf-8"))

    def person(token: str) -> str:
        who = project.who(token)
        if who is None:
            abort(404)
        return who

    def annotator(token: str, kind: str) -> str:
        who = person(token)
        if not who or kind not in an.SETS:
            abort(404)
        if kind == "main" and not project.unlocked(who):
            abort(403)
        return who

    @app.after_request
    def headers(resp):
        resp.headers["Content-Security-Policy"] = ("default-src 'none'; script-src 'self'; style-src 'self' "
                                                   "'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
                                                   "base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.errorhandler(an.Conflict)
    def conflict(exc):
        return jsonify(error=str(exc)), 409

    @app.errorhandler(an.ProjectError)
    def refused(exc):
        return jsonify(error=str(exc)), 422

    @app.errorhandler(403)
    def not_yet(_):
        return jsonify(error="not open yet"), 403

    @app.errorhandler(404)
    def missing(_):
        if "/api/" in request.path:
            return jsonify(error="not found"), 404
        return render_template("annotate_nolink.html"), 404

    @app.get("/a/<token>/")
    def page(token):
        person(token)
        return render_template("annotate.html", form=project.FORM)

    @app.get("/a/<token>/api/me")
    def me(token):
        who = person(token)
        base = {"project": project.meta["name"], "task": project.TASK, "guide": guide, "form": project.FORM}
        if not who:
            return jsonify(**base, coordinator=True, all_done=project.all_done(), warnings=project.warnings(),
                           people=[{"name": n, "practice": project.practice_score(n),
                                    "main": project.progress("main", n)} for n in project.names])
        return jsonify(**base, name=who, unlocked=project.unlocked(who), closed=project.closed(),
                       practice=project.progress("practice", who), main=project.progress("main", who))

    @app.get("/a/<token>/api/set/<kind>")
    def load(token, kind):
        who = annotator(token, kind)
        return jsonify(articles=project.payload(kind, who))

    @app.post("/a/<token>/api/check/<kind>")
    def check(token, kind):
        who = person(token)
        if who:
            annotator(token, kind)
        b = request.get_json()
        return jsonify(problems=project.problems(*project.find(kind, b["key"]), b["answer"]))

    @app.post("/a/<token>/api/save/<kind>")
    def save(token, kind):
        who = person(token)
        if kind == "resolved":
            if who or not project.all_done():
                abort(403)
        else:
            who = annotator(token, kind)
        b = request.get_json()
        rec = project.save(kind, who, b["key"], int(b["base"]), b["status"], b["answer"], b.get("note") or "",
                           bool(b.get("flag")), b.get("seconds") or 0, b.get("origin"))
        more = project.feedback(b["key"], b["answer"]) if kind == "practice" and b["status"] == "done" else {}
        return jsonify(saved=an.view(rec), **more)

    @app.get("/a/<token>/api/compare")
    def compare(token):
        if person(token):
            abort(404)
        if not project.all_done():
            abort(403)
        return jsonify(articles=project.comparison())

    return app
