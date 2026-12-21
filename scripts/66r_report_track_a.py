#!/usr/bin/env python3
"""Track A report: LaTeX tables and the data of the interactive figures (decision 37).

Reads only the four final-test tables that ``66_score_locref.py final --part test`` wrote
(``outputs/locref/final_test*.md``); computes nothing new, so every number in the report is
one of those tables. Writes to ``docs/track_a/``:

    tab_*.tex            one table each, for \\input into a paper (booktabs)
    track_a_tables.tex   all tables in one document (compile: tectonic track_a_tables.tex)
    track_a_data.json    all numbers of the report in one file
    fig_*.csv            the tidy tables the figure page draws

    python scripts/66r_report_track_a.py
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "outputs" / "locref"
OUT = ROOT / "docs" / "track_a"
ALPHA = 0.01                                   # decision 32

NUM = r"[-+]?\d+(?:\.\d+)?"
CI = re.compile(rf"^({NUM}|nan) \[({NUM}|nan), ({NUM}|nan)\]$")

NEWS = ["lgl", "geovirus", "trnews", "geowebnews"]
REFS = ["humset467", "harvey2017", "fgloctweet"]
DESC = ["gandr"]
DATASETS = NEWS + REFS + DESC
NAME = {"lgl": "LGL", "geovirus": "GeoVirus", "trnews": "TR-News", "geowebnews": "GeoWebNews",
        "humset467": "HumSet-467", "harvey2017": "Harvey2017", "fgloctweet": "FGLOCTweet",
        "gandr": "GANDR"}
PROVISIONAL = {"harvey2017", "fgloctweet", "gandr"}     # our seeded split
MODELS = ["gemma-4-31b", "qwen3.8-27b", "gemma-4-26b-a4b", "gemma-4-e4b"]
MODEL_NAME = {"gemma-4-31b": "Gemma 4 31B", "qwen3.8-27b": "Qwen3.8-27B",
              "gemma-4-26b-a4b": "Gemma 4 26B-A4B", "gemma-4-e4b": "Gemma 4 E4B"}
PIPE = "pipeline (gemma-4-31b)"
MEMBERS = ["stanza", "flair_ontonotes", "flair_conll", "gazpne2"]
MEMBER_NAME = {"stanza": "Stanza", "flair_ontonotes": "Flair (OntoNotes)",
               "flair_conll": "Flair (CoNLL)", "gazpne2": "GazPNE2"}
STEP_NAME = {"LLM alone, without examples": "LLM alone, no examples",
             "+ three examples": "+ three examples", "+ names trimmed": "+ names trimmed",
             "+ no organisations": "+ organisations dropped", "+ repeated names": "+ repeated names",
             "+ NER members": "+ vote with NER models", "+ adjudicator": "+ adjudicator"}


# ── reading the markdown tables ─────────────────────────────────────────────
def cell(c: str):
    c = c.strip()
    m = CI.match(c)
    if m:
        f = lambda x: None if x == "nan" else float(x)
        return {"v": f(m[1]), "lo": f(m[2]), "hi": f(m[3])}
    return float(c) if re.fullmatch(NUM, c) else c


def md_tables(text: str):
    out, sec, sub, buf = [], None, None, []
    for line in text.splitlines() + [""]:
        if line.startswith("|"):
            buf.append([c.strip() for c in line.strip().strip("|").split("|")])
            continue
        if buf:
            out.append((sec, sub, buf[0], buf[2:]))
            buf = []
        if line.startswith("## "):
            sec, sub = line[3:].strip(), None
        elif line.startswith("### "):
            sub = line[4:].strip()
        elif line.startswith("Published results"):
            sub = "published"
        elif line.startswith("Strict recall by gold category"):
            sub = "category"
    return out


def parse_scores(path: Path) -> dict:
    res = {"systems": {}, "published": {}, "comparisons": [], "articles": {}}
    for sec, sub, head, rows in md_tables(path.read_text(encoding="utf-8")):
        m = re.match(r"(\w+) \(test, (\d+) articles\)", sec or "")
        ds = m[1] if m else None
        if ds:
            res["articles"][ds] = int(m[2])
        if sec == "Planned comparisons":
            for r in rows:
                name, metric, diff, bc, _, p, ph, sig = r
                d = re.match(rf"({NUM}) \[({NUM}), ({NUM})\]", diff)
                parts = [x.strip() for x in name.split(",", 2)]
                a, b = (x.strip() for x in parts[2].split(" vs "))
                res["comparisons"].append({"dataset": parts[0], "measure": parts[1], "a": a, "b": b,
                                           "diff": float(d[1]), "lo": float(d[2]), "hi": float(d[3]),
                                           "p_holm": float(ph), "sig": sig == "yes"})
        elif ds and head[0] == "system":
            res["systems"][ds] = {r[0].rstrip(" †"): dict(zip(head[1:], map(cell, r[1:]))) for r in rows}
        elif ds and sub == "published":
            res["published"][ds] = [dict(zip(head, map(cell, r))) for r in rows]
    return res


def parse_steps(path: Path) -> dict:
    res = {}
    for sec, _, head, rows in md_tables(path.read_text(encoding="utf-8")):
        m = re.match(r"(\w+) \((\d+) articles, (\d+) gold spans\)", sec or "")
        if not m:
            continue
        out = []
        for r in rows:
            d = dict(zip(head, r))
            dm = re.match(rf"({NUM}) \[({NUM}), ({NUM})\]", d["difference [99 %]"])
            out.append({"step": d["step"], "models": {k: float(d[k]) for k in MODELS},
                        "mean": float(d["mean"]),
                        "diff": None if not dm else {"v": float(dm[1]), "lo": float(dm[2]), "hi": float(dm[3])},
                        "p_holm": None if d["p (Holm)"] == "–" else float(d["p (Holm)"])})
        res[m[1]] = {"articles": int(m[2]), "gold": int(m[3]), "rows": out}
    return res


def header_line(path: Path) -> str:
    return next(l for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("Written"))


# ── helpers ─────────────────────────────────────────────────────────────────
def f1(systems: dict, ds: str, name: str, measure: str = "strict") -> dict | None:
    row = systems.get(ds, {}).get(name)
    if row is None:
        return None
    return row.get(f"{measure} F1") or row.get(f"{measure} accuracy")


def comp(comps: list, ds: str, a: str, b: str, measure: str = "strict") -> dict | None:
    return next((c for c in comps if c["dataset"] == ds and c["measure"] == measure
                 and c["a"] == a and c["b"] == b), None)


def fmt(x: float | None, sign: bool = False) -> str:
    if x is None:
        return "--"
    s = f"{x:+.1f}" if sign else f"{x:.1f}"
    return s.replace("-", "$-$") if sign or x < 0 else s


def rank_mark(v: float, column: list) -> str:
    """Best in the column bold, second best underlined (on the printed values, so ties share a mark)."""
    top = sorted({round(x, 1) for x in column if x is not None and x >= 0}, reverse=True)
    s = fmt(v)
    if top and round(v, 1) == top[0]:
        return rf"\textbf{{{s}}}"
    if len(top) > 1 and round(v, 1) == top[1]:
        return rf"\underline{{{s}}}"
    return s


def ds_head(groups: bool = True, cols=DATASETS) -> list[str]:
    names = [NAME[d] + (r"\textsuperscript{\textdagger}" if d in PROVISIONAL else "") for d in cols]
    lines = []
    if groups:
        spans, start, out = [], 2, []
        for label, members in (("News articles: toponyms", NEWS), ("Reports and tweets: references", REFS),
                               ("Descriptions", DESC)):
            k = len([d for d in members if d in cols])
            if k:
                out.append(rf"\multicolumn{{{k}}}{{c}}{{{label}}}")
                spans.append(rf"\cmidrule(lr){{{start}-{start + k - 1}}}")
                start += k
        lines.append(" & " + " & ".join(out) + r" \\")
        lines.append(" ".join(spans))
    lines.append(" & " + " & ".join(names) + r" \\")
    return lines


def table(caption: str, label: str, colspec: str, body: list[str], notes: list[str]) -> str:
    out = [r"\begin{table}[H]", r"\centering", r"\footnotesize", r"\begin{threeparttable}",
           rf"\caption{{{caption}}}", rf"\label{{{label}}}",
           r"\begin{tabular}{" + colspec + "}", r"\toprule", *body, r"\bottomrule", r"\end{tabular}"]
    if notes:
        out += [r"\begin{tablenotes}[flushleft]\scriptsize"] + [r"\item[] " + n for n in notes] + [r"\end{tablenotes}"]
    return "\n".join(out + [r"\end{threeparttable}", r"\end{table}", r"\vspace{14pt}", ""])


CI_ROW = r"\multicolumn{1}{r}{\scriptsize\color{ci}%s}"


def ci_cell(x: dict | None) -> str:
    if not x or x.get("lo") is None:
        return ""
    return CI_ROW % f"{x['lo']:.1f}--{x['hi']:.1f}"


# ── table 1: pipeline against the re-run baselines ──────────────────────────
def tab_baselines(main: dict, steps: dict) -> str:
    sy, cp = main["systems"], main["comparisons"]
    rows = [(PIPE, "Pipeline (Gemma 4 31B)"), ("LLM alone (with examples)", "LLM alone, three examples")] + \
           [(m, MEMBER_NAME[m]) for m in MEMBERS]
    body = ds_head()
    for measure, panel in (("strict", "Strict F1 (identical span), 95\\,\\% interval below"),
                           ("relaxed", "Relaxed F1 (any overlap)")):
        body += [r"\midrule", rf"\multicolumn{{9}}{{l}}{{\emph{{{panel}}}}} \\[1pt]"]
        col = {d: [(f1(sy, d, s, measure) or {"v": None})["v"] for s, _ in rows] for d in DATASETS}
        for i, (s, label) in enumerate(rows):
            if i == 2:
                body.append(r"\addlinespace[2pt]")
            vals, cis = [], []
            for d in DATASETS:
                x = f1(sy, d, s, measure)
                if x is None:
                    vals.append("--")
                    cis.append("")
                    continue
                v = rank_mark(x["v"], col[d])
                if s != PIPE:
                    c = comp(cp, d, PIPE, s, measure)
                    if c and not c["sig"]:
                        v += r"\rlap{\textsuperscript{$\circ$}}"
                vals.append(v)
                cis.append(ci_cell(x))
            body.append(label + " & " + " & ".join(vals) + r" \\")
            if measure == "strict":
                body.append(" & " + " & ".join(cis) + r" \\[1pt]")
    body += [r"\midrule",
             r"\footnotesize Test articles & " + " & ".join(
                 rf"\footnotesize {main['articles'][d]:,}".replace(",", "\\,") for d in DATASETS) + r" \\",
             r"\footnotesize Gold spans & " + " & ".join(
                 rf"\footnotesize {steps[d]['gold']:,}".replace(",", "\\,") for d in DATASETS) + r" \\"]
    notes = [r"Each dataset is scored under its own definition of a place, so columns are not comparable "
             r"with each other. Bold: best in the column; underlined: second best. $^{\circ}$: difference to the pipeline not "
             r"significant (McNemar on mention-level decisions, Holm-corrected, $\alpha = 0.01$); all "
             r"other differences to the pipeline are. NER models re-run in the same release on the same "
             r"articles. GANDR: share of the one annotated description per article found exactly; the NER "
             r"models find no descriptions.",
             r"\textsuperscript{\textdagger}\,Our own seeded split (no published split exists). GANDR was "
             r"generated by Gemma~3 27B, so Gemma results on it may be inflated."]
    return table("Final test: the pipeline against the LLM alone and the re-run NER models.",
                 "tab:baselines", "l" + "r" * 8, body, notes)


# ── table 2: against published results ──────────────────────────────────────
RULE = {"eupeg": "EUPEG", "survey": "survey", "strict": "strict", "cafferata_exact": "exact",
        "cafferata_partial": "partial", "not stated": "not stated"}
PICK = {  # (dataset, paper, system) rows shown; the survey's other approaches are re-run in table 1
    "lgl": [("Wang & Hu 2019 (EUPEG)", "DBpedia Spotlight"),
            ("Hu et al. 2023 (survey)", "Flair NER (Ont) (best of 27 approaches)")],
    "geovirus": [("Hu et al. 2023 (survey)", "Flair NER (best of 27 approaches)")],
    "trnews": [("Wang & Hu 2019 (EUPEG)", "TopoCluster"),
               ("Hu et al. 2023 (survey)", "Flair NER (Ont) (best of 27 approaches)")],
    "geowebnews": [("Wang & Hu 2019 (EUPEG)", "StanfordNER"), ("Gritta et al. 2020", "NCRF++, trained on GeoWebNews"),
                   ("Li et al. 2023", "GeoLM, trained on GeoWebNews"),
                   ("GeoReasoner (CIKM 2024)", "GeoReasoner, trained on GeoWebNews")],
    "humset467": [("Cafferata et al. 2026", "GPT 4o JSON"), ("Cafferata et al. 2026", "SpaCy TRF tuned")],
    "harvey2017": [("Hu et al. 2023 (Geo-GPT)", "Geo-GPT-4, 22 examples")],
}
PAPER = {"Wang & Hu 2019 (EUPEG)": r"Wang \& Hu 2019", "Hu et al. 2023 (survey)": "Hu et al. 2023a",
         "Gritta et al. 2020": "Gritta et al. 2020", "Li et al. 2023": "Li et al. 2023",
         "GeoReasoner (CIKM 2024)": "GeoReasoner 2024", "Cafferata et al. 2026": "Cafferata et al. 2026",
         "Hu et al. 2023 (Geo-GPT)": "Hu et al. 2023b"}
SYSTEM = {"Flair NER (Ont) (best of 27 approaches)": "Flair (OntoNotes), best of 27",
          "Flair NER (best of 27 approaches)": "Flair (CoNLL), best of 27",
          "NCRF++, trained on GeoWebNews": "NCRF++, trained on it", "GeoLM, trained on GeoWebNews": "GeoLM, trained on it",
          "GeoReasoner, trained on GeoWebNews": "GeoReasoner, trained on it", "GPT 4o JSON": "GPT-4o",
          "SpaCy TRF tuned": "spaCy trf, fine-tuned", "Geo-GPT-4, 22 examples": "Geo-GPT-4, 22 examples",
          "StanfordNER": "Stanford NER"}


def published_rows(main: dict) -> list[dict]:
    out = []
    for ds, picks in PICK.items():
        rows = main["published"].get(ds, [])
        for paper, system in picks:
            for r in rows:
                if r["paper"] != paper or r["system"] != system:
                    continue
                ours = str(r["pipeline (gemma-4-31b), same rule"])
                m = re.match(rf"({NUM})(?: \(({NUM})\))?", ours)
                same = r["evaluated on"] == "whole dataset" and "other" not in ours
                out.append({"dataset": ds, "paper": paper, "system": system, "rule": r["counting rule"],
                            "evaluated_on": r["evaluated on"], "published": r["F1"],
                            "ours": float(m[1]) if m else None,
                            "diff": float(m[2]) if (m and m[2] and same) else None, "same_articles": same})
    return out


def tab_published(main: dict) -> str:
    rows = published_rows(main)
    body = [r"Dataset & Source & System & Rule & Same articles & Published & Ours & $\Delta$ \\", r"\midrule"]
    last = None
    for r in rows:
        if last and r["dataset"] != last:
            body.append(r"\addlinespace[3pt]")
        ds = NAME[r["dataset"]] if r["dataset"] != last else ""
        same = "yes" if r["same_articles"] else "no"
        body.append(" & ".join([ds, PAPER[r["paper"]], SYSTEM.get(r["system"], r["system"]),
                                RULE.get(r["rule"], r["rule"]), same, fmt(r["published"]),
                                fmt(r["ours"]) if r["ours"] is not None else "--",
                                fmt(r["diff"], sign=True) if r["diff"] is not None else ""]) + r" \\")
        last = r["dataset"]
    notes = [r"Published scores are reported beside ours, never tested: no per-article output exists. Our "
             r"pipeline (Gemma 4 31B) is counted with each paper's own rule before it is put beside the "
             r"number: EUPEG, same string with midpoints $<$10 characters apart; survey, identical span, an "
             r"overlap counts half a false positive and half a false negative; exact and partial, the rules "
             r"of Cafferata et al.; strict, identical span. $\Delta$ only where the articles are the same.",
             r"GeoWebNews: the models trained on it, and EUPEG, used other or all articles; ours is fold 3 "
             r"(40 articles). Harvey2017: Hu et al.\ 2023b tested 978 of the 1,000 tweets, ours is a 200-tweet "
             r"test part; our score maps our output to their units (their Table~1), without it 61.4. Hu et "
             r"al.\ 2023b was added after the test; it changes no score. The survey's other approaches are "
             r"re-run in Table~\ref{tab:baselines}."]
    return table("Final test against published results, each under the paper's own counting rule.",
                 "tab:published", "lllllrrr", body, notes)


# ── table 3: models ─────────────────────────────────────────────────────────
def tab_models(models: dict) -> str:
    sy, cp = models["systems"], models["comparisons"]
    body = ds_head()
    body.append(r"\midrule")
    for k, m in enumerate(MODELS):
        name = f"pipeline ({m})"
        col = {d: [f1(sy, d, f"pipeline ({x})")["v"] for x in MODELS] for d in DATASETS}
        vals, cis = [], []
        for d in DATASETS:
            x = f1(sy, d, name)
            v = rank_mark(x["v"], col[d])
            if m != MODELS[0]:
                c = comp(cp, d, PIPE, name)
                if c and c["sig"]:
                    v += r"\rlap{\textsuperscript{*}}"
            vals.append(v)
            cis.append(ci_cell(x))
        body.append(MODEL_NAME[m] + " & " + " & ".join(vals) + r" \\")
        body.append(" & " + " & ".join(cis) + r" \\[1pt]")
    notes = [r"The same frozen pipeline (three examples, clean-up rules, vote with the NER models, "
             r"adjudicator), only the LLM differs. Strict F1 with 95\,\% interval; GANDR: share found exactly. "
             r"Bold: best in the column; underlined: second best. *: significantly different from Gemma 4 31B (McNemar, Holm-corrected "
             r"within this family, $\alpha = 0.01$). Gemma 4 26B-A4B is a mixture of experts with about 4B "
             r"active parameters; E4B is the small edge model.",
             r"\textsuperscript{\textdagger}\,Our own seeded split; GANDR may be inflated for Gemma models "
             r"(generated by Gemma~3 27B)."]
    return table("Final test: the pipeline with each of the four LLMs.", "tab:models", "l" + "r" * 8, body, notes)


# ── table 4: what each step adds ────────────────────────────────────────────
def tab_steps(steps: dict) -> str:
    body = ds_head()
    body.append(r"\midrule")
    first = [steps[d]["rows"][0]["mean"] for d in DATASETS]
    body.append("LLM alone, no examples, mean" + " & " + " & ".join(fmt(v) for v in first) + r" \\")
    body.append(r"\addlinespace[2pt]")
    for i in range(1, 7):
        vals = []
        for d in DATASETS:
            r = steps[d]["rows"][i]
            v = fmt(r["diff"]["v"], sign=True)
            if r["p_holm"] is not None and r["p_holm"] < ALPHA:
                v = rf"\textbf{{{v}}}"
            vals.append(v)
        body.append(STEP_NAME[steps[DATASETS[0]]["rows"][i]["step"]] + " & " + " & ".join(vals) + r" \\")
    body.append(r"\addlinespace[2pt]")
    last = [steps[d]["rows"][-1]["mean"] for d in DATASETS]
    body.append(r"Pipeline, mean of four LLMs & " + " & ".join(fmt(v) for v in last) + r" \\")
    body += [r"\midrule", r"\multicolumn{9}{l}{\emph{Total gain per LLM (pipeline $-$ LLM alone, no examples)}} \\[1pt]"]
    for m in MODELS:
        vals = [fmt(steps[d]["rows"][-1]["models"][m] - steps[d]["rows"][0]["models"][m], sign=True)
                for d in DATASETS]
        body.append(MODEL_NAME[m] + " & " + " & ".join(vals) + r" \\")
    notes = [r"Each row adds one step to the row above; the steps are applied to the stored outputs of the "
             r"final test. Upper part: strict F1 averaged over the four LLMs (GANDR: share found exactly); "
             r"differences to the row above. Bold: 99\,\% interval excludes zero and Holm-corrected $p < 0.01$ "
             r"(paired bootstrap over articles, Holm over the rows of one dataset). A secondary analysis, "
             r"fixed before the test.",
             r"\textsuperscript{\textdagger}\,Our own seeded split. GANDR annotates one description per "
             r"article, so only the examples can change it."]
    return table("What each step of the pipeline adds on the test parts.", "tab:steps", "l" + "r" * 8, body, notes)


# ── table 5: NER models left out of the vote ────────────────────────────────
def tab_members(members: dict) -> str:
    cp = members["comparisons"]
    cols = NEWS + REFS
    body = ds_head(cols=cols)
    body.append(r"\midrule")
    for m in ["stanza", "flair_conll", "gazpne2"]:
        vals, cis = [], []
        for d in cols:
            c = comp(cp, d, "without the adjudicator", f"without the adjudicator and {m}")
            v = fmt(c["diff"], sign=True)
            if c["sig"]:
                v = rf"\textbf{{{v}}}"
            vals.append(v)
            cis.append(CI_ROW % f"{fmt(c['lo'], True)}, {fmt(c['hi'], True)}")
        body.append(MEMBER_NAME[m] + " & " + " & ".join(vals) + r" \\")
        body.append(" & " + " & ".join(cis) + r" \\[1pt]")
    notes = [r"Contribution of each NER model to the vote: strict F1 of the full vote minus the vote without "
             r"it (Gemma 4 31B, without the adjudicator), with 95\,\% interval. Positive: the model helps. "
             r"Bold: significant (McNemar, Holm-corrected within this family, $\alpha = 0.01$). Flair "
             r"(OntoNotes) is not a member of the vote. GANDR is left out: no NER model changes it.",
             r"\textsuperscript{\textdagger}\,Our own seeded split."]
    return table("Final test: what each NER model adds to the vote.", "tab:members", "l" + "r" * 7, body, notes)


PREAMBLE = r"""\documentclass[10pt]{article}
\usepackage[a4paper,margin=20mm]{geometry}
\usepackage[T1]{fontenc}
\usepackage{libertinus}
\usepackage{booktabs}
\usepackage{threeparttable}
\usepackage{float}
\usepackage{xcolor}
\usepackage[font=small,labelfont=bf,skip=4pt,justification=raggedright,singlelinecheck=false]{caption}
\definecolor{ci}{gray}{0.40}
\setlength{\tabcolsep}{4pt}
\pagestyle{empty}
\begin{document}
"""

SOURCES = r"""\vfill
\noindent\begin{minipage}{\linewidth}\scriptsize\raggedright
\textbf{Sources.} Wang \& Hu 2019: EUPEG, doi:10.1145/3356991.3365470.
Hu et al.\ 2023a: location reference recognition survey, doi:10.1145/3625819; per-dataset scores from its results workbook (footnote 56).
Hu et al.\ 2023b: Geo-GPT, doi:10.1080/13658816.2023.2266495, Table 3.
Gritta et al.\ 2020: arXiv:1810.12368, Table 3.
Li et al.\ 2023: GeoLM, arXiv:2310.14478, Table 1.
GeoReasoner 2024: arXiv:2408.11366, Table 1.
Cafferata et al.\ 2026: arXiv:2602.08872, Table 1.\par\smallskip
\textbf{Our numbers.} %s
\end{minipage}
"""


# ── table 6: run time and tokens (descriptive, decision 39) ────────────────
def tab_cost(path: Path) -> str:
    """From outputs/locref/final_test_cost.md (scripts/66c_cost_locref.py)."""
    secs = {sec: (head, rows) for sec, _, head, rows in md_tables(path.read_text(encoding="utf-8"))}
    head, rows = next(v for k, v in secs.items() if k and k.startswith("LLM steps"))
    col = {h: i for i, h in enumerate(head)}
    num = lambda r, h: float(r[col[h]].replace(",", ""))                          # noqa: E731
    body = [r"Model & Examples & Hours & s / 1{,}000 words & GPU hours & Input tokens & Output tokens \\",
            r" & & & & & \multicolumn{2}{c}{per 1{,}000 words} \\", r"\midrule",
            r"\multicolumn{7}{l}{\emph{LLM steps: extraction and adjudication, vLLM on two L40S}} \\[1pt]"]
    scaled = False
    for m in MODELS:
        if any(r[0].rstrip("†") == m for r in rows) and body[-1].endswith(r"\\"):
            body.append(r"\addlinespace[2pt]")
        for r in rows:
            run = r[0].rstrip("†")
            if run not in (m, f"{m}, no examples"):
                continue
            scaled |= r[0].endswith("†")
            k0 = run.endswith("no examples")
            tin = num(r, "extraction input tokens per 1,000 words") + num(r, "adjudication input tokens per 1,000 words")
            tout = num(r, "extraction output tokens per 1,000 words") + num(r, "adjudication output tokens per 1,000 words")
            hours = num(r, "extraction h") + num(r, "adjudication h")
            body.append(("" if k0 else MODEL_NAME[m]) + " & " + ("none, LLM alone" if k0 else "three, pipeline")
                        + ("\\textsuperscript{\\textdaggerdbl}" if r[0].endswith("†") else "")
                        + f" & {hours:.1f} & {num(r, 's per 1,000 words'):.1f} & {num(r, 'GPU hours'):.1f} & "
                        + f"{tin:,.0f} & {tout:,.0f}".replace(",", "{,}") + r" \\")
    head, rows = next(v for k, v in secs.items() if k and k.startswith("NER members"))
    col = {h: i for i, h in enumerate(head)}
    body += [r"\midrule", r"\multicolumn{7}{l}{\emph{NER models: once per dataset, shared by all pipelines}} \\[1pt]"]
    for r in rows:
        gpu = "cuda" in r[col["device"]]
        h = float(r[col["hours"]].replace(",", ""))
        spw = float(r[col["s per 1,000 words"]].replace(",", ""))
        body.append(f"{MEMBER_NAME.get(r[0], r[0])} & {'GPU' if gpu else 'CPU'} & {h:.1f} & {spw:.1f} & "
                    f"{f'{h:.1f}' if gpu else '--'} & & \\\\")
    notes = [r"Descriptive, measured in the final test (all eight test parts); not tested. Hours: wall clock on a "
             r"shared server, so an upper bound. GPU hours: hours $\times$ GPUs used (two L40S for the LLM, one for "
             r"an NER model). Tokens per 1{,}000 words of input text, extraction and adjudication together; with "
             r"them the cost of a hosted model can be priced. The NER models' time adds to the pipeline's once, "
             r"whatever the LLM."]
    if scaled:
        notes.append(r"\textsuperscript{\textdaggerdbl}\,Continued after an interruption: the extraction time is "
                     r"scaled from the answers asked in the timed pass.")
    return table("Final test: run time and tokens.", "tab:cost", "llrrrrr", body, notes)


# ── tidy tables for the figure page ─────────────────────────────────────────
SYS_KIND = {PIPE: ("Pipeline (Gemma 4 31B)", "pipeline"), "LLM alone (with examples)": ("LLM alone, three examples", "llm"),
            **{m: (MEMBER_NAME[m], "ner") for m in MEMBERS}}
STEP_SHORT = ["no examples", "+ examples", "+ trim", "+ no org.", "+ repeats", "+ vote", "+ adjudicator"]


def _write(name: str, cols: list[str], rows: list[dict]) -> None:
    with (OUT / name).open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def write_figure_csvs(data: dict) -> None:
    dsn = {d["id"]: d for d in data["datasets"]}
    _write("fig_datasets.csv", ["dataset", "name", "group", "provisional", "articles", "gold"],
           [{"dataset": d["id"], "name": d["name"], "group": d["group"], "provisional": int(d["provisional"]),
             "articles": d["articles"], "gold": d["gold"]} for d in data["datasets"]])
    tests = {(c["dataset"], c["measure"], c["b"]): c for c in data["baseline_tests"]}
    rows = []
    for measure, per in data["baselines"].items():
        for d, systems in per.items():
            for s, x in systems.items():
                name, kind = SYS_KIND[s]
                c = tests.get((d, measure, s))
                rows.append({"key": f"{d}|{measure}|{kind if kind != 'ner' else s}", "dataset": d,
                             "dataset_name": dsn[d]["name"], "measure": measure, "system": name, "kind": kind,
                             "f1": x["v"], "lo": x["lo"], "hi": x["hi"],
                             "vs_pipeline": "" if s == PIPE or c is None else ("significant" if c["sig"] else "not significant")})
    _write("fig_baselines.csv", ["key", "dataset", "dataset_name", "measure", "system", "kind", "f1", "lo", "hi",
                                 "vs_pipeline"], rows)
    rows = []
    for i, r in enumerate(data["published"]):
        rows.append({"key": f"p{i:02d}", "dataset": r["dataset"], "dataset_name": dsn[r["dataset"]]["name"],
                     "source": PAPER[r["paper"]].replace("\\&", "&"), "system": SYSTEM.get(r["system"], r["system"]),
                     "rule": RULE.get(r["rule"], r["rule"]), "same_articles": "yes" if r["same_articles"] else "no",
                     "published": r["published"], "ours": "" if r["ours"] is None else r["ours"],
                     "diff": "" if r["diff"] is None else r["diff"]})
    order = {d: i for i, d in enumerate(DATASETS)}
    rows.sort(key=lambda r: (order[r["dataset"]], r["key"]))
    _write("fig_published.csv", ["key", "dataset", "dataset_name", "source", "system", "rule", "same_articles",
                                 "published", "ours", "diff"], rows)
    mt = {(c["dataset"], c["measure"], c["b"]): c for c in data["model_tests"]}
    rows = []
    for measure, per in data["models"].items():
        for d, ms in per.items():
            for m, x in ms.items():
                c = mt.get((d, measure, f"pipeline ({m})"))
                rows.append({"key": f"{d}|{measure}|{m}", "dataset": d, "dataset_name": dsn[d]["name"],
                             "measure": measure, "model": MODEL_NAME[m], "f1": x["v"], "lo": x["lo"], "hi": x["hi"],
                             "vs_gemma_31b": "" if m == MODELS[0] or c is None else
                             ("significant" if c["sig"] else "not significant")})
    _write("fig_models.csv", ["key", "dataset", "dataset_name", "measure", "model", "f1", "lo", "hi", "vs_gemma_31b"], rows)
    rows, trows = [], []
    for d, srows in data["steps"].items():
        for i, r in enumerate(srows):
            for m, v in r["models"].items():
                rows.append({"key": f"{d}|{i}|{m}", "dataset": d, "dataset_name": dsn[d]["name"], "step_no": i,
                             "step": STEP_SHORT[i], "model": MODEL_NAME[m], "f1": v})
            trows.append({"key": f"{d}|{i}", "dataset": d, "dataset_name": dsn[d]["name"], "step_no": i,
                          "step": STEP_SHORT[i], "mean_f1": r["mean"],
                          "diff": "" if r["diff"] is None else r["diff"]["v"],
                          "lo": "" if r["diff"] is None else r["diff"]["lo"],
                          "hi": "" if r["diff"] is None else r["diff"]["hi"],
                          "p_holm": "" if r["p_holm"] is None else r["p_holm"],
                          "significant": "" if r["p_holm"] is None else ("yes" if r["p_holm"] < ALPHA else "no")})
    _write("fig_steps.csv", ["key", "dataset", "dataset_name", "step_no", "step", "model", "f1"], rows)
    _write("fig_step_tests.csv", ["key", "dataset", "dataset_name", "step_no", "step", "mean_f1", "diff", "lo", "hi",
                                  "p_holm", "significant"], trows)
    rows = []
    for c in data["members"]:
        if c["a"] != "without the adjudicator" or c["dataset"] == "gandr":
            continue
        m = c["b"].replace("without the adjudicator and ", "")
        rows.append({"key": f"{c['dataset']}|{m}", "dataset": c["dataset"], "dataset_name": dsn[c["dataset"]]["name"],
                     "member": MEMBER_NAME[m], "diff": c["diff"], "lo": c["lo"], "hi": c["hi"],
                     "significant": "yes" if c["sig"] else "no"})
    _write("fig_members.csv", ["key", "dataset", "dataset_name", "member", "diff", "lo", "hi", "significant"], rows)


def main() -> int:
    main_ = parse_scores(SRC / "final_test.md")
    models = parse_scores(SRC / "final_test_models.md")
    members = parse_scores(SRC / "final_test_members.md")
    steps = parse_steps(SRC / "final_test_steps.md")
    OUT.mkdir(parents=True, exist_ok=True)
    tabs = {"tab_baselines": tab_baselines(main_, steps), "tab_published": tab_published(main_),
            "tab_models": tab_models(models), "tab_steps": tab_steps(steps), "tab_members": tab_members(members)}
    if (SRC / "final_test_cost.md").exists():
        tabs["tab_cost"] = tab_cost(SRC / "final_test_cost.md")
    for k, v in tabs.items():
        (OUT / f"{k}.tex").write_text(v, encoding="utf-8")
    prov = header_line(SRC / "final_test.md").replace("`", "")
    doc = PREAMBLE + "\n".join(rf"\input{{{k}}}" for k in tabs) + "\n" + \
        SOURCES % ("Final test of release recog-v1.1, tables of scripts/66\\_score\\_locref.py final; "
                   + prov.replace("Written", "written").replace("_", r"\_") + ".") + "\\end{document}\n"
    (OUT / "track_a_tables.tex").write_text(doc, encoding="utf-8")

    data = {
        "provenance": prov,
        "datasets": [{"id": d, "name": NAME[d], "group": "news" if d in NEWS else "refs" if d in REFS else "desc",
                      "provisional": d in PROVISIONAL, "articles": main_["articles"][d],
                      "gold": steps[d]["gold"]} for d in DATASETS],
        "baselines": {measure: {d: {s: f1(main_["systems"], d, s, measure)
                                    for s in [PIPE, "LLM alone (with examples)", *MEMBERS]
                                    if f1(main_["systems"], d, s, measure)} for d in DATASETS}
                      for measure in ("strict", "relaxed")},
        "baseline_tests": [c for c in main_["comparisons"] if c["a"] == PIPE],
        "published": published_rows(main_),
        "models": {measure: {d: {m: f1(models["systems"], d, f"pipeline ({m})", measure) for m in MODELS}
                             for d in DATASETS} for measure in ("strict", "relaxed")},
        "model_tests": models["comparisons"],
        "steps": {d: steps[d]["rows"] for d in DATASETS},
        "members": [c for c in members["comparisons"] if c["measure"] == "strict"],
        "unmapped": {d: {s.replace(" [unmapped: outermost]", ""): f1(main_["systems"], d, s)
                         for s in main_["systems"][d] if s.endswith("[unmapped: outermost]")}
                     for d in ("harvey2017", "fgloctweet")},
    }
    (OUT / "track_a_data.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    write_figure_csvs(data)
    print(f"wrote {len(tabs)} tables, track_a_tables.tex and track_a_data.json to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
