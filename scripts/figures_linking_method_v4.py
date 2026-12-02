#!/usr/bin/env python
"""Draw docs/figures/linking_method_v4.svg: Figure 1 of the linking methods (v4).

Revises Kai's v3 figure after the meeting of 29 November 2026:

- a: roles are *reports* and *anticipates* (no describes/mentions); every
  tornado of a reported episode is linked with its own probability; an article
  can report 0…n of the n tornadoes (here two of three).
- b: "the X tornado" is an *inclusion* mention; Step 1 sees each reading only
  through its county and state, Step 2 through its footprint.
- c: three candidate conditions; the event-name condition is gone.
- d: Step 1 has no event-name feature; one attribute feature per attribute, each
  against an episode aggregate, with a contamination term; thresholds are
  recommended, not applied.
- e: Step 2 has no attribute term and gives each tornado its own probability
  σ(α + Λ/T) instead of a softmax over the siblings.
- f: the silver validation slice is a data source; u₀, u₁ by quantile
  regression; a third marker for "checked on".

The curves in e are computed from the model with illustrative parameters.

    python scripts/figures_linking_method_v4.py
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new \
        --force-device-scale-factor=2 --window-size=1600,1420 --hide-scrollbars \
        --screenshot=docs/figures/linking_method_v4.png docs/figures/linking_method_v4.svg
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import numpy as np

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else \
    Path(__file__).resolve().parents[1] / "docs" / "figures" / "linking_method_v4.svg"
W, H = 1600, 1420

INK, INK2, MUTED, LINE, CARD = "#1F2328", "#444C56", "#6E7781", "#D0D7DE", "#F3F5F7"
BLUE, BLUE_L, BLUE_F = "#2F6DB5", "#CFE0F3", "#E8F0FA"
ORANGE, ORANGE_F = "#E07B2E", "#F8D9BF"
GRAY, GRAY_F = "#8C959F", "#E4E7EB"
SERIF = "STIX Two Math, Cambria Math, Times New Roman, serif"

o: list[str] = []


def add(s: str) -> None:
    o.append(s)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def math_markup(s: str) -> str:
    """Tiny TeX-like markup: x_{ab} subscript, x^{ab} superscript, *x* italic off."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c in "_^" and i + 1 < len(s):
            if s[i + 1] == "{":
                j = s.index("}", i)
                body, i = s[i + 2:j], j + 1
            else:
                body, i = s[i + 1], i + 2
            dy = 5 if c == "_" else -7
            out.append(f'<tspan dy="{dy}" font-size="0.7em">{esc(body)}</tspan>'
                       f'<tspan dy="{-dy}">&#8203;</tspan>')
            continue
        out.append(esc(c))
        i += 1
    return "".join(out)


def t(x, y, s, cls="cell", anchor="start", fill=None, math=False, extra=""):
    f = f' fill="{fill}"' if fill else ""
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    body = math_markup(s) if math else esc(s)
    add(f'<text class="{cls}" x="{x:.1f}" y="{y:.1f}"{a}{f}{extra}>{body}</text>')


def m(x, y, s, size=15, anchor="start", fill=INK, extra=""):
    """A formula line, italic serif."""
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{SERIF}" font-size="{size}" fill="{fill}"{a}{extra}>'
        f'{math_markup(s)}</text>')


def rect(x, y, w, h, fill="none", stroke="none", rx=8, sw=1.0, extra=""):
    add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{sw}"{extra}/>')


def line(x1, y1, x2, y2, stroke=INK2, sw=1.5, extra=""):
    add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" '
        f'stroke-width="{sw}"{extra}/>')


def poly(points, stroke=BLUE, sw=3.0, fill="none", extra=""):
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    add(f'<polyline points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" '
        f'stroke-linecap="round" stroke-linejoin="round"{extra}/>')


def polygon(points, fill=ORANGE_F, stroke=ORANGE, sw=1.5, extra=""):
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    add(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{extra}/>')


def hexagon(cx, cy, r, **kw):
    polygon([(cx + r * math.cos(math.pi / 6 + k * math.pi / 3), cy + r * math.sin(math.pi / 6 + k * math.pi / 3))
             for k in range(6)], **kw)


def circle(cx, cy, r, fill="none", stroke=INK2, sw=1.5, extra=""):
    add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{extra}/>')


def doc_icon(x, y, w=34, h=42):
    rect(x, y, w, h, fill="#FFFFFF", stroke=INK2, rx=3, sw=1.4)
    for k in range(4):
        line(x + 7, y + 10 + k * 7, x + w - 7, y + 10 + k * 7, INK2, 1.2)


def arrow(x1, y1, x2, y2, stroke=INK2, sw=1.6, dash="", marker="arr"):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    line(x1, y1, x2, y2, stroke, sw, f'{d} marker-end="url(#{marker})"')


def panel(x, y, w, h, letter, title, fill=None):
    if fill:
        rect(x, y, w, h, fill=fill, rx=10)
    t(x + 14, y + 28, letter, "panelL")
    t(x + 36, y + 28, title, "panelT")


add(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}"
     font-family="Helvetica Neue, Helvetica, Arial, sans-serif">
<title>Linking method v4</title>
<defs>
  <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
    <path d="M0,0 L10,5 L0,10 z" fill="{INK2}"/></marker>
  <marker id="arrB" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
    <path d="M0,0 L10,5 L0,10 z" fill="{BLUE}"/></marker>
  <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <line x1="0" y1="0" x2="0" y2="6" stroke="{ORANGE}" stroke-width="1.6"/></pattern>
</defs>
<style>
  .panelL {{ font-size: 20px; font-weight: 700; fill: {INK}; }}
  .panelT {{ font-size: 18px; font-weight: 700; fill: {INK}; }}
  .cell {{ font-size: 13.5px; fill: {INK}; }}
  .cellB {{ font-size: 13.5px; font-weight: 700; fill: {INK}; }}
  .small {{ font-size: 12px; fill: {INK2}; }}
  .smallM {{ font-size: 12px; fill: {MUTED}; }}
  .smallB {{ font-size: 12px; font-weight: 700; fill: {INK}; }}
  .head {{ font-size: 13px; font-weight: 700; fill: {INK2}; }}
  .lbl {{ font-size: 14px; font-style: italic; font-family: {SERIF}; fill: {INK}; }}
</style>
<rect width="{W}" height="{H}" fill="#FFFFFF"/>''')

# ── a: targets, roles and links ─────────────────────────────────────────────
AX, AY = 20, 16
panel(AX, AY, 500, 400, "a", "Targets, roles and links")
rect(AX + 20, AY + 52, 300, 236, fill=BLUE_F, stroke=BLUE_L, rx=16, sw=1.5)
t(AX + 296, AY + 278, "ε", "lbl", "end")
tracks_a = {
    "τ₂": [(AX + 50, AY + 118), (AX + 120, AY + 102), (AX + 250, AY + 84)],
    "τ₁": [(AX + 48, AY + 196), (AX + 110, AY + 178), (AX + 180, AY + 174)],
    "τ₃": [(AX + 120, AY + 262), (AX + 196, AY + 240), (AX + 296, AY + 226)],
}
p_tor = {"τ₁": 0.05, "τ₂": 0.92, "τ₃": 0.80}   # p_aε · σ(α + Λ/T), panel e
for name, pts in tracks_a.items():
    poly(pts, BLUE, 3.4)
    t(pts[0][0] - 4, pts[0][1] + 20, name, "lbl")
    end = pts[-1]
    strong = p_tor[name] >= 0.5
    t(end[0] + 6, end[1] - 6, f"{p_tor[name]:.2f}", "smallB" if strong else "smallM")

# article a: reports ε, each tornado gets a probability
doc_icon(AX + 410, AY + 90)
t(AX + 452, AY + 108, "a", "lbl")
arrow(AX + 408, AY + 110, AX + 324, AY + 128)
t(AX + 366, AY + 84, "reports", "small", "middle")
m(AX + 366, AY + 148, "p_{aε} = 0.97", 13, "middle")
# dashed per-tornado links
for name, pts in tracks_a.items():
    end = pts[-1]
    line(AX + 408, AY + 118, end[0] + 44, end[1] - 10, BLUE if p_tor[name] >= 0.5 else GRAY, 1.0,
         ' stroke-dasharray="3 3"')

# article a': anticipates ε'
rect(AX + 20, AY + 304, 170, 62, fill="#FFFFFF", stroke=BLUE_L, rx=12, sw=1.5, extra=' stroke-dasharray="5 4"')
poly([(AX + 44, AY + 342), (AX + 100, AY + 330), (AX + 150, AY + 324)], BLUE, 3.0, extra=' opacity="0.55"')
t(AX + 180, AY + 358, "ε′", "lbl", "end")
doc_icon(AX + 410, AY + 300)
t(AX + 452, AY + 318, "a′", "lbl")
arrow(AX + 408, AY + 326, AX + 194, AY + 334, dash="2 4")
t(AX + 300, AY + 322, "anticipates (published before ε′)", "small", "middle")

# NIL
doc_icon(AX + 410, AY + 196)
t(AX + 452, AY + 222, "NIL", "smallB")

t(AX + 20, AY + 388, "a reports a tornado if its location language refers to the track: 0…n of n.", "small")

# ── b: mentions and footprints ──────────────────────────────────────────────
BX, BY = 540, 16
panel(BX, BY, 520, 400, "b", "Mentions, readings and footprints")
# article zones
rect(BX + 24, BY + 54, 130, 120, fill="#FFFFFF", stroke=INK2, rx=3, sw=1.5)
line(BX + 36, BY + 70, BX + 140, BY + 70, INK, 5)
line(BX + 36, BY + 90, BX + 130, BY + 90, INK2, 2)
line(BX + 36, BY + 100, BX + 112, BY + 100, INK2, 2)
line(BX + 62, BY + 100, BX + 98, BY + 100, ORANGE, 4)
for k in range(4):
    line(BX + 36, BY + 120 + 12 * k, BX + 138 - 8 * (k % 2), BY + 120 + 12 * k, GRAY, 2)
for label, y0, y1 in (("headline", 60, 80), ("lead", 85, 106), ("body", 112, 168)):
    line(BX + 160, BY + y0, BX + 166, BY + y0, LINE, 1)
    line(BX + 166, BY + y0, BX + 166, BY + y1, LINE, 1)
    line(BX + 160, BY + y1, BX + 166, BY + y1, LINE, 1)
    t(BX + 172, BY + (y0 + y1) / 2 + 4, label, "smallM")
m(BX + 228, BY + 142, "z_{m}", 14)
# readings within the dateline state
rect(BX + 292, BY + 50, 206, 120, fill="none", stroke=GRAY, rx=10, sw=1.2, extra=' stroke-dasharray="5 4"')
t(BX + 395, BY + 162, "tier 2: state of the dateline", "smallM", "middle")
line(BX + 98, BY + 100, BX + 312, BY + 104, ORANGE, 1.2)
m(BX + 300, BY + 108, "X", 15)
for (cx, cy) in ((BX + 380, BY + 80), (BX + 448, BY + 126)):
    circle(cx, cy, 6, fill=ORANGE, stroke=ORANGE)
    line(BX + 316, BY + 102, cx - 6, cy, GRAY, 0.9, ' stroke-dasharray="2 3"')
m(BX + 404, BY + 76, "q_{mj} = 1/2", 14)
t(BX + 24, BY + 196, "each reading: county + state → Step 1;   footprint F_{mj} → Step 2", "small", math=True)

# relation classes
m(BX + 24, BY + 232, "r_{m}", 14)
glyph_y, xs = BY + 280, [BX + 70, BX + 166, BX + 262, BX + 362, BX + 460]
hexagon(xs[0], glyph_y, 22)
hexagon(xs[1], glyph_y + 6, 18)
polygon([(xs[1], glyph_y + 6), (xs[1] - 22, glyph_y - 34), (xs[1] + 22, glyph_y - 34)],
        fill="none", stroke=ORANGE, sw=1.4, extra=' stroke-dasharray="4 3"')
hexagon(xs[2], glyph_y, 24, fill=GRAY_F, stroke=GRAY)
polygon([(xs[2], glyph_y), (xs[2] - 12, glyph_y - 21), (xs[2] + 12, glyph_y - 21)], fill=ORANGE_F, stroke="none")
hexagon(xs[3] - 6, glyph_y + 14, 12, fill=GRAY_F, stroke=GRAY)
add(f'<path d="M{xs[3] - 26:.1f},{glyph_y - 18:.1f} A40,40 0 0 1 {xs[3] + 14:.1f},{glyph_y - 18:.1f} '
    f'L{xs[3] + 8:.1f},{glyph_y - 4:.1f} A30,30 0 0 0 {xs[3] - 20:.1f},{glyph_y - 4:.1f} Z" '
    f'fill="{ORANGE_F}" stroke="{ORANGE}" stroke-width="1.5"/>')
hexagon(xs[4] - 26, glyph_y + 10, 11, fill=GRAY_F, stroke=GRAY)
hexagon(xs[4] + 26, glyph_y - 10, 11, fill=GRAY_F, stroke=GRAY)
line(xs[4] - 26, glyph_y + 10, xs[4] + 26, glyph_y - 10, ORANGE, 4)
labels_b = [("in X, near X", "the X tornado"), ("north of X", ""), ("northern X", ""),
            ("5 mi north", "of X"), ("between", "X and Y")]
for x, (l1, l2) in zip(xs, labels_b):
    t(x, glyph_y + 46, l1, "small", "middle")
    if l2:
        t(x, glyph_y + 61, l2, "small", "middle")
t(BX + 24, BY + 388, "“The X tornado” is an inclusion mention of X; event names enter no other way.", "small")

# ── c: candidate episodes ───────────────────────────────────────────────────
CX, CY = 1080, 16
panel(CX, CY, 500, 400, "c", "Candidate episodes")
x0, x1 = CX + 150, CX + 470          # axis from −W to +8 d
def cx_of(day):                      # −30 … +8 days, compressed left of 0
    return x0 + (day + 30) / 38 * (x1 - x0) if day < 0 else x0 + 30 / 38 * (x1 - x0) * 0.62 + \
        day / 8 * ((x1 - x0) - 30 / 38 * (x1 - x0) * 0.62)
zero = cx_of(0)
rows_c = [("after the event", 90), ("before the event", 150), ("stated date D", 210)]
for label, yy in rows_c:
    t(CX + 20, CY + yy + 5, label, "cell")
rect(cx_of(-30), CY + 82, cx_of(1) - cx_of(-30), 16, fill=GRAY, rx=2)
t(cx_of(1) + 6, CY + 95, "+1 d", "smallM")
rect(zero, CY + 142, cx_of(8) - zero, 16, fill="none", stroke=INK2, rx=2, sw=1.4, extra=' stroke-dasharray="3 3"')
t(cx_of(8), CY + 136, "SPC outlooks", "smallM", "end")
dx = cx_of(-5)
line(dx - 22, CY + 210, dx + 22, CY + 210, INK2, 1.4)
line(dx - 22, CY + 204, dx - 22, CY + 216, INK2, 1.4)
line(dx + 22, CY + 204, dx + 22, CY + 216, INK2, 1.4)
polygon([(dx, CY + 200), (dx + 10, CY + 210), (dx, CY + 220), (dx - 10, CY + 210)], fill="#FFFFFF", stroke=INK, sw=1.6)
m(dx, CY + 194, "D ± 1 d", 13, "middle")
# axis
ay = CY + 260
line(x0, ay, x1, ay, INK2, 1.2)
for day, lab in ((-30, "−W"), (0, "t_{a}"), (8, "+8 d")):
    line(cx_of(day), ay - 5, cx_of(day), ay + 5, INK2, 1.2)
    m(cx_of(day), ay + 22, lab, 14, "middle")
line(zero, CY + 70, zero, ay, LINE, 1, ' stroke-dasharray="2 3"')
t(CX + 20, CY + 312, "An episode is a candidate if it meets one condition.", "small")
t(CX + 20, CY + 330, "Dates are local; W is fixed at the 99th percentile of the lag.", "small")
t(CX + 20, CY + 348, "Start on t_{a} or the day after: both models run, the higher decides.", "small", math=True)
t(CX + 20, CY + 388, "v3’s event-name condition is dropped: names are town names.", "smallM")

# ── d: Step 1 ───────────────────────────────────────────────────────────────
DX, DY = 20, 432
panel(DX, DY, 560, 648, "d", "Step 1: episode", fill=CARD)
feat = [("stated date", True, False, "time"), ("lag", True, True, "time"),
        ("deaths", True, False, "attr"), ("injuries", True, False, "attr"),
        ("rating (max EF)", True, False, "attr"), ("number of tornadoes", True, False, "attr"),
        ("county", True, False, "geo"), ("state", True, True, "geo"), ("dateline", True, False, "geo"),
        ("publisher", True, True, "geo"), ("outside US", True, False, "geo"),
        ("relevance label", True, True, "other"), ("watch", False, True, "other")]
fy0, fh = DY + 92, 21
m(DX + 24, DY + 62, "x_{aε}", 15)
m(DX + 236, DY + 62, "β", 15, "middle")
m(DX + 286, DY + 62, "β̃", 15, "middle")
rect(DX + 268, DY + 50, 36, fy0 + fh * len(feat) - DY - 40, fill="none", stroke=INK2, rx=10, sw=1.2,
     extra=' stroke-dasharray="2 3"')
groups = {}
for k, (name, b, bt, g) in enumerate(feat):
    yy = fy0 + fh * k
    if g == "geo":
        rect(DX + 16, yy - 15, 222 + 80, fh, fill="#DCE3EA", rx=0)
    t(DX + 24, yy, name, "cell")
    if b:
        circle(DX + 236, yy - 5, 4.5, fill=INK, stroke=INK)
    if bt:
        circle(DX + 286, yy - 5, 4.5, fill=INK, stroke=INK)
    groups.setdefault(g, []).append(yy)
def brace(x, ya, yb, label, label2=""):
    add(f'<path d="M{x},{ya - 12} q6,0 6,8 v{(yb - ya) / 2 - 2:.1f} q0,6 6,6 q-6,0 -6,6 '
        f'v{(yb - ya) / 2 - 2:.1f} q0,8 -6,8" fill="none" stroke="{INK2}" stroke-width="1.2"/>')
    t(x + 18, (ya + yb) / 2 - 2, label, "small")
    if label2:
        t(x + 18, (ya + yb) / 2 + 13, label2, "small")
brace(DX + 316, groups["attr"][0], groups["attr"][-1], "against episode", "aggregates, one each")
brace(DX + 316, groups["geo"][0], groups["geo"][-1], "county or coarser:", "readings coarsened")
t(DX + 24, fy0 + fh * len(feat) + 14, "dotted: forecast pairs (condition 2), own coefficients β̃", "smallM")

fy = fy0 + fh * len(feat) + 48
m(DX + 24, fy, "δ = dist(D, I_{ε}),   Δ = t_{a} − s_{ε}", 15)
t(DX + 24, fy + 26, "stated date", "smallM")
m(DX + 120, fy + 26, "𝕀[δ=0], 𝕀[δ≤1], 𝕀[δ≤7], 𝕀[no date]", 14)
t(DX + 24, fy + 50, "lag", "smallM")
m(DX + 120, fy + 50, "log f_{L}(Δ) − log f_{L0}(Δ)", 14)
t(DX + 24, fy + 74, "attribute i", "smallM")
m(DX + 120, fy + 74, "log [(1−ε_{i}) g_{i}(ŷ_{i} | y_{εi}, Δ) + ε_{i} P_{0i}(ŷ_{i})] − log P_{0i}(ŷ_{i})", 14)
rect(DX + 120, fy + 88, 236, 34, fill="#FFFFFF", stroke=INK2, rx=8, sw=1.3)
m(DX + 238, fy + 111, "p_{aε} = σ(β_{0} + βᵀx_{aε})", 15, "middle")
# recommended thresholds
by = fy + 146
bx0, bx1 = DX + 40, DX + 520
pr, pl = 0.30, 0.75
rect(bx0, by, (bx1 - bx0) * pr, 14, fill="#FFFFFF", stroke=INK2, rx=0, sw=1)
rect(bx0 + (bx1 - bx0) * pr, by, (bx1 - bx0) * (pl - pr), 14, fill="#B8BEC6", stroke=INK2, rx=0, sw=1)
rect(bx0 + (bx1 - bx0) * pl, by, (bx1 - bx0) * (1 - pl), 14, fill=INK, stroke=INK2, rx=0, sw=1)
for frac, lab in ((pr / 2, "no link"), ((pr + pl) / 2, "review"), ((pl + 1) / 2, "link")):
    t(bx0 + (bx1 - bx0) * frac, by - 6, lab, "small", "middle")
for frac, lab in ((0, "0"), (pr, "p_{R}"), (pl, "p_{L}"), (1, "1")):
    m(bx0 + (bx1 - bx0) * frac, by + 30, lab, 13, "middle", MUTED)
t(DX + 24, by + 54, "Every pair keeps p_{aε}; p_{R} and p_{L} are recommended with the data, not applied.", "small", math=True)
t(DX + 24, by + 72, "Role: anticipates if the forecast model (β̃) gives the higher p, else reports.", "small")

# ── e: Step 2 ───────────────────────────────────────────────────────────────
EX, EY = 600, 432
panel(EX, EY, 980, 648, "e", "Step 2: tornadoes of a reported episode", fill=CARD)
# geometry sketch
gx, gy = EX + 30, EY + 70
tr = {"τ₂": [(gx + 10, gy + 70), (gx + 90, gy + 52), (gx + 200, gy + 30)],
      "τ₁": [(gx + 10, gy + 170), (gx + 80, gy + 150), (gx + 160, gy + 146)],
      "τ₃": [(gx + 40, gy + 278), (gx + 120, gy + 262), (gx + 200, gy + 248)]}
# SPC line buffer around τ3
add(f'<path d="M{gx + 40},{gy + 278} L{gx + 200},{gy + 248}" stroke="{BLUE_L}" stroke-width="30" '
    f'stroke-linecap="round" fill="none" opacity="0.7"/>')
for name, pts in tr.items():
    poly(pts, BLUE, 3.4)
    t(pts[0][0] - 2, pts[0][1] + 22, name, "lbl")
for (rx_, ry_) in ((gx + 150, gy + 40), (gx + 60, gy + 160), (gx + 90, gy + 264), (gx + 160, gy + 256)):
    circle(rx_, ry_, 4.5, fill="#FFFFFF", stroke=BLUE, sw=1.6)
hexagon(gx + 120, gy + 46, 26)
m(gx + 120, gy + 52, "A_{mj}", 13, "middle")
m(gx + 152, gy + 18, "F_{mj}", 14)
line(gx + 120, gy + 72, gx + 120, gy + 148, INK2, 1.3, ' stroke-dasharray="3 3"')
m(gx + 128, gy + 116, "d_{mj}(τ₁)", 13)
m(gx + 40, gy + 316, "u_{0} + u_{1}L_{τ₃}", 13)
t(gx + 140, gy + 316, "SPC line", "smallM")
m(gx + 205, gy + 238, "R_{τ₃}", 13)

# hurdle densities f_r and f_0 (illustrative): point mass π at d = 0, half-t tail
hx0, hy0, hw, hh = EX + 300, EY + 90, 190, 200


def half_t(d, scale, nu):
    return 2 * (1 + (d / scale) ** 2 / nu) ** (-(nu + 1) / 2) / scale * \
        math.gamma((nu + 1) / 2) / (math.sqrt(nu * math.pi) * math.gamma(nu / 2))


pi_r, pi_0, th_r, th_0, nu = 0.62, 0.08, 3.0, 25.0, 3.0
ds = np.linspace(0.05, 60, 200)
fr = np.array([(1 - pi_r) * half_t(d, th_r, nu) for d in ds])
f0 = np.array([(1 - pi_0) * half_t(d, th_0, nu) for d in ds])
ymax = fr.max() * 1.05
def hx(d): return hx0 + 40 + d / 60 * (hw - 40)
def hyv(v): return hy0 + hh - v / ymax * (hh - 20)
line(hx0, hy0 + hh, hx0 + hw, hy0 + hh, INK2, 1.2)
line(hx0, hy0, hx0, hy0 + hh, INK2, 1.2)
rect(hx0 + 8, hy0 + hh - pi_r * (hh - 20), 14, pi_r * (hh - 20), fill=INK, rx=0)
rect(hx0 + 23, hy0 + hh - pi_0 * (hh - 20), 12, pi_0 * (hh - 20), fill=GRAY, rx=0)
m(hx0 + 10, hy0 + hh - pi_r * (hh - 20) - 6, "π_{r}", 13)
m(hx0 + 26, hy0 + hh - pi_0 * (hh - 20) - 6, "π_{0}", 13)
poly([(hx(d), hyv(v)) for d, v in zip(ds, fr)], INK, 2.0)
poly([(hx(d), hyv(v)) for d, v in zip(ds, f0)], INK2, 1.8, extra=' stroke-dasharray="5 4"')
m(hx(6), hyv(fr[8]) - 4, "f_{r}", 14)
m(hx(48), hyv(f0[-40]) - 8, "f_{0}", 14)
m(hx0 + 15, hy0 + hh + 18, "0", 12, "middle")
m(hx0 + hw, hy0 + hh + 18, "d", 13, "end")
m(hx0 + hw / 2, hy0 - 8, "ρ_{r} = f_{r} / f_{0}", 14, "middle")
arrow(EX + 262, EY + 190, EX + 292, EY + 190)
arrow(hx0 + hw + 8, EY + 190, hx0 + hw + 34, EY + 190)

# λ_m against log ρ with the floor log ω
lx0, ly0, lw, lh = EX + 540, EY + 90, 170, 200
omega = 0.12
xs_l = np.linspace(-4, 3.2, 120)
lam = np.log((1 - omega) * np.exp(xs_l) + omega)
def lx(v): return lx0 + (v + 4) / 7.2 * lw
def ly(v): return ly0 + lh / 2 - v / 3.6 * (lh / 2)
line(lx0, ly(0), lx0 + lw, ly(0), INK2, 1.0)
line(lx(0), ly0, lx(0), ly0 + lh, INK2, 1.0)
line(lx0, ly(math.log(omega)), lx0 + lw, ly(math.log(omega)), GRAY, 1.0, ' stroke-dasharray="4 3"')
poly([(lx(v), ly(v)) for v in xs_l], GRAY, 1.0, extra=' stroke-dasharray="2 3"')
poly([(lx(v), ly(w)) for v, w in zip(xs_l, lam)], INK, 2.2)
m(lx(0) + 6, ly0 + 10, "λ_{m}", 14)
m(lx0 + lw, ly(0) + 18, "log ρ", 13, "end")
m(lx0 + 2, ly(math.log(omega)) + 16, "log ω_{z,n}", 13)
arrow(lx0 + lw + 10, EY + 190, lx0 + lw + 34, EY + 190)

# per-tornado probabilities
px0, py0, pw, ph = EX + 760, EY + 90, 190, 200
alpha, T = -0.5, 1.2
Lam = {"τ₁": -3.0, "τ₂": 4.0, "τ₃": 2.5}
probs = {k: 1 / (1 + math.exp(-(alpha + v / T))) for k, v in Lam.items()}
pT = 0.5
line(px0, py0 + ph, px0 + pw, py0 + ph, INK2, 1.2)
for k, (name, pv) in enumerate(probs.items()):
    bx = px0 + 18 + k * 60
    strong = pv >= pT
    rect(bx, py0 + ph - pv * ph, 38, pv * ph, fill=BLUE if strong else BLUE_L, stroke=BLUE, rx=0, sw=1)
    t(bx + 19, py0 + ph + 18, name, "lbl", "middle")
    t(bx + 19, py0 + ph - pv * ph - 6, f"{pv:.2f}", "smallB" if strong else "smallM", "middle")
line(px0, py0 + ph - pT * ph, px0 + pw, py0 + ph - pT * ph, INK, 1.2, ' stroke-dasharray="6 4"')
m(px0 + pw + 4, py0 + ph - pT * ph + 4, "p_{T}", 13)
m(px0 + pw / 2, py0 - 26, "σ(α + Λ_{a}(τ)/T)", 14, "middle")
t(px0 + pw / 2, py0 + ph + 38, "each tornado on its own;", "smallM", "middle")
t(px0 + pw / 2, py0 + ph + 53, "need not sum to 1 over S", "smallM", "middle")

# formulas
fy = EY + 476
fx1, fx2 = EX + 30, EX + 500
m(fx1, fy, "d_{mj}(c) = dist(F_{mj}, G_{c} ∪ R_{c})", 15)
m(fx1, fy + 28, "f_{r}(d | A) = π_{r}(A) 𝕀[d=0] + (1−π_{r}(A)) 𝕀[d>0] t⁺(d; θ_{r}(A), ν)", 15)
m(fx1, fy + 56, "logit π_{r}(A) = a_{r} + b log A,    log θ_{r}(A) = c_{r} + g log A", 15)
t(fx1, fy + 80, "f₀: same form, with π₀ and θ₀, for unrelated mentions;  direction: × π v(φ; κ)", "smallM")
m(fx2, fy, "λ_{m}(c) = log[(1−ω_{z,n}) Σ_{j} q_{mj} ρ_{r}(d_{mj}(c), A_{mj}) + ω_{z,n}]", 15)
m(fx2, fy + 28, "Λ_{a}(c) = Σ_{m} λ_{m}(c)", 15)
t(fx2 + 170, fy + 28, "location only: no attribute term", "smallM")
m(fx2, fy + 56, "P(a reports c | a reports ε) = σ(α + Λ_{a}(c)/T)", 15)
m(fx2, fy + 84, "p_{ac} = p_{aε} · P(a reports c | a reports ε)", 15)
t(fx2, fy + 108, "Λ = 0: the places fit c no better than chance. Open: softmax over S instead.", "smallM")

# ── f: estimation and evaluation ────────────────────────────────────────────
FX, FY = 20, 1098
panel(FX, FY, 1560, 300, "f", "Estimation and evaluation")
cols = [("f_{L}", 1), ("f_{L0}", 1), ("W", 1), ("g_{i}, ε_{i}", 1), ("P_{0i}", 1),
        ("β, β̃", 1), ("p_{R}, p_{L}", 1),
        ("u_{0}, u_{1}", 2), ("a_{r}, c_{r}, b, g, ν, κ", 2), ("π_{0}, θ_{0}", 2), ("ω_{z,n}", 2),
        ("α, T", 2), ("p_{T}", 2), ("metrics", 3)]
rows_f = [("reference set", "SPC, DAT, Storm Events"),
          ("year-shifted pairs", "articles, dates moved by years"),
          ("random siblings", "mentions, other tornadoes"),
          ("official texts", "surveys, narratives, DAT comments"),
          ("silver validation slice", "Wikipedia-cited news, 10%"),
          ("development set", "annotated articles"),
          ("test set", "annotated articles, held out")]
# marks: (row, col) -> "e" estimated, "p" prior / first estimate, "c" checked
marks = {(0, 4): "e", (0, 7): "e", (1, 1): "e", (5, 1): "c", (2, 9): "e",
         (3, 8): "p", (4, 8): "p", (5, 8): "e", (4, 0): "p", (5, 0): "e", (5, 2): "e",
         (4, 3): "e", (5, 3): "c", (5, 5): "e", (5, 6): "e", (5, 10): "e", (5, 11): "e",
         (5, 12): "e", (6, 13): "e"}
lx_ = FX + 20
c0 = FX + 370
cw = (FX + 1540 - c0) / len(cols)
ry0, rh = FY + 104, 24
# step headers
for step, label in ((1, "Step 1"), (2, "Step 2"), (3, "Evaluation")):
    idx = [k for k, (_, s) in enumerate(cols) if s == step]
    xa, xb = c0 + idx[0] * cw + 6, c0 + (idx[-1] + 1) * cw - 6
    t((xa + xb) / 2, FY + 54, label, "head", "middle")
    line(xa, FY + 62, xb, FY + 62, INK2, 1.2)
for k, (lab, _) in enumerate(cols):
    m(c0 + (k + 0.5) * cw, FY + 86, lab, 14, "middle")
for r, (name, desc) in enumerate(rows_f):
    yy = ry0 + r * rh
    if r == 4:
        rect(FX + 14, yy - 16, 1530, rh, fill="#FDF1E7", rx=0)
    line(c0, yy - 4, FX + 1540, yy - 4, LINE, 1)
    t(lx_, yy, name, "cellB" if r == 4 else "cell")
    t(lx_ + 150, yy, desc, "smallM")
for (r, c), kind in marks.items():
    cxm, cym = c0 + (c + 0.5) * cw, ry0 + r * rh - 4
    if kind == "e":
        circle(cxm, cym, 5.5, fill=INK, stroke=INK)
    elif kind == "p":
        circle(cxm, cym, 5.5, fill="#FFFFFF", stroke=INK, sw=1.6)
    else:
        polygon([(cxm, cym - 6), (cxm + 6, cym), (cxm, cym + 6), (cxm - 6, cym)], fill="#FFFFFF", stroke=INK, sw=1.4)
ly_ = ry0 + len(rows_f) * rh + 14
circle(FX + 26, ly_ - 4, 5.5, fill=INK, stroke=INK)
t(FX + 38, ly_, "estimated", "small")
circle(FX + 120, ly_ - 4, 5.5, fill="#FFFFFF", stroke=INK, sw=1.6)
t(FX + 132, ly_, "prior / first estimate", "small")
polygon([(FX + 286, ly_ - 10), (FX + 292, ly_ - 4), (FX + 286, ly_ + 2), (FX + 280, ly_ - 4)],
        fill="#FFFFFF", stroke=INK, sw=1.4)
t(FX + 298, ly_, "checked on", "small")
t(FX + 400, ly_, "u₀, u₁: 90% quantile regression of the DAT track’s distance from the SPC line on path length.  "
                 "Kernel: official-text MLE → news shift on the slice → dev set with those priors.", "smallM")
t(FX + 400, ly_ + 16, "The other 90% of the silver set is held out, unread. P₀ᵢ: over the wrong candidates "
                      "of the same article.", "smallM")
# years strip
yx0 = FX + 1140
t(yx0 - 8, FY + 30, "2010", "smallM", "end")
test_years = {2013, 2019, 2023}   # illustrative
for k, year in enumerate(range(2010, 2026)):
    rect(yx0 + k * 15, FY + 19, 12, 12, fill=INK if year in test_years else "#C9CED4", rx=1)
t(yx0 + 16 * 15 + 4, FY + 30, "2025", "smallM")
rect(yx0 + 16 * 15 + 46, FY + 19, 12, 12, fill=INK, rx=1)
t(yx0 + 16 * 15 + 62, FY + 30, "test", "smallM")
rect(yx0 + 16 * 15 + 98, FY + 19, 12, 12, fill="#C9CED4", rx=1)
t(yx0 + 16 * 15 + 114, FY + 30, "dev", "smallM")

add("</svg>")
OUT.write_text("\n".join(o), encoding="utf-8")
print("wrote", OUT)
