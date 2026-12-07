"""Step 6 — the LLM adjudicator for disputed decisions (D7).

It sees the whole article, the guidelines (the same definitions block the
extractor uses, read from the extractor prompt so the two can never drift
apart), every candidate span of the disputed cluster with who proposed it, and
the trigger that fired. It accepts or rejects, may fix the boundary, sets level
and usage, and states its reason, which is carried into the output record.

A corrected boundary is accepted only if its text occurs verbatim and overlaps
the cluster's candidate spans; otherwise the rule boundary is kept and the
record says so (``boundary_unplaced``). A failed or invalid answer leaves the
rule decision in place (``decided_by = "vote_fallback"``) and is counted.
"""

from __future__ import annotations

import json
import re
from typing import Any

import jsonschema

from .extract import fill, load_prompt
from .llm import Client
from .settings import Settings
from .vote import Decision

_DEFS = re.compile(r"(Definitions.*?)\n\s*Output rules", re.S)


def definitions(settings: Settings) -> str:
    _, user = load_prompt(settings.resource(settings["extractor"]["prompt"]))
    m = _DEFS.search(user)
    if not m:
        raise ValueError("extractor prompt has no 'Definitions … Output rules' block")
    return m.group(1).strip()


class Adjudicator:
    def __init__(self, settings: Settings, client: Client):
        self.s = settings
        self.client = client
        self.system, self.user = load_prompt(settings.resource(settings["adjudicator"]["prompt"]))
        self.schema = json.loads(settings.resource(settings["adjudicator"]["schema"]).read_text())
        self.defs = definitions(settings)
        self.max_tokens = int(settings["llm"]["max_tokens_adjudicate"])

    def prompt(self, article: dict[str, Any], d: Decision, others: list[Decision] = ()) -> tuple[str, str]:
        """``others``: overlapping names only the NER members proposed (prompt v3 shows them)."""
        lines = []
        for c in d.candidates:
            lines.append(f"- {c['source']}: \"{c['text']}\" (characters {c['start']}–{c['end']})")
        text, n = article["text"], int(self.s["adjudicator"]["context_chars"]) // 2
        lo, hi = text.rfind(" ", 0, max(0, d.start - n)) + 1, text.find(" ", d.end + n)      # whole words
        context = f"{text[lo:d.start]}[[{text[d.start:d.end]}]]{text[d.end:hi if hi >= 0 else len(text)]}"
        n = len(self.s["vote"]["members"])
        alternatives = "".join(f'- "{e.text}" ({len(e.voters)} of {n} taggers)\n' for e in others)
        if alternatives:
            alternatives = "Automatic name taggers proposed these passages, which overlap the marked one:\n" + alternatives
        return self.system, fill(self.user, definitions=self.defs, kind=d.kind, context=" ".join(context.split()),
                                 alternatives=alternatives,
                                 candidates="\n".join(lines), triggers=", ".join(d.triggers),
                                 title=article.get("title") or "", date=article.get("date") or "",
                                 text=article["text"])

    def run(self, items: list[tuple[dict[str, Any], Decision]], progress=None,
            others: dict[int, list[Decision]] | None = None) -> dict[str, int]:
        stats = {"escalated": len(items), "accepted": 0, "rejected": 0, "changed": 0,
                 "boundary_fixed": 0, "boundary_unplaced": 0, "fallback": 0}
        jobs = [self.prompt(a, d, (others or {}).get(id(d), [])) for a, d in items]
        answers = self.client.complete_many(jobs, self.schema, self.max_tokens, progress)
        for (article, d), ans in zip(items, answers):
            rule = d.accepted
            try:
                if not ans.ok:
                    raise ValueError(ans.error or ans.finish_reason)
                out = json.loads(ans.text)
                jsonschema.validate(out, self.schema)
            except (ValueError, TypeError, jsonschema.ValidationError):
                d.decided_by = "vote_fallback"
                stats["fallback"] += 1
                continue
            d.decided_by = "adjudicator"
            d.reason = out["reason"]
            d.accepted = out["decision"] == "accept"
            stats["accepted" if d.accepted else "rejected"] += 1
            stats["changed"] += int(d.accepted != rule)
            if d.accepted:
                placed = place(article["text"], out["text"], d)
                if placed is None:
                    stats["boundary_unplaced"] += 1
                    d.triggers = [*d.triggers, "boundary_unplaced"]
                elif placed != (d.start, d.end):
                    d.start, d.end = placed
                    d.text = article["text"][d.start:d.end]
                    stats["boundary_fixed"] += 1
                if out["level"] != d.kind:
                    d.triggers = [*d.triggers, f"level_changed_from_{d.kind}"]
                    d.kind = out["level"]
                if d.kind == "toponym":
                    d.usage = out["usage"] if out["usage"] != "not_applicable" else "literal"
                    d.usage_source = "adjudicator"
                else:
                    d.usage = None
        return stats


def place(text: str, s: str, d: Decision) -> tuple[int, int] | None:
    """The verbatim occurrence of ``s`` that overlaps the decision's candidates most."""
    if not s:
        return None
    region = [(c["start"], c["end"]) for c in d.candidates] or [(d.start, d.end)]
    lo, hi = min(a for a, _ in region), max(b for _, b in region)
    best, best_ov = None, 0
    pos = text.find(s, max(0, lo - len(s)), hi + len(s))
    while pos >= 0 and pos < hi:
        ov = max(0, min(pos + len(s), hi) - max(pos, lo))
        if ov > best_ov:
            best, best_ov = (pos, pos + len(s)), ov
        pos = text.find(s, pos + 1, hi + len(s))
    return best
