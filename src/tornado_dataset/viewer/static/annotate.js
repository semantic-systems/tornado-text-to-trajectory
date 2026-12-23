/* The annotation form: what both tasks share (text, saving, marking words, pages, moving). The questions are in
   annotate_places.js and annotate_roles.js; the project's task decides which one is loaded. A task is one object, Task:
     empty, start(it)      an unanswered item, and what the task adds to an item
     steps(it), isDone     the questions of an item, and which are answered
     Q[step](it, st)       one question {h, p, b, warn, go, stop, foot, arm}
     article, strip, help  the panes beside it
     picked()              words were marked in the article
     feedback, compare     the pages after a practice answer and for the coordinator
     Do, key, clicked, input, drawn, leave   what happens on clicks, keys and between steps
   All positions count characters as Python does (code points), so they fit the records. */
'use strict';
const BASE = location.pathname.replace(/\/?$/, '/');
const $ = (q, el = document) => el.querySelector(q), $$ = (q, el = document) => [...el.querySelectorAll(q)];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const rich = s => esc(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
const clone = x => JSON.parse(JSON.stringify(x));
let me, G, Task, S = { view: 'home' };

/* ── server ───────────────────────────────────────────────────────────── */
async function api(path, body) {
  let r;
  try { r = await fetch(BASE + 'api/' + path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}); }
  catch { throw { offline: true }; }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw { status: r.status, error: j.error || 'The form could not do this.', offline: r.status >= 500 };
  return j;
}

/* ── text and words ───────────────────────────────────────────────────── */
const WORD = /(?:\p{L}\.){2,}|(?:[Nn]orth|[Ss]outh|[Ee]ast|[Ww]est)(?:-(?:north|south)?(?:east|west|north|south))+(?!\p{L})|\b(?:St|Ave|Rd|Hwy|Mt|Ft|Dr|Blvd|Rte|Ln|Pkwy|Co|Ala|Ariz|Ark|Calif|Colo|Conn|Del|Fla|Ga|Ill|Ind|Kans?|Ky|La|Md|Mass|Mich|Minn|Miss|Mo|Mont|Nebr?|Nev|Okla|Ore|Pa|Tenn|Tex|Va|Vt|Wash|Wis|Wyo)\.|[A-Z]{1,3}-\d+\p{L}?|\d+-\p{L}+|\d+(?:[.,:/]\d+)*\p{L}*|(?:(?!['’]s\b)[\p{L}\p{N}])+(?:['’](?!s\b)\p{L}+)*|['’]s\b|[^\s]/gu;
class Text {
  constructor(t) { this.c = [...t]; }
  slice(a, b) { return this.c.slice(a, b).join(''); }
  words(a, b) {                                           // [{s, e, t}] between two positions
    const str = this.slice(a, b), out = []; let u = 0, p = a;
    for (const m of str.matchAll(WORD)) { p += [...str.slice(u, m.index)].length; const n = [...m[0]].length; out.push({ s: p, e: p + n, t: m[0] }); p += n; u = m.index + m[0].length; }
    return out;
  }
}
const PUNCT = /^[,;:.!?"“”‘’]$/;
function toRange(words, a, b) {                           // word indices → copied text, loose punctuation at the ends left out
  if (a > b) [a, b] = [b, a];
  while (b > a && PUNCT.test(words[b].t)) b--;
  while (a < b && PUNCT.test(words[a].t)) a++;
  return [a, b];
}

/* ── one item: an article (places) or one place in it (roles) ────────── */
function makeItem(art, ref, kind) {
  const s = ref.saved;
  return Task.start({ art, ref, kind, key: ref.key, ans: { ...Task.empty(), ...clone(s?.answer || {}) }, n: s?.n || 0, status: s?.status || 'new', note: s?.note || '', flag: !!s?.flag, seconds: s?.seconds || 0 });
}

/* ── saving: every change, at once, one after the other ───────────────── */
const Save = { chain: Promise.resolve(), timer: 0, state: 'idle', at: null };
const stashKey = it => ['annotate', me.project, me.name || 'resolved', it.kind, it.key].join('|');
const body = (it, status) => ({ key: it.key, base: it.n, status, answer: it.ans, note: it.note, flag: it.flag, seconds: it.seconds, origin: it.origin });
function touch(it) {
  it.dirty = true; it.status = 'draft'; it.problems = null;
  try { localStorage.setItem(stashKey(it), JSON.stringify(body(it, 'draft'))); } catch { /* private window: the server copy is enough */ }
  clearTimeout(Save.timer); Save.timer = setTimeout(() => push(it, 'draft').catch(() => {}), 450); showSave('saving');
}
function push(it, status) {
  clearTimeout(Save.timer);
  const job = Save.chain.then(async () => {
    if (status === 'draft' && !it.dirty) return null;
    showSave('saving'); it.dirty = false;
    try {
      const r = await api('save/' + it.kind, body(it, status));
      it.n = r.saved.n; it.ref.saved = r.saved; if (!it.dirty) { it.status = r.saved.status; localStorage.removeItem(stashKey(it)); }
      showSave('saved', r.saved.saved_at); return r;
    } catch (e) {
      it.dirty = true;
      if (e.offline) { showSave('offline'); setTimeout(() => it.dirty && push(it, 'draft').catch(() => {}), 3000); }
      else if (e.status === 409) { it.conflict = true; showSave('conflict'); draw(); }
      else showSave('refused', e.error);
      throw e;
    }
  });
  Save.chain = job.catch(() => {});
  return job;
}
function showSave(state, x) {
  Save.state = state; if (state === 'saved') Save.at = x;
  const el = $('#save'); if (!el) return;
  const t = Save.at && new Date(Save.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  el.className = state;
  el.textContent = { idle: t ? `Saved ${t}` : 'Saved as you go', saving: 'Saving …', saved: `Saved ${t}`, offline: 'Not saved yet. Trying again …', conflict: 'Not saved', refused: 'Not saved' }[state];
  if (state === 'offline') say('The answer is not saved yet. The form keeps trying.');
}
const say = t => { $('#say').textContent = t; };
addEventListener('beforeunload', e => { if (S.items?.some(i => i.dirty)) e.preventDefault(); });
let active = Date.now(); for (const ev of ['pointermove', 'keydown', 'pointerdown', 'wheel']) addEventListener(ev, () => { active = Date.now(); }, { passive: true });
setInterval(() => { if (S.view === 'work' && !document.hidden && Date.now() - active < 60000 && S.it && !S.feedback) S.it.seconds++; }, 1000);

/* ── marking words by click, drag or keyboard ─────────────────────────── */
const zoneOf = el => el?.closest?.('[data-zone]');
const zoneWords = z => z.dataset.zone === 'desc' ? S.words : S.it.art.words;
let drag = null;
function paint(z, a, b) {
  if (a > b) [a, b] = [b, a];
  $$('.tk', z).forEach(t => { const i = +t.dataset.i; t.classList.toggle('sel', i >= a && i <= b); });
  $$('.gp', z).forEach(t => { const i = +t.dataset.g; t.classList.toggle('sel', i > a && i <= b); });
}
document.addEventListener('pointerdown', e => {
  const z = zoneOf(e.target), t = e.target.closest?.('.tk'); if (!z || !t || e.button) return;
  const i = +t.dataset.i, old = S.sel?.zone === z.dataset.zone ? S.sel : null;
  if (old && e.shiftKey) drag = { z, a: old.a, b: i }; else if (old && (i === old.a - 1 || i === old.b + 1)) drag = { z, a: i < old.a ? old.b : old.a, b: i };
  else if (old && old.a === i && old.b === i) { drag = null; pick(z, null); return; } else drag = { z, a: i, b: i };
  paint(z, drag.a, drag.b);
});
document.addEventListener('pointermove', e => {
  if (!drag) return;
  const t = document.elementFromPoint(e.clientX, e.clientY)?.closest?.('.tk'); if (t && zoneOf(t) === drag.z) { drag.b = +t.dataset.i; paint(drag.z, drag.a, drag.b); }
});
document.addEventListener('pointerup', () => { if (drag) { const d = drag; drag = null; pick(d.z, [d.a, d.b]); } });
document.addEventListener('pointercancel', () => { if (drag) { const z = drag.z; drag = null; pick(z, null); } });
function pick(z, ab) {
  const zone = z.dataset.zone, W = zoneWords(z);
  if (!ab) S.sel = null; else { const [a, b] = toRange(W, ...ab); S.sel = { zone, a, b, s: W[a].s, e: W[b].e, text: S.it.art.T.slice(W[a].s, W[b].e) }; }
  if (zone === 'art' && S.sel) return Task.picked();
  draw(); if (z.dataset.zone === 'desc') $('[data-zone=desc]')?.focus({ preventScroll: true });
}

/* ── small pieces ─────────────────────────────────────────────────────── */
const opt = (id, on, inner, key, cls = '') => `<button type="button" class="opt ${cls}${on ? ' on' : ''}" data-do="${id}" aria-pressed="${!!on}">${key ? `<kbd>${key}</kbd>` : ''}${inner}</button>`;
const chip = (t, id, cls) => `<span class="chip ${cls}">${esc(t)}<button type="button" data-do="${id}" aria-label="Remove ${esc(t)}">×</button></span>`;
const rules = x => `<ul class="rules">${x.rules.map(r => `<li>${rich(r)}</li>`).join('')}</ul>`;
const hard = (id, L) => fold(id, 'Unusual cases', L.length ? `<dl class="hard">${L.map(([a, b]) => `<div><dt>“${esc(a)}”</dt><dd>${esc(b)}</dd></div>`).join('')}</dl>` : '');
const Open = new Set();                                         // what this person has unfolded; it stays open from place to place
const fold = (id, title, html) => html ? `<h3><button type="button" class="fold" data-do="fold:${id}" aria-expanded="${Open.has(id)}">${title}</button></h3>${Open.has(id) ? html : ''}` : '';
const more = () => !G.guide_url ? '' : `<p class="more"><a href="${G.guide_url}" target="_blank" rel="noreferrer noopener">Open the full guidelines</a></p>`;
function wordsHTML(art, a, b, cls = () => '') {           // the words of a stretch of the article; cls gives a word or gap its look
  const T = art.T ??= new Text(art.text), n = () => art.words.length; let p = a, h = '';
  for (const w of T.words(a, b)) {
    if (w.s > p || !n()) h += `<span class="gp${cls(p, w.s)}" data-g="${n()}">${esc(T.slice(p, w.s))}</span>`;
    h += `<span class="tk${cls(w.s, w.e)}" data-i="${n()}">${esc(w.t)}</span>`; art.words.push(w); p = w.e;
  }
  return h + esc(T.slice(p, b));
}

/* ── pages ────────────────────────────────────────────────────────────── */
const bar = (mid = '', right = '') => `<header class="bar"><button type="button" class="home" data-do="home">${S.view === 'home' ? esc(me.project) : '← Overview'}</button><div class="where">${mid}</div>${right}<span class="me">${esc(me.name || 'comparison')}</span></header>`;
const meter = (d, n) => `<div class="meter" role="progressbar" aria-valuenow="${d}" aria-valuemax="${n}" aria-label="${d} of ${n} done"><i style="width:${n ? 100 * d / n : 0}%"></i></div>`;

function homeHTML() {
  if (me.coordinator) return coordinatorHTML();
  const row = (kind, title, text, p, locked) => `<section class="job${locked ? ' locked' : ''}"><div><h2>${title}</h2><p>${text}</p>${meter(p.done, p.of)}<p class="soft">${p.done} of ${p.of} ${Task.unit}s done</p></div>
    <button type="button" class="${locked || p.done === p.of ? 'plain' : 'prime'}" data-do="open:${kind}" ${locked ? 'disabled' : ''}>${p.done === p.of ? 'Look at your answers' : p.done ? 'Go on' : 'Start'}</button></section>`;
  const fin = me.main.of && me.main.done === me.main.of;
  return bar() + `<main class="homep"><h1>${fin ? `All ${Task.unit}s are done. Thank you!` : Task.home.title}</h1>
    <p class="lead">${Task.home.lead}</p>
    ${row('practice', 'Practice', Task.home.practice, me.practice)}
    ${row('main', 'Annotation', me.closed ? 'The comparison has started, so your answers are closed. Thank you!' : me.unlocked ? 'The real task. Decide alone, and do not talk about the articles until everyone has finished.' : 'Opens when the practice is done.', me.main, !me.unlocked || me.closed)}
    <p class="soft">Every step is saved on this computer at once, so you can stop at any time. The form also records the working time per ${Task.unit}.</p></main>`;
}
function coordinatorHTML() {
  return bar() + `<main class="homep"><h1>Compare the answers</h1><p class="lead">${me.all_done ? 'Everyone has finished. Places with different answers need a final decision.' : 'This opens when everyone has finished, so that nobody sees another answer too early.'}</p>
    ${me.warnings.length ? `<ul class="bad">${me.warnings.map(w => `<li><span>${esc(w)}</span></li>`).join('')}</ul>` : ''}
    <table class="people"><thead><tr><th>Annotator</th><th>Practice</th><th>Annotation</th></tr></thead><tbody>${me.people.map(p => `<tr><th>${esc(p.name)}</th><td>${p.practice.done} of ${p.practice.of}${p.practice.done ? `<span class="soft">, ${Task.score(p.practice)}</span>` : ''}</td><td>${p.main.done} of ${p.main.of}${meter(p.main.done, p.main.of)}</td></tr>`).join('')}</tbody></table>
    <button type="button" class="prime" data-do="compare" ${me.all_done ? '' : 'disabled'}>Compare</button></main>`;
}
const arrow = d => { const i = S.items.indexOf(S.it) + d; return `<button type="button" class="arr" data-do="step:${d}" aria-label="${d < 0 ? 'Previous' : 'Next'} ${Task.unit}" ${S.items[i] ? '' : 'disabled'}>${d < 0 ? '‹' : '›'}</button>`; };
const barFor = it => {
  const A = S.arts, i = A.indexOf(it.art), k = it.art.refs.findIndex(r => r.key === it.key), n = S.items.length, d = S.items.filter(x => x.status === 'done').length;
  return bar(`<b>${S.kind === 'practice' ? 'Practice · ' : S.compare ? 'Final answer · ' : ''}Article ${i + 1} of ${A.length}</b>${S.compare ? '' : arrow(-1)}${Task.unit === 'place' ? `<span>place ${k + 1} of ${it.art.refs.length}</span>` : ''}${S.compare ? '' : arrow(1)}`, '<span id="save" role="status"></span>') + (S.compare ? '' : meter(d, n));
};
function workHTML() {
  const it = S.it, st = S.step;
  if (S.feedback) return Task.feedback();
  const q = Task.Q[st.k](it, st), all = Task.steps(it), at = all.findIndex(s => s.k === st.k && s.r === st.r);
  const nav = st.k === 'read' ? '' : `<ol class="steps">${all.map((s, i) => { const ok = Task.isDone(it, s), open = i <= at || all.slice(0, i).every(p => Task.isDone(it, p)); return `<li class="${i === at ? 'now' : ''}${ok ? ' ok' : ''}${s.path ? ' y' : ''}"><button type="button" data-do="goto:${s.k}:${s.r ?? ''}" ${open ? '' : 'disabled'} ${i === at ? 'aria-current="step"' : ''}>${s.name}</button></li>`; }).join('')}</ol>`;
  const first = st.k === 'read' || at === 0;
  return barFor(it) + `<main class="work${st.path ? ' path' : ''}${st.k === 'read' ? ' reading' : ''}">${Task.article(it, q, st)}
    <section class="task">${nav}${it.conflict ? '<div class="alert"><p>This was changed in another window. Load the newer answer; your last change here is not kept.</p><button type="button" class="plain" data-do="reload">Load it</button></div>' : ''}${Save.state === 'refused' ? '<div class="alert"><p>This change was not accepted. Please load the page again.</p></div>' : ''}
      ${Task.strip(it, q, st)}<h1 tabindex="-1">${q.h}</h1>${q.p ? `<p class="ask">${q.p}</p>` : ''}${q.b}
      ${q.foot ? `<footer class="go">${q.foot}</footer>` : `<footer class="go">${first ? '<span></span>' : '<button type="button" class="plain" data-do="back">Back</button>'}${q.warn ? `<span class="warn">${q.warn}</span>` : ''}<button type="button" class="prime" data-do="next" ${q.stop || (st.k !== 'check' && st.k !== 'read' && !q.free && !Task.isDone(it, st)) ? 'disabled' : ''}>${q.go || 'Continue'}</button></footer>`}</section>
    ${st.k === 'read' ? '' : `<aside class="help" aria-label="Guideline">${Task.help(it, st)}</aside>`}</main>`;
}
const diffTable = (D, a, b, many) => `<table class="diff"><thead><tr><th></th><th>${a}</th><th>${b}</th></tr></thead><tbody>${D.map(d => `<tr><th>${Task.fields[d.field]}${d.field === 'relation' ? ` ${d.relation + 1}` : many && d.relation != null ? `<span>relation ${d.relation + 1}</span>` : ''}</th><td>${esc(d.a) || '<i>empty</i>'}</td><td>${esc(d.b) || '<i>empty</i>'}</td></tr>`).join('')}</tbody></table>`;

/* ── drawing and moving ───────────────────────────────────────────────── */
let last = '';
function draw() {
  const app = $('#app'), here = S.view + '|' + (S.it?.key || '') + '|' + (S.step ? S.step.k + (S.step.r ?? '') : '') + '|' + !!S.feedback + '|' + (S.cmp || ''), same = here === last;
  const keep = same ? [$('.art'), $('.task'), $('.help')].map(e => e?.scrollTop) : null, artTop = $('.art')?.scrollTop, sameArt = S.view === 'work' && app.dataset.doc === S.it?.art.doc, f = same && document.activeElement?.dataset?.do;
  app.innerHTML = S.view === 'home' ? homeHTML() : S.view === 'compare' ? Task.compare() : workHTML();
  app.dataset.doc = S.view === 'work' || S.view === 'compare' ? S.it?.art.doc || '' : '';
  showSave(Save.state, Save.at); last = here;
  if (same) { [$('.art'), $('.task'), $('.help')].forEach((e, i) => { if (e && keep[i] != null) e.scrollTop = keep[i]; }); if (f) $(`[data-do="${CSS.escape(f)}"]`)?.focus({ preventScroll: true }); }
  else {
    if (sameArt && $('.art')) $('.art').scrollTop = artTop;
    const pane = $('.art'), cur = $('.art .cur');
    if (pane && cur) { const p = pane.getBoundingClientRect(), c = cur.getBoundingClientRect(); if (pane.scrollHeight > pane.clientHeight && (c.top < p.top + 60 || c.bottom > p.bottom - 40)) pane.scrollTop += c.top - p.top - p.height / 3; }
    if (innerWidth < 1000) scrollTo(0, 0);
    $('h1')?.focus({ preventScroll: true });
  }
  Task.drawn();
  if (S.view === 'work' && S.step.k === 'check' && !S.feedback && S.it.problems == null) runCheck(S.it);
}
async function runCheck(it) {
  try { it.problems = (await api('check/' + it.kind, { key: it.key, answer: it.ans })).problems; } catch { setTimeout(() => S.it === it && S.step.k === 'check' && it.problems == null && runCheck(it), 3000); return; }
  if (S.it === it && S.step.k === 'check') draw();
}
const clear = () => { S.sel = S.nameAt = S.open = S.draft = null; };   // what is marked or open right now
function go(st) { clear(); S.step = st; draw(); }
function goTo(k, r) { const all = Task.steps(S.it), st = all.find(s => s.k === k && (r === '' || r == null || s.r === +r)) || all.find(s => s.k === k) || all[0]; go(st); }
function openItem(it, fresh = true) {
  S.view = 'work'; S.it = it; S.feedback = null; clear();
  it.art.T ??= new Text(it.art.text);
  const unread = Task.reads && !S.compare && !S.read.has(it.art.doc) && it.art.refs.every(r => !r.saved);
  const all = Task.steps(it);
  S.step = unread ? { k: 'read' } : it.status === 'done' ? all.at(-1) : all.find(s => !Task.isDone(it, s)) || all.at(-1);
  if (fresh) draw();
}
async function openSet(kind) {
  const d = await api('set/' + kind); S.kind = kind; S.compare = false; S.arts = d.articles; S.read = new Set();
  S.items = d.articles.flatMap(a => a.refs.map(r => makeItem(a, r, kind)));
  for (const it of S.items) {                             // an answer this browser could not hand over last time
    let k; try { k = JSON.parse(localStorage.getItem(stashKey(it))); } catch { k = null; }
    if (!k) continue;
    if (k.base === it.n) { Object.assign(it, { ans: { ...Task.empty(), ...k.answer }, note: k.note || '', flag: !!k.flag, seconds: k.seconds || it.seconds, dirty: true, status: 'draft' }); push(it, 'draft').catch(() => {}); }
    else localStorage.removeItem(stashKey(it));
  }
  S.review = S.items.every(i => i.status === 'done');
  openItem(S.items.find(i => i.status !== 'done') || S.items[0]);
}
async function home() {
  if (S.it?.dirty) push(S.it, 'draft').catch(() => {});
  await Save.chain;
  if (S.items?.some(i => i.dirty)) { showSave('offline'); return; }
  me = await api('me'); S = { view: 'home' }; draw();
}
function nextItem() {
  const i = S.items.indexOf(S.it), n = [...S.items.slice(i + 1), ...S.items.slice(0, i)].find(x => x.status !== 'done');
  if (n) openItem(n); else if (S.review && S.items[i + 1]) openItem(S.items[i + 1]); else home();
}
async function forward() {
  const it = S.it, st = S.step;
  if (S.feedback) return nextItem();
  if (st.k === 'read') { S.read.add(it.art.doc); return go(Task.steps(it)[0]); }
  if (st.k === 'check') {
    if ($('[data-do=next]')?.disabled) return;
    if (it.status === 'done' && !it.dirty) { if (S.compare) return showCompare(it.key); return nextItem(); }
    try {
      const r = await push(it, 'done'); if (!r) return;
      if (S.compare) return showCompare(it.key);
      if (r.solution) { S.feedback = r; draw(); } else nextItem();
    } catch (e) { if (!e.offline && e.status !== 409) { it.problems = null; draw(); } }
    return;
  }
  Task.leave?.(it, st);
  if (!Task.isDone(it, st)) return;
  const all = Task.steps(it), at = all.findIndex(s => s.k === st.k && s.r === st.r); go(all[at + 1]);
}
function backward() { const it = S.it, all = Task.steps(it), at = all.findIndex(s => s.k === S.step.k && s.r === S.step.r); if (S.step.k !== 'read' && at > 0) go(all[at - 1]); }
async function showCompare(key) {
  const d = await api('compare'); S = { view: 'compare', arts: d.articles, cmp: key || null, step: null, items: [], read: new Set() };
  if (!key) S.cmp = d.articles.flatMap(a => a.refs).find(Task.undecided)?.key || null;
  draw();
}

/* ── what the buttons do ──────────────────────────────────────────────── */
const Do = {
  home, open: k => openSet(k), step: d => { const n = S.items[S.items.indexOf(S.it) + +d]; if (n) openItem(n); }, next: forward, back: backward, onward: nextItem, goto: (k, r) => goTo(k, r),
  again() { S.feedback = null; go(Task.steps(S.it).at(-1)); }, async reload() { const { key } = S.it; S.it.dirty = false; localStorage.removeItem(stashKey(S.it)); Save.state = 'idle'; if (S.compare) return showCompare(key); await openSet(S.kind); openItem(S.items.find(i => i.key === key)); },
  fold(id) { Open.has(id) ? Open.delete(id) : Open.add(id); draw(); },
  compare: () => showCompare(), cmp: k => { clear(); S.cmp = k; draw(); }
};
document.addEventListener('click', e => {
  if (Task.clicked(e)) return;
  const b = e.target.closest?.('[data-do]'); if (!b || b.disabled) return;
  const i = b.dataset.do.indexOf(':'), k = i < 0 ? b.dataset.do : b.dataset.do.slice(0, i), rest = i < 0 ? '' : b.dataset.do.slice(i + 1);
  Promise.resolve(Do[k](...(['cmp', 'take', 'edit'].includes(k) ? [rest] : rest.split(':')))).catch(err => { if (err instanceof Error) return broken(); showSave(err?.offline ? 'offline' : 'refused'); say(err?.error || ''); });
});
document.addEventListener('input', e => {
  const k = e.target.dataset?.in, it = S.it; if (!k) return;
  if (k === 'note') { const was = !!it.note.trim(); it.note = e.target.value; const P = it.problems; touch(it); it.problems = P; if (was !== !!it.note.trim() && P?.length) $('[data-do=next]').disabled = !Task.mayStayOpen(it); }
  if (k === 'flag') { const P = it.problems; it.flag = e.target.checked; touch(it); it.problems = P; }
  Task.input?.(k, e.target);
});
document.addEventListener('keydown', e => {
  if ((S.view !== 'work' && !S.free) || e.metaKey || e.ctrlKey || e.altKey || /TEXTAREA/.test(e.target.tagName)) return;
  const press = id => { const b = $(`.task [data-do="${id}"]`); if (b && !b.disabled) { e.preventDefault(); b.click(); return true; } };
  if (Task.key?.(e, press)) return;
  if (e.key === 'Escape' && (S.sel || S.open)) { clear(); draw(); return; }
  if (/^[1-8]$/.test(e.key) && e.target.type !== 'checkbox') { const b = $$('.task .opt, .task .fld').find(x => $('kbd', x)?.textContent === e.key); if (b) { e.preventDefault(); b.click(); } return; }
  if (e.key === 'Enter' && !e.target.closest?.('button,a,input')) press(S.feedback ? 'onward' : 'next');
});

const broken = () => { if (!$('#oops')) document.body.insertAdjacentHTML('afterbegin', '<div id="oops" role="alert"><p>The form has a fault here. Everything saved is safe. Please load the page again, and tell the coordinator if it happens twice.</p><button type="button">Load again</button></div>'); $('#oops button').onclick = () => { S.items?.forEach(i => { i.dirty = false; }); location.reload(); }; };
addEventListener('error', broken); addEventListener('unhandledrejection', broken);

(async () => {
  try {
    me = await api('me'); G = me.guide;
    await new Promise((ok, no) => { const s = document.createElement('script'); s.src = `/static/annotate_${me.task || 'roles'}.js?v=${me.form}`; s.onload = ok; s.onerror = no; document.head.append(s); });
    Object.assign(Do, Task.Do); document.title = `${me.name || 'Comparison'} · ${me.project}`; draw();
  } catch { $('#app').innerHTML = '<main class="nolink"><h1>The form is not running</h1><p>Start it again in the terminal, then load this page.</p></main>'; }
})();
