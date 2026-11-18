"""Draw docs/figures/linker_overview.svg: the linker traced through one example article.

Render to PNG with headless Chrome:
  chrome --headless=new --force-device-scale-factor=2 --window-size=1600,1084 \
         --screenshot=docs/figures/linker_overview.png docs/figures/linker_overview.svg
"""
import sys

OUT = sys.argv[1] if len(sys.argv) > 1 else str(__import__("pathlib").Path(__file__).resolve().parents[1] / "docs/figures/linker_overview.svg")
W, H = 1600, 1084

INK, INK2, MUTED, LINE = "#1F2328", "#444C56", "#6E7781", "#D0D7DE"
CARD, PAIR, PAIRS = "#F6F8FA", "#EEF6F7", "#9CCBD0"
RED, GRAY, TEAL = "#B23A48", "#8C959F", "#0E7C86"
FAM = {"TIME": "#2F6DB5", "PLACE": "#2E8B57", "RELATION": "#0E7C86", "FACT": "#C8752A"}

o = []
def add(s): o.append(s)
def esc(s): return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
def t(x, y, s, cls="cell", anchor="start", fill=None, raw=False, extra=""):
    f = f' fill="{fill}"' if fill else ""
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    add(f'<text class="{cls}" x="{x}" y="{y}"{a}{f}{extra}>{s if raw else esc(s)}</text>')
def sub(base, s):  # base text with a subscript
    return f'{esc(base)}<tspan dy="4" font-size="0.72em">{esc(s)}</tspan><tspan dy="-4">&#8203;</tspan>'
def rect(x, y, w, h, fill="none", stroke="none", rx=8, sw=1, extra=""):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{extra}/>')
def line(x1, y1, x2, y2, stroke=INK2, sw=1.5, extra=""):
    add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="{sw}"{extra}/>')

add(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Helvetica Neue, Helvetica, Arial, sans-serif">
<title>Linker overview</title>
<defs>
  <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4A4F57"/></marker>
  <marker id="arrM" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/></marker>
</defs>
<style>
  .title {{ font-size: 30px; font-weight: 700; fill: {INK}; }}
  .subtitle {{ font-size: 16px; fill: #57606A; }}
  .inB {{ font-size: 14px; font-weight: 700; fill: {INK}; }}
  .in {{ font-size: 14px; fill: {INK}; }}
  .inQ {{ font-size: 14px; fill: {INK}; font-style: italic; }}
  .scope {{ font-size: 12.5px; font-weight: 700; letter-spacing: 0.03em; }}
  .stepT {{ font-size: 16px; font-weight: 700; fill: {INK}; }}
  .stepS {{ font-size: 12.5px; fill: {INK2}; }}
  .num {{ font-size: 12px; font-weight: 700; fill: #FFFFFF; }}
  .cardH {{ font-size: 11px; font-weight: 700; fill: {MUTED}; letter-spacing: 0.06em; }}
  .famL {{ font-size: 11px; font-weight: 700; letter-spacing: 0.05em; }}
  .cell {{ font-size: 13px; fill: {INK}; }}
  .tcell {{ font-size: 12px; fill: {INK}; }}
  .cellB {{ font-size: 13px; font-weight: 700; fill: {INK}; }}
  .cellQ {{ font-size: 13px; fill: {INK}; font-style: italic; }}
  .small {{ font-size: 11.5px; fill: {INK2}; }}
  .smallM {{ font-size: 11.5px; fill: {MUTED}; }}
  .mono {{ font-size: 11.5px; fill: {INK}; font-family: Menlo, Consolas, monospace; }}
  .monoB {{ font-size: 11.5px; fill: {INK}; font-weight: 700; font-family: Menlo, Consolas, monospace; }}
  .panelT {{ font-size: 18px; font-weight: 700; fill: {INK}; }}
  .panelS {{ font-size: 13px; fill: {MUTED}; }}
  .lbl {{ font-size: 13px; font-weight: 700; fill: {INK}; }}
  .foot {{ font-size: 12px; fill: {MUTED}; }}
</style>
<rect x="0" y="0" width="{W}" height="{H}" fill="#FFFFFF"/>''')

# ---- title -------------------------------------------------------------
t(34, 46, "The linker, followed through one article", "title")
t(34, 74, "Each article gets a set of links (target, role): target = an episode or one of its tornadoes, role = describes or mentions. "
          "No link = NIL.", "subtitle")

# ---- inputs ------------------------------------------------------------
rect(34, 90, 522, 76, CARD, LINE)
t(50, 112, '<tspan class="inB">Article</tspan><tspan class="in">   published Tuesday, March 16</tspan>', raw=True)
t(50, 133, "“Tornado tears through Cave City. The tornado touched down", "inQ")
t(50, 153, "Sunday night, crossed Highway 167 and killed two people.”", "inQ")
rect(568, 90, 998, 76, CARD, LINE)
t(584, 112, '<tspan class="inB">Reference set</tspan><tspan class="in">   4,325 episodes (outbreaks, 2010–2025), each with its tornadoes</tspan>', raw=True)
t(584, 133, "each tornado: track (damage polygon, surveyed line or straight line), start time,", "in")
t(584, 153, "rating, deaths, injuries, path length and width", "in")

# ---- columns -----------------------------------------------------------
cols = []  # (x, w, scope)
x = 34
for w, sc in [(166, "a"), (166, "a"), (166, "a"), (206, "p"), (206, "p"), (206, "p"), (166, "a"), (166, "a")]:
    cols.append((x, w, sc)); x += w + 12

# scope brackets
def bracket(x1, x2, label, color, lx=None):
    line(x1, 190, x2, 190, color, 1.4); line(x1, 190, x1, 196, color, 1.4); line(x2, 190, x2, 196, color, 1.4)
    t(lx if lx else (x1 + x2) / 2, 184, label, "scope", "middle", color)
bracket(34, 556, "ONCE PER ARTICLE", MUTED, 473)
bracket(568, 1210, "ONCE PER PAIR: ARTICLE × EACH CANDIDATE (ε, τ₁, τ₂, …)", TEAL)
bracket(1222, 1566, "ONCE PER ARTICLE", MUTED)

# input arrows
for cx in (cols[0][0] + 83, cols[1][0] + 83):
    pass

steps = [
    ("1", "Blocking", ["candidates near in time,", "or a date / place named"]),
    ("2", "Extraction", ["reads the article only:", "when · where · how bad"]),
    ("3a", "Lookup", ["every reading of a name;", "no candidate needed"]),
    ("3b", "Resolve + measure", ["nearest reading to the track;", "raw distance, crossing, gap"]),
    ("4", "Comparison", ["raw values → a few bins:", "the comparison vector γ"]),
    ("5", "Scoring", ["weight per bin = log m/u,", "added up, + prior"]),
    ("6", "Decision", ["episode first,", "then one tornado?"]),
    ("7", "Role + copies", ["describes or mentions;", "copies share links"]),
]
SY, SH = 202, 80
CY, CH = 294, 330
for (x, w, sc), (n, title, lines_) in zip(cols, steps):
    rect(x, SY, w, SH, "#FFFFFF", TEAL if sc == "p" else "#8C959F", 10, 1.4)
    add(f'<circle cx="{x+18}" cy="{SY+22}" r="12" fill="{TEAL if sc == "p" else "#4A4F57"}"/>')
    t(x + 18, SY + 26, n, "num", "middle")
    t(x + 36, SY + 28, title, "stepT")
    t(x + 12, SY + 52, lines_[0], "stepS"); t(x + 12, SY + 70, lines_[1], "stepS")
    rect(x, CY, w, CH, PAIR if sc == "p" else CARD, PAIRS if sc == "p" else LINE, 10)
for i in range(7):
    x, w, _ = cols[i]
    add(f'<line x1="{x+w+1}" y1="{SY+SH/2}" x2="{x+w+11}" y2="{SY+SH/2}" stroke="#4A4F57" stroke-width="1.6" marker-end="url(#arr)"/>')
# inputs feed: article → 1, 2 ; reference → 1, 3b
for cx in (cols[0][0] + 140, cols[1][0] + 83):
    add(f'<line x1="{cx}" y1="166" x2="{cx}" y2="{SY-1}" stroke="{MUTED}" stroke-width="1.2" marker-end="url(#arrM)"/>')
cx = cols[3][0] + 103
add(f'<line x1="{cx}" y1="166" x2="{cx}" y2="{SY-1}" stroke="{MUTED}" stroke-width="1.2" marker-end="url(#arrM)"/>')

# ---- card 1: blocking ---------------------------------------------------
x, w, _ = cols[0]; y = CY
t(x + 12, y + 22, "CANDIDATES", "cardH")
t(x + 12, y + 46, "published Mar 16:", "cell")
t(x + 12, y + 64, "keep events dated", "cell")
t(x + 12, y + 82, "Mar 2 – Mar 19", "cellB")
for i in range(15):
    r_, c_ = divmod(i, 5)
    fill = RED if i == 0 else "#C9CED4"
    rect(x + 14 + c_ * 24, y + 98 + r_ * 24, 18, 18, fill, "none", 4)
t(x + 12, y + 186, "15 episodes,", "cellB")
t(x + 12, y + 204, "95 tornadoes", "cell")
t(x + 12, y + 228, "red: ε = Arkansas,", "small")
t(x + 12, y + 243, "Mar 14, 12 tornadoes", "small")
t(x + 12, y + 272, "also kept: events whose", "smallM")
t(x + 12, y + 287, "date or place the text", "smallM")
t(x + 12, y + 302, "states (keys K2, K3)", "smallM")

# ---- card 2: extraction -------------------------------------------------
x, w, _ = cols[1]; y = CY
t(x + 12, y + 22, "EVIDENCE RECORD", "cardH")
items = [("TIME", "“Sunday night”", "→ Mar 14, evening"),
         ("PLACE", "“Cave City”", "→ a town name"),
         ("RELATION", "“crossed Highway 167”", "→ crossing a road"),
         ("FACT", "“killed two people”", "→ deaths = 2")]
for i, (fam, q, nrm) in enumerate(items):
    yy = y + 48 + i * 62
    rect(x + 12, yy - 9, 3, 44, FAM[fam], "none", 1)
    t(x + 21, yy, fam, "famL", fill=FAM[fam])
    t(x + 21, yy + 18, q, "cellQ")
    t(x + 21, yy + 34, nrm, "small")
t(x + 12, y + 304, "no tornado data used", "smallM")

# ---- card 3: lookup -----------------------------------------------------
x, w, _ = cols[2]; y = CY
t(x + 12, y + 22, "ALL READINGS", "cardH")
t(x + 12, y + 46, "“Cave City”", "cellQ")
t(x + 18, y + 66, "• Cave City, AR", "cell")
t(x + 18, y + 84, "• Cave City, KY", "cell")
t(x + 12, y + 102, "k = 2 namesakes", "small")
t(x + 12, y + 134, "“Highway 167”", "cellQ")
t(x + 18, y + 154, "• US-167", "cell")
t(x + 18, y + 172, "• AR-167, …", "cell")
t(x + 12, y + 190, "every route numbered 167", "small")
t(x + 12, y + 226, "looked up once,", "smallM")
t(x + 12, y + 241, "cached with the record", "smallM")
t(x + 12, y + 272, "(dates were already", "smallM")
t(x + 12, y + 287, "normalised in step 2)", "smallM")

# ---- tables for 3b and 4 -----------------------------------------------
rows = ["lag (days)", "Cave City", "Hwy 167", "deaths", "≈ 7 p.m."]
def table(x, y, header, vals, notes, labels=None):
    rows_ = labels or rows
    t(x + 12, y + 22, header, "cardH")
    cxs = [x + 100, x + 140, x + 178]
    for cx_, lab, col in zip(cxs, ["ε", "τ₁", "τ₂"], [RED, RED, GRAY]):
        t(cx_, y + 46, lab, "cellB", "middle")
        line(cx_ - 12, y + 52, cx_ + 12, y + 52, col, 3)
    for i, (lab, vv) in enumerate(zip(rows_, vals)):
        yy = y + 74 + i * 25
        t(x + 12, yy, lab, "small")
        for cx_, v in zip(cxs, vv):
            muted = v in ("—",)
            t(cx_, yy, v, "smallM" if muted else "tcell", "middle")
        line(x + 10, yy + 8, x + 196, yy + 8, "#D6E6E8", 1)
    for i, s in enumerate(notes):
        t(x + 12, y + 214 + i * 15, s, "smallM" if s.startswith("(") else "small")

x, w, _ = cols[3]
table(x, CY, "RAW VALUES",
      [["2", "2", "2"], ["0.5", "0.5", "40"], ["yes", "yes", "no"], ["5", "2", "0"], ["—", "6:52", "4:10"]],
      labels=["lag (days)", "Cave City, km", "Hwy 167", "deaths", "≈ 7 p.m."], notes=["article: 2 killed, ~7 p.m.", "town: nearest reading per", "track is Cave City, AR", "(Cave City, KY ≈ 520 km off)",
       "ε: its 12 tracks together,", "deaths summed"])
x, w, _ = cols[4]
table(x, CY, "BINS = VECTOR γ",
      [["0–3", "0–3", "0–3"], ["on", "on", "far"], ["✓", "✓", "✗"], ["≤ sum", "match", "contra"], ["—", "✓", "✗"]],
      ["a few bins per row,", "fixed in advance", "article silent → own bin", "(e.g. deaths not stated)",
       "our data silent → row is", "skipped, never a penalty"])

# ---- card 5: scoring ----------------------------------------------------
x, w, _ = cols[5]; y = CY
t(x + 12, y + 22, "WEIGHTS, ADDED UP", "cardH")
t(x + 12, y + 46, "Episode score", "cellB")
t(x + 12, y + 62, "lag · town · road · deaths", "smallM")
t(x + 12, y + 84, "ε", "cellB"); t(x + 30, y + 84, "+1.2 +4.0 +3.0 +1.0", "mono"); t(x + 196, y + 84, "+9.2", "monoB", "end")
t(x + 12, y + 101, "u: other episodes in window", "small")
t(x + 12, y + 132, "Tornado score", "cellB")
t(x + 12, y + 148, "town · road · deaths · time", "smallM")
t(x + 12, y + 170, "τ₁", "cellB"); t(x + 30, y + 170, "+2.5 +3.0 +2.0 +1.0", "mono"); t(x + 196, y + 170, "+8.5", "monoB", "end")
t(x + 12, y + 190, "τ₂", "cellB"); t(x + 30, y + 190, "−1.5 −1.0 −2.0 −1.0", "mono"); t(x + 196, y + 190, "−5.5", "monoB", "end")
t(x + 12, y + 207, "u: siblings in the episode", "small")
t(x + 12, y + 238, "same bin, other weight: a town", "small")
t(x + 12, y + 253, "on the track is rare among other", "small")
t(x + 12, y + 268, "outbreaks, common among siblings", "small")
t(x + 12, y + 298, "lag drops out inside ε (same", "smallM")
t(x + 12, y + 313, "for all); + log prior odds", "smallM")

# ---- card 6: decision ---------------------------------------------------
x, w, _ = cols[6]; y = CY
t(x + 12, y + 22, "LINKS", "cardH")
ax0, ax1 = x + 12, x + 154
zones = [(ax0, x + 58, "#EAEEF2", "no"), (x + 58, x + 104, "#FBEFD9", "review"), (x + 104, ax1, "#DDF1E4", "link")]
for z0, z1, fl, lab in zones:
    rect(z0, y + 52, z1 - z0, 18, fl, "none", 0)
    t((z0 + z1) / 2, y + 86, lab, "smallM", "middle")
line(x + 58, y + 48, x + 58, y + 74, INK2, 1); line(x + 104, y + 48, x + 104, y + 74, INK2, 1)
add(f'<path d="M{x+138},{y+50} l-6,-9 h12 z" fill="{RED}"/>')
t(x + 138, y + 38, "ε +9.2", "small", "middle")
t(x + 12, y + 110, "→ link ε", "cellB")
t(x + 12, y + 134, "then each tornado:", "small")
t(x + 12, y + 149, "score ≥ " + sub("T", "descend"), "small", raw=True)
for i, (lab, sc_, hi) in enumerate([("τ₁", "+8.5", True), ("τ₂", "−5.5", False), ("…", "", False)]):
    bx = x + 12 + i * 50
    rect(bx, y + 160, 44, 26, "#FFFFFF", RED if hi else GRAY, 5, 2 if hi else 1)
    t(bx + 22, y + 178, lab, "cellB" if hi else "cell", "middle")
    if sc_:
        t(bx + 22, y + 202, sc_, "small", "middle")
t(x + 12, y + 228, "→ link τ₁, drop ε", "cellB")
t(x + 12, y + 258, "none passes → stays at ε", "smallM")
t(x + 12, y + 273, "several pass → link each", "smallM")
t(x + 12, y + 288, "no episode → NIL", "smallM")
t(x + 12, y + 303, "thresholds set on labels", "smallM")

# ---- card 7: role + copies ---------------------------------------------
x, w, _ = cols[7]; y = CY
t(x + 12, y + 22, "FINAL OUTPUT", "cardH")
t(x + 12, y + 46, "τ₁ in headline, lede", "small")
t(x + 12, y + 61, "and most of the text", "small")
t(x + 12, y + 82, "→ describes", "cellB")
t(x + 12, y + 104, "(one passing sentence", "smallM")
t(x + 12, y + 119, "would be: mentions)", "smallM")
for i in range(3):
    rect(x + 14 + i * 7, y + 138 + i * 7, 36, 46, "#FFFFFF", GRAY, 3)
for k in range(4):
    line(x + 34, y + 160 + k * 7, x + 60, y + 160 + k * 7, "#C9CED4", 1.5)
t(x + 76, y + 156, "AP copy in", "small")
t(x + 76, y + 171, "108 outlets", "small")
t(x + 12, y + 214, "copies within ±3 days", "small")
t(x + 12, y + 229, "share the same links", "small")
rect(x + 8, y + 252, w - 16, 58, "#FBEFF1", RED, 7, 1.2)
t(x + w / 2, y + 274, "links of this article", "smallM", "middle")
t(x + w / 2, y + 296, "(τ₁, describes)", "cellB", "middle")

# ---- bottom panels ------------------------------------------------------
PY, PH = 642, 392
for px, pw in [(34, 522), (568, 532), (1112, 454)]:
    rect(px, PY, pw, PH, "#FFFFFF", LINE, 12, 1.2)

# Panel A: map
px = 34
t(px + 20, PY + 32, "3a → 3b: one name, many places", "panelT")
t(px + 20, PY + 52, "each name is resolved per candidate, to the reading nearest its track", "panelS")
mx0, my0, mx1, my1 = px + 16, PY + 66, px + 506, PY + 376
rect(mx0, my0, mx1 - mx0, my1 - my0, "#F7F9F7", "none", 8)
# highway US-167: from (330,712) to (372,988) in map space shifted
hw = [(px + 300, my0 + 2), (px + 332, my1 - 2)]
line(hw[0][0], hw[0][1], hw[1][0], hw[1][1], "#B9BEC5", 6, ' stroke-linecap="round"')
line(hw[0][0], hw[0][1], hw[1][0], hw[1][1], "#FFFFFF", 1.5, ' stroke-dasharray="6 6"')
t(hw[0][0] + 12, my0 + 22, "US-167", "lbl")
# tau1 track
a1, b1 = (px + 96, my0 + 100), (px + 486, my0 + 4 + 10)
def ycur(p, q, xx): return p[1] + (q[1] - p[1]) * (xx - p[0]) / (q[0] - p[0])
add(f'<line x1="{a1[0]}" y1="{a1[1]}" x2="{b1[0]}" y2="{b1[1]}" stroke="{RED}" stroke-opacity="0.22" stroke-width="14" stroke-linecap="round"/>')
line(*a1, *b1, RED, 2.6, ' stroke-linecap="round"')
t(b1[0] - 30, b1[1] + 30, "τ₁", "lbl")
# Cave City on tau1
ccx = px + 240; ccy = ycur(a1, b1, ccx) - 2
add(f'<circle cx="{ccx}" cy="{ccy}" r="6" fill="{INK}"/>')
t(ccx - 12, ccy - 14, "Cave City, AR", "lbl", "middle")
# crossing marker
# intersection of tau1 with highway
def inter(p1, p2, p3, p4):
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = p1, p2, p3, p4
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    tt = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
    return x1 + tt * (x2 - x1), y1 + tt * (y2 - y1)
ix, iy = inter(a1, b1, hw[0], hw[1])
add(f'<circle cx="{ix:.1f}" cy="{iy:.1f}" r="9" fill="none" stroke="{TEAL}" stroke-width="2.2"/>')
# tau2 track, west of highway, 40 km south of Cave City
a2, b2 = (px + 56, my0 + 280), (px + 286, my0 + 228)
line(*a2, *b2, GRAY, 2.6, ' stroke-dasharray="9 6" stroke-linecap="round"')
t(a2[0] + 6, a2[1] - 12, "τ₂", "lbl")
y2c = ycur(a2, b2, ccx)
add(f'<line x1="{ccx}" y1="{ccy+10}" x2="{ccx}" y2="{y2c-6:.1f}" stroke="{MUTED}" stroke-width="1.2" marker-start="url(#arrM)" marker-end="url(#arrM)"/>')
t(ccx + 8, (ccy + y2c) / 2 + 4, "40 km", "small")
# off-map Cave City KY
t(mx1 - 10, my0 + 122, "Cave City, KY →", "small", "end")
t(mx1 - 10, my0 + 137, "≈ 520 km away,", "smallM", "end")
t(mx1 - 10, my0 + 152, "not chosen", "smallM", "end")
# check box
bx, by = px + 360, my0 + 214
rect(bx, by, 136, 84, "#FFFFFF", LINE, 6)
t(bx + 10, by + 20, "Cave City → track", "small")
t(bx + 10, by + 36, f"τ₁ 0.5 km   τ₂ 40 km", "cell")
t(bx + 10, by + 56, "crossed US-167", "small")
t(bx + 10, by + 72, "τ₁ ✓   τ₂ ✗", "cell")
# scale bar
line(mx0 + 14, my1 - 14, mx0 + 54, my1 - 14, INK2, 2)
t(mx0 + 60, my1 - 10, "10 km", "smallM")
t(mx0 + 14, my0 + 22, "schematic", "smallM")

# Panel B: weights from counts
px = 568
t(px + 20, PY + 32, "5: where a weight comes from", "panelT")
t(px + 20, PY + 52, "time row, measured: 873 silver articles against every episode in their window", "panelS")
# legend
lx, ly = px + 44, PY + 80
rect(lx, ly - 10, 12, 12, RED, "none", 2); t(lx + 18, ly, "m: correct pairs (silver links)", "small")
rect(lx + 220, ly - 10, 12, 12, GRAY, "none", 2); t(lx + 238, ly, "u: wrong pairs (the other episodes)", "small")
base, top = PY + 300, PY + 104
scale = (base - top) / 45
gx0 = px + 64
for v in (0, 20, 40):
    yy = base - v * scale
    line(gx0 - 4, yy, px + 512, yy, "#EAEEF2" if v else "#B9BEC5", 1)
    t(gx0 - 8, yy + 4, f"{v}%" if v else "0", "smallM", "end")
bins = [("0–1 d", 42, 11, "+1.9"), ("2–3 d", 28, 13, "+1.2"), ("4–7 d", 19, 25, "−0.3"), ("8–14 d", 10, 35, "−1.8")]
gw = (px + 512 - gx0) / 4
def bar(x0, wv, val, fill):
    h = val * scale; r = 4
    add(f'<path d="M{x0},{base} V{base-h+r} Q{x0},{base-h} {x0+r},{base-h} H{x0+wv-r} Q{x0+wv},{base-h} {x0+wv},{base-h+r} V{base} Z" fill="{fill}"/>')
    t(x0 + wv / 2, base - h - 6, f"{val}%", "smallM", "middle")
for i, (lab, m, u, wgt) in enumerate(bins):
    cx_ = gx0 + gw * (i + 0.5)
    bar(cx_ - 33, 32, m, RED); bar(cx_ + 1, 32, u, GRAY)
    t(cx_, base + 18, lab, "small", "middle")
    t(cx_, base + 46, wgt, "cellB", "middle")
t(px + 20, base + 46, "weight", "smallM")
t(px + 20, base + 60, "log₂ m/u", "smallM")
t(px + 20, PY + 380, "+1 = twice as likely to be correct. Tornado level: same counting, u from the siblings.", "smallM")

# Panel C: two comparison groups
px = 1112
t(px + 20, PY + 32, "6: two levels, two comparison groups", "panelT")
t(px + 20, PY + 52, "the same bin weighs differently because the wrong pairs differ", "panelS")
t(px + 20, PY + 80, "Episode score: right outbreak vs. other outbreaks", "lbl")
tl0, tl1, tly = px + 30, px + 430, PY + 128
line(tl0, tly, tl1, tly, "#B9BEC5", 1.5)

def dx(d): return tl0 + (d - 2) / 17 * (tl1 - tl0)
picks = [2, 3, 3, 5, 6, 7, 8, 9, 10, 11, 12, 15, 17, 19]
for j, d in enumerate(picks):
    yy = tly - 10 - (j % 2) * 14
    add(f'<circle cx="{dx(d) + (j%3)*4:.1f}" cy="{yy}" r="6" fill="#C9CED4"/>')
ex = dx(14)
add(f'<circle cx="{ex:.1f}" cy="{tly-12}" r="8" fill="{RED}"/>')
t(ex, tly - 26, "ε", "lbl", "middle")
add(f'<path d="M{dx(16):.1f},{tly+2} v10" stroke="{INK2}" stroke-width="1.5"/>')
t(dx(16), tly + 26, "published", "smallM", "middle")
t(tl0, tly + 18, "Mar 2", "smallM", "middle"); t(tl1, tly + 18, "Mar 19", "smallM", "middle")
t(px + 20, tly + 46, "u: the 14 other episodes in the window", "small")
# zoom
zx0, zy0, zx1, zy1 = px + 20, PY + 200, px + 434, PY + 344
add(f'<path d="M{ex:.1f},{tly-4} L{zx0+300},{zy0} M{ex:.1f},{tly-4} L{zx1-20},{zy0}" stroke="{RED}" stroke-opacity="0.35" stroke-width="1.2" fill="none"/>')
rect(zx0, zy0, zx1 - zx0, zy1 - zy0, "#FBF7F8", RED, 8, 1.2)
t(zx0 + 12, zy0 + 20, "Tornado score inside ε: right tornado vs. its siblings", "lbl")
hwx = zx0 + 250
line(hwx, zy0 + 30, hwx + 8, zy1 - 4, "#B9BEC5", 4)
sib = [((60, 60), (120, 48)), ((30, 120), (95, 104)), ((110, 92), (150, 84)), ((150, 52), (232, 34)),
       ((168, 128), (240, 112)), ((278, 118), (350, 100)), ((300, 60), (392, 44)), ((330, 132), (400, 116)),
       ((40, 88), (80, 80)), ((262, 82), (300, 74)), ((360, 82), (404, 72))]
for (p, q) in sib:
    line(zx0 + p[0], zy0 + 30 + p[1] * 0.85, zx0 + q[0], zy0 + 30 + q[1] * 0.85, "#A9B0B8", 2.2, ' stroke-linecap="round"')
t1a, t1b = (zx0 + 150, zy0 + 30 + 106 * 0.85), (zx0 + 330, zy0 + 30 + 66 * 0.85)
line(*t1a, *t1b, RED, 3, ' stroke-linecap="round"')
t(t1b[0] + 8, t1b[1] + 4, "τ₁", "lbl")
ccx2 = zx0 + 200; ccy2 = ycur(t1a, t1b, ccx2) - 1
add(f'<circle cx="{ccx2}" cy="{ccy2:.1f}" r="5" fill="{INK}"/>')
t(ccx2 - 8, ccy2 + 18, "Cave City", "small", "middle")
t(px + 20, PY + 364, "u: the 11 siblings. Some also pass near Cave City, so the town", "small")
t(px + 20, PY + 380, "weighs less here; crossing US-167 and the deaths decide.", "small")

# ---- footer -------------------------------------------------------------
t(34, H - 16, "Example made up, except the time weights and counts (silver links and Media Cloud, checked 2026-11-18). "
              "Weights after Fellegi & Sunter (1969) and fastLink (Enamorado et al., 2019); u on blocked pairs (Murray, 2016). Maps schematic.", "foot")
add("</svg>")
open(OUT, "w").write("\n".join(o))
print("wrote", OUT)
