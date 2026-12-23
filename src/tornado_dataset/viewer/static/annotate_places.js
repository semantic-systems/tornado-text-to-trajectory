/* Marking the places of an article (guidelines v1.0): first every name, then every location description. One answer per
   article, {marks: [{start, end, text, level, usage, category, adjectival}], passed: [steps]}. Nothing is suggested. */
'use strict';
const LEVEL = { names: 'toponym', descriptions: 'description' }, STEP = { toponym: 'names', description: 'descriptions' };
const STEPS = [{ k: 'names', name: 'Names' }, { k: 'descriptions', name: 'Descriptions' }, { k: 'check', name: 'Check' }];
const KINDS = ['admin_unit', 'traffic_way', 'natural_feature', 'poi', 'address', 'postal_code', 'highway_exit', 'other'];   // the order on the screen
const STANDS = { place: ['literal', false], other: ['associative', false], people: ['associative', true] };
const stands = m => m.usage === 'literal' ? 'place' : m.adjectival ? 'people' : 'other';
const hits = (a, b) => a.start < b.end && b.start < a.end, within = (a, b) => a.start >= b.start && a.end <= b.end;
const inOrder = L => [...L].sort((a, b) => a.start - b.start || b.end - a.end);
const marks = () => S.free || S.it.ans.marks;                    // S.free: marks for a final decision, not saved yet
const ofLevel = (level, L = marks()) => L.filter(m => m.level === level);
const count = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;
const label = m => m.level === 'description' ? 'description' : G.kinds[m.category].name + (m.usage === 'literal' ? '' : `, ${G.stands[stands(m)].name.toLowerCase()}`);
const ex = s => esc(s).replace(/\{/g, '<span class="ds">').replace(/\[/g, '<span class="nm">').replace(/[\]}]/g, '</span>');
const exs = (L, cls = '') => `<dl class="exs ${cls}">${L.map(([a, b]) => `<div><dt>${ex(a)}</dt><dd>${esc(b)}</dd></div>`).join('')}</dl>`;

/* ── the article with its marks ───────────────────────────────────────── */
function paperHTML(art, L, { arm = false, show = '', at = null, call = '' } = {}) {
  const N = ofLevel('toponym', L), D = ofLevel('description', L), inn = (a, b, M) => M.some(m => a >= m.start && b <= m.end);
  art.words = [];
  const T = art.T ??= new Text(art.text), body = wordsHTML(art, 0, T.c.length, (a, b) => (inn(a, b, N) ? ' nm' : '') + (inn(a, b, D) ? ' ds' : '') + (at && a >= at.start && b <= at.end ? ' cur' : ''));
  return `<section class="art${arm ? ' arm' : ''}" aria-label="Article"><div class="paper">${call ? `<p class="call">${call}</p>` : ''}<h2>${esc(art.title)}</h2>${art.date ? `<p class="date">${esc(art.date)}</p>` : ''}<div class="body ${show}"${arm ? ' data-zone="art"' : ''}>${body}</div></div></section>`;
}
function intoView() { const pane = $('.art'), el = $('.art .cur, .art .tk.sel'); if (!pane || !el) return; const p = pane.getBoundingClientRect(), c = el.getBoundingClientRect(); if (c.top < p.top + 60 || c.bottom > p.bottom - 60) pane.scrollTop += c.top - p.top - p.height / 3; }

/* ── marking, opening and changing a mark ─────────────────────────────── */
const wordsAt = ({ start, end }) => { const W = S.it.art.words, a = W.findIndex(w => w.e > start), b = W.findLastIndex(w => w.s < end); return [a, b]; };
function select(at) { const [a, b] = wordsAt(at); S.sel = { zone: 'art', a, b, s: at.start, e: at.end, text: S.it.art.T.slice(at.start, at.end) }; }
function open(m) { clear(); S.open = m; select(m); }
function begin(at) {                                             // a new selection; the kind is known if this person has marked the same name before
  const level = LEVEL[S.step.k], same = ofLevel('toponym').find(m => m.text.toLowerCase() === S.sel.text.toLowerCase()), old = ofLevel(level).filter(m => hits(m, at));
  S.open = null; S.draft = { at, category: level === 'toponym' ? same?.category || (old.length === 1 ? old[0].category : null) : null, before: !!same };
}
const letters = i => /[\p{L}\p{N}]/u.test(S.it.art.words[i].t), OPENS = { '”': '“', ')': '(', ']': '[', '"': '"' };
function picked() {                                              // quotes, brackets and commas at the edges are never part of a place; a full stop can be ("Penna.")
  let { a, b } = S.sel; const W = S.it.art.words, closes = () => W.slice(a, b).some(w => w.t === OPENS[W[b].t]);
  while (a < b && !letters(a)) a++; while (b > a && !letters(b) && W[b].t !== '.' && !closes()) b--;
  if (a === b && !letters(a)) { if (S.open) return open(S.open), draw(); clear(); return draw(); }
  if (a !== S.sel.a || b !== S.sel.b) select({ start: W[a].s, end: W[b].e });
  const level = LEVEL[S.step.k], at = { start: S.sel.s, end: S.sel.e }, old = ofLevel(level).find(m => hits(m, at)), known = old && (S.sel.a === S.sel.b || (old.start === at.start && old.end === at.end));
  if (S.open && hits(S.open, at)) {                              // other words for the open mark
    const m = S.open, L = marks(); for (const x of ofLevel(level).filter(x => x !== m && hits(x, at))) L.splice(L.indexOf(x), 1);
    Object.assign(m, at, { text: S.sel.text }); return changed();
  }
  if (S.draft && hits(S.draft.at, at)) S.draft.at = at; else if (known) open(old); else begin(at);
  draw();
}
function changed() { if (S.free) draw(); else { touch(S.it); draw(); } }
function place(more) {
  const L = marks(), level = LEVEL[S.step.k], m = { start: S.sel.s, end: S.sel.e, text: S.sel.text, level, usage: null, category: null, adjectival: false, ...more };
  const keep = L.filter(x => x.level !== level || !hits(x, m)); L.length = 0; L.push(...inOrder([...keep, m]));
  clear(); say(`${m.text}: ${label(m)}`); S.fresh = m; if (!S.free) touch(S.it); onward();
}
function onward() {                                              // the next place the last check asked about, if any
  if (!S.todo) return draw();
  const at = S.todo.at.shift(); if (!at) { S.todo = null; return go(STEPS[2]); }
  clear(); S.step = STEPS.find(s => s.k === S.todo.step); if (!S.it.art.words) draw();
  const p = { start: at[0], end: at[1] }, m = ofLevel(LEVEL[S.step.k]).find(x => x.start === p.start && x.end === p.end);
  if (m) open(m); else { select(p); begin(p); }
  draw(); intoView();
}

/* ── the questions ────────────────────────────────────────────────────── */
const kinds = (v, tight) => `<div class="kinds${tight ? ' tight' : ''}">${KINDS.map((k, i) => opt('kind:' + k, v === k, `<span class="txt"><strong>${G.kinds[k].name}</strong><span>${G.kinds[k].is}</span></span>`, i + 1)).join('')}</div>`;
const meanings = (v, tight) => `<div class="stack${tight ? ' tight' : ''}">${Object.keys(STANDS).map((k, i) => opt('stands:' + k, v === k, `<span class="txt"><strong>${G.stands[k].name}</strong><span>${G.stands[k].is}</span></span>`, tight ? '' : i + 1)).join('')}</div>`;
const list = L => L.length ? `<ol class="marks">${L.map(m => `<li${m === S.fresh ? ' class="fresh"' : ''}><button type="button" data-do="openmark:${m.start}:${m.end}"><b>${esc(m.text)}</b>${m.level === 'toponym' ? `<span>${esc(label(m))}</span>` : ''}</button></li>`).join('')}</ol>` : '<p class="none">Nothing is marked yet.</p>';
const cancel = () => `<button type="button" class="plain" data-do="skip">${S.todo ? 'Leave it unmarked' : 'Cancel'}</button>`;
const replaces = level => { const at = { start: S.sel.s, end: S.sel.e }, L = ofLevel(level).filter(m => hits(m, at) && !(m.start === at.start && m.end === at.end)); return L.length ? `<p class="soft">This replaces ${L.map(m => `“${esc(m.text)}”`).join(' and ')}.</p>` : ''; };
const FIXED = /^(front|top|between|back|line|least|most|and|or)$/i;   // "in front of", "at least 3 miles": the first word belongs to the phrase
function edge() {                                                // a description starts at its “the”; “at”, “in” and “on” before it stay outside
  if (!S.sel) return ''; const W = S.it.art.words, { a, b } = S.sel, t = i => W[i]?.t || '';
  return (a < b && /^(at|in|on)$/i.test(t(a)) && !FIXED.test(t(a + 1)) ? `<button type="button" class="hint" data-do="trim:a">Leave out “${esc(t(a))}”</button><p class="soft">If the rest only says what is there, like “the airport”, it is no description.</p>` : '')
    + (/^the$/i.test(t(a - 1)) ? `<button type="button" class="hint" data-do="trim:the">Take in “${esc(t(a - 1))}”</button>` : '');
}
function trim(text) {                                            // “the” and “’s” are words of their own, so one click takes them off
  const the = /^(the|an?)\s+(?=\S)/i.exec(text), s = /['’]s$/.exec(text);
  return (the ? `<button type="button" class="hint" data-do="trim:a">Leave out “${esc(the[1])}”</button>` : '') + (s ? `<button type="button" class="hint" data-do="trim:b">Leave out “${esc(s[0])}”</button>` : '');
}
const opened = '<button type="button" class="plain" data-do="remove">Remove the mark</button><button type="button" class="prime" data-do="done">Done</button>';
const Q = {
  names() {
    const m = S.open, s = S.sel, d = S.draft;
    if (m) return { h: `<q>${esc(m.text)}</q>`, p: 'To change its words, mark the right words in the article.', arm: true, foot: opened,
      b: `<div class="trims">${trim(m.text)}</div><h3 class="sub3">Kind</h3>${kinds(m.category, true)}<h3 class="sub3">Here it stands for</h3>${meanings(stands(m), true)}` };
    if (s && !d.category) return { h: `What is <q>${esc(s.text)}</q>?`, arm: true, foot: cancel() + '<span></span>', b: `<div class="trims">${trim(s.text)}</div>${kinds(null)}${replaces('toponym')}` };
    if (s) return { h: `What does <q>${esc(s.text)}</q> stand for here?`, arm: true, foot: cancel() + '<span></span>',
      p: `Kind: ${G.kinds[d.category].name}${d.before ? ', as before' : ''} <button type="button" class="chg in" data-do="kind:">Change</button>`, b: `<div class="trims">${trim(s.text)}</div>${meanings(null)}${replaces('toponym')}` };
    const L = ofLevel('toponym');
    return { h: 'Mark every place name', p: `Read the article from the top. Click a name, or drag over several words.`, arm: true, free: true, go: L.length ? 'All names are marked' : 'There is no name',
      b: `<h3 class="sub3">${L.length ? count(L.length, 'name') + ' so far' : 'Names'}</h3>${list(L)}` };
  },
  descriptions() {
    const m = S.open, s = S.sel, at = m || (s && { start: s.s, end: s.e });
    if (at) {
      const N = ofLevel('toponym', S.free ? S.agreed : marks()), inside = N.filter(n => within(n, at)), cutN = N.filter(n => hits(n, at) && !within(n, at)), only = N.some(n => within(at, n));
      const b = `<p class="big"><span>${esc(m ? m.text : s.text)}</span></p><div class="trims">${edge()}</div><p class="soft">${inside.length ? `${inside.length === 1 ? 'Name' : 'Names'} in it: ${inside.map(n => esc(n.text)).join(', ')}.` : 'No marked name in it.'}${S.free ? '' : ' Is one missing? Mark it under “Names”.'}</p>`
        + (cutN.length ? `<p class="stopper">It cuts the name “${esc(cutN[0].text)}”. Mark the whole name, too.</p>` : only ? '<p class="stopper">This is only a name. The words that say where belong to it, too.</p>' : m ? '' : replaces('description'));
      return m ? { h: 'A location description', p: 'To change its words, mark the right words in the article.', arm: true, b, foot: opened }
        : { h: 'Is this the whole phrase?', p: 'If not, mark it again, or click the next word to add it.', arm: true, b, foot: cancel() + `<button type="button" class="prime" data-do="place" ${cutN.length || only ? 'disabled' : ''}>Mark it</button>` };
    }
    const L = ofLevel('description');
    return { h: 'Mark every location description', p: 'Look at the words around each name, and at places without a name. Drag over the whole phrase.', arm: true, free: true, go: L.length ? 'All descriptions are marked' : 'There is no description',
      b: `<h3 class="sub3">${L.length ? count(L.length, 'description') + ' so far' : 'Descriptions'}</h3>${list(L)}` };
  },
  check(it) {
    const P = it.problems, bad = P?.filter(p => !p.look), look = P?.filter(p => p.look), row = p => `<li><span>${esc(p.text)}</span>${p.at.length ? `<button type="button" data-do="show:${P.indexOf(p)}">Show</button>` : ''}</li>`;
    return { h: 'Look it over, then save', p: `${count(ofLevel('toponym').length, 'name')} and ${count(ofLevel('description').length, 'description')} are marked.`,
      b: (P == null ? '<p class="soft">Checking …</p>' : (bad.length ? `<h3 class="sub3">To change before saving</h3><ul class="bad">${bad.map(row).join('')}</ul>` : '')
          + (look.length ? `<h3 class="sub3">Worth a second look</h3><ul class="look">${look.map(row).join('')}</ul>` : '') + (P.length ? '' : '<p class="good">The automatic checks found nothing.</p>'))
        + `<div class="note"><label for="note">Note (optional)</label><textarea id="note" data-in="note" rows="2" placeholder="Anything unclear in this article">${esc(it.note)}</textarea><label class="box"><input type="checkbox" data-in="flag" ${it.flag ? 'checked' : ''}><span>This text should not be in the set, for example broken or not about a tornado</span></label></div>`,
      go: it.status === 'done' ? 'Next article' : 'Save and go on', stop: P == null || bad.length };
  }
};

/* ── the guideline beside the question ────────────────────────────────── */
const confuse = x => x.confuse ? `<h3>Easy to confuse</h3>${exs(x.confuse)}` : '';
const Help = {
  names: x => rules(x) + confuse(x) + fold('names', 'More examples', exs(x.examples)),
  kind: x => rules(x) + exs(x.examples),
  stands: x => rules(x) + x.groups.map(([k, L]) => `<h3>${G.stands[k].name}</h3>${exs(L)}`).join(''),
  descriptions: x => rules(x) + confuse(x) + fold('descriptions', 'More examples', exs(x.examples)),
  check: x => rules(x)
};
function helpHTML(st) { const k = st.k === 'names' && (S.open || S.sel) ? (S.sel && S.draft?.category ? 'stands' : 'kind') : st.k, x = G.steps[k]; return `<h2>${x.title}</h2>${Help[k](x)}${more()}`; }

/* ── after a practice article ─────────────────────────────────────────── */
const HOW = { found: 'Marked or not', words: 'Which words', kind: 'Kind', stands: 'Stands for' };
const said = (L, how) => !L.length ? '<i>not marked</i>' : L.map(m => how.includes('kind') || how.includes('stands')
  ? esc([how.includes('kind') && G.kinds[m.category].name, how.includes('stands') && G.stands[stands(m)].name].filter(Boolean).join(', '))
  : `<b>${esc(m.text)}</b>${how.includes('found') && m.level === 'toponym' ? ` <span>${esc(label(m))}</span>` : ''}`).join('<br>');
function feedbackHTML() {
  const it = S.it, D = S.feedback.differences, mine = S.side === 'you', at = S.at && D[S.at.i];
  const tab = (k, t) => `<button type="button" data-do="side:${k}" aria-pressed="${(k === 'you') === mine}" class="${(k === 'you') === mine ? 'on' : ''}">${t}</button>`;
  return barFor(it) + `<main class="work places">${paperHTML(it.art, mine ? it.ans.marks : S.feedback.solution.marks, { show: 'm-check', at, call: `<span class="tabs">${tab('guide', 'The guide’s marks')}${tab('you', 'Your marks')}</span>` })}
    <section class="task"><h1 tabindex="-1">${D.length ? `${D.length === 1 ? 'One place differs' : `${D.length} places differ`} from the guide` : 'Same as the guide'}</h1>
    ${D.length ? `<ol class="diffs">${D.map((d, i) => `<li class="${S.at?.i === i ? 'on' : ''}"><h2><button type="button" data-do="at:${i}">${esc(S.it.art.T.slice(d.start, d.end))}</button></h2><dl><div><dt>You</dt><dd>${said(d.marks.you, d.how)}</dd></div><div><dt>Guide</dt><dd>${said(d.marks.guide, d.how)}</dd></div></dl>${d.why ? `<p>${esc(d.why)}</p>` : ''}</li>`).join('')}</ol>` : '<p class="why">Every name and every description is marked like in the guide.</p>'}
    <footer class="go">${D.length ? '<button type="button" class="plain" data-do="again">Change my answer</button>' : '<span></span>'}<button type="button" class="prime" data-do="onward">${S.items.every(i => i.status === 'done') ? 'Finish the practice' : 'Next article'}</button></footer></section>
    <aside class="help"><h2>Good to know</h2><ul class="rules"><li>The practice does not count. It shows how the guide decides.</li><li>If you find the guide’s answer wrong or unclear, write it down for the discussion.</li></ul></aside></main>`;
}

/* ── comparison ───────────────────────────────────────────────────────── */
function compareHTML() {
  const all = S.arts.flatMap(a => a.refs.map(r => ({ a, r }))), openS = all.filter(x => !x.r.agreed), cur = S.cmp && all.find(x => x.r.key === S.cmp), done = openS.filter(x => !Task.undecided(x.r)).length, tally = {};
  openS.forEach(({ r }) => new Set(Object.values(r.differences).flat()).forEach(f => { tally[f] = (tally[f] || 0) + 1; }));
  const phrase = (a, r) => { a.T ??= new Text(a.text); return a.T.slice(r.start, r.end); };
  const side = `<nav class="cmpl"><p class="soft">${all.length - openS.length} of ${count(all.length, 'place')} are marked the same. ${done} of ${openS.length} others are decided.</p>
    ${S.arts.filter(a => a.refs.some(r => !r.agreed) || a.notes.length).map(a => `<h3>${esc(a.title || a.doc)}</h3>${a.notes.map(n => `<p class="soft">${esc(n.name)}: ${n.flag ? 'should not be in the set. ' : ''}${esc(n.note)}</p>`).join('')}${a.refs.filter(r => !r.agreed).map(r => `<button type="button" data-do="cmp:${esc(r.key)}" class="${r.key === S.cmp ? 'on' : ''}"><span>${esc(phrase(a, r))}</span><small>${Task.undecided(r) ? [...new Set(Object.values(r.differences).flat())].map(f => HOW[f]).join(', ') : 'decided'}</small></button>`).join('')}`).join('')}
    ${openS.length ? `<h3>Where they differ</h3><dl class="hard typ">${Object.entries(tally).sort((x, y) => y[1] - x[1]).map(([f, n]) => `<div><dt>${HOW[f]}</dt><dd>${n}</dd></div>`).join('')}</dl>` : ''}</nav>`;
  if (!cur) return bar('<b>Compare the marks</b>') + `<main class="cmp">${side}<section class="task"><h1>${openS.length ? done === openS.length ? 'Everything is decided' : 'Choose a place on the left' : 'All marks are the same'}</h1></section></main>`;
  const { a, r } = cur, it = S.it = makeItem(a, { key: r.key, saved: null }, 'resolved'), set = x => x.resolved?.status === 'done' ? x.resolved.answer.marks : x.agreed ? x.marks[x.names[0]] : [];
  it.n = r.resolved?.n || 0; S.agreed = a.refs.filter(x => x !== r).flatMap(set); S.step = STEPS.find(s => s.k === STEP[r.level]);
  const one = L => L.length ? L.map(m => `<p class="big small ${m.level === 'toponym' ? 'n' : ''}"><span>${esc(m.text)}</span></p>${m.level === 'toponym' ? `<p>${esc(G.kinds[m.category].name)}, ${esc(G.stands[stands(m)].name.toLowerCase())}</p>` : ''}`).join('') : '<p class="none">not marked</p>';
  const decided = !Task.undecided(r);
  let right;
  if (S.free) {
    const q = Q[S.step.k](it), idle = !S.sel && !S.open;
    right = idle ? `<h1 tabindex="-1">Mark the right words</h1><p class="ask">Click or drag in the article.</p>${list(S.free)}<footer class="go"><button type="button" class="plain" data-do="nofree">Back</button><button type="button" class="prime" data-do="final" ${S.free.length ? '' : 'disabled'}>Save as the final answer</button></footer>`
      : `<h1 tabindex="-1">${q.h}</h1>${q.p ? `<p class="ask">${q.p}</p>` : ''}${q.b}<footer class="go">${q.foot}</footer>`;
  } else right = `<h1 tabindex="-1">${decided ? `Decided${r.resolved.origin ? `: ${esc(r.resolved.origin)}` : ''}` : r.level === 'toponym' ? 'Which name is right?' : 'Which description is right?'}</h1>
    <div class="sides">${r.names.map(n => `<div><h3>${esc(n)}</h3>${one(r.marks[n])}<div class="acts"><button type="button" class="prime" data-do="take:${esc(n)}">${r.marks[n].length ? 'Take this' : 'Right, nothing here'}</button></div></div>`).join('')}</div>
    <div class="acts more2">${r.names.every(n => r.marks[n].length) ? '<button type="button" class="plain" data-do="nothing">Nothing to mark here</button>' : ''}<button type="button" class="plain" data-do="differently">Mark it differently</button></div>${decided ? `<h3 class="solh">Final</h3>${one(r.resolved.answer.marks)}` : ''}`;
  return bar('<b>Compare the marks</b>', '<span id="save" role="status"></span>') + `<main class="cmp three">${side}${paperHTML(a, [...S.agreed, ...(S.free || [])], { arm: !!S.free, show: 'm-check', at: S.free ? null : r, call: S.free ? 'Mark the words here' : '' })}<section class="task">${S.error ? `<div class="alert"><p>${esc(S.error)}</p></div>` : ''}${right}</section></main>`;
}
async function decide(L, origin, free = null) {
  const it = S.it; Object.assign(it, { ans: { marks: L }, origin });
  try { await push(it, 'done'); } catch (e) { if (e.offline) return; S.error = e.error; S.free = free; it.dirty = false; draw(); return; }
  showCompare();
}

/* ── the task ─────────────────────────────────────────────────────────── */
Task = {
  unit: 'article', reads: false, Q, picked, feedback: feedbackHTML, compare: compareHTML,
  home: { title: 'Mark the places in the news', lead: 'Read each article and mark every place in it: first the names, then the phrases that say where something is. The matching guideline stands beside every question.',
    practice: 'Three short made-up articles. After each one you see the guide’s marks and the reasons.' },
  score: p => `${p.same} of ${p.marks} marks like the guide at the first try${p.extra ? `, ${p.extra} too many` : ''}`,
  empty: () => ({ marks: [], passed: [] }), start: it => it, steps: () => STEPS,
  isDone: (it, st) => st.k === 'check' ? it.status === 'done' : it.ans.passed.includes(st.k),
  mayStayOpen: () => true,
  undecided: r => !r.agreed && r.resolved?.status !== 'done',
  leave(it, st) { if (!it.ans.passed.includes(st.k)) { it.ans.passed.push(st.k); touch(it); } S.top = true; S.fresh = null; S.todo = null; },
  article: (it, q, st) => paperHTML(it.art, it.ans.marks, { arm: q.arm, show: 'm-' + st.k, at: S.open, call: q.arm ? (st.k === 'names' ? 'Mark the names here' : 'Mark the descriptions here') : '' }),
  strip: () => '', help: (it, st) => helpHTML(st),
  drawn() {
    $('.work')?.classList.add('places');
    const z = $('[data-zone=art]'); if (z && S.sel?.zone === 'art') paint(z, S.sel.a, S.sel.b);
    if (S.top && $('.art')) { $('.art').scrollTop = 0; S.top = false; }
    $('.marks .fresh')?.scrollIntoView({ block: 'nearest' });
  },
  clicked(e) {                                                   // on the last step, a click on a mark opens it
    const t = S.view === 'work' && S.step.k === 'check' && !S.feedback && e.target.closest?.('.art .nm, .art .ds'); if (!t) return false;
    const w = S.it.art.words[+(t.dataset.i ?? t.dataset.g)], m = inOrder(marks()).reverse().find(x => w.s >= x.start && w.e <= x.end); if (!m) return false;
    S.step = STEPS.find(s => s.k === STEP[m.level]); open(m); draw(); return true;
  },
  key(e, press) {
    if (e.key === 'Escape' && S.todo) { S.todo.at.length ? onward() : Do.skip(); return true; }
    if (e.key !== 'Enter' || e.target.closest?.('button,a,input') || !(S.sel || S.open)) return false;
    press(S.open ? 'done' : 'place'); return true;
  },
  Do: {
    kind(k) { if (S.open) { S.open.category = k; return changed(); } S.draft.category = k || null; S.draft.before = false; draw(); },
    stands(k) { const [usage, adjectival] = STANDS[k]; if (S.open) { Object.assign(S.open, { usage, adjectival }); return changed(); } place({ category: S.draft.category, usage, adjectival }); },
    place: () => place(), skip() { clear(); onward(); }, done() { clear(); onward(); },
    remove() { const L = marks(); L.splice(L.indexOf(S.open), 1); clear(); if (!S.free) touch(S.it); onward(); },
    trim(side) { const W = S.it.art.words, { a, b } = S.sel, [x, y] = { a: [a + 1, b], b: [a, b - 1], the: [a - 1, b] }[side]; S.sel = { zone: 'art', a: x, b: y, s: W[x].s, e: W[y].e, text: S.it.art.T.slice(W[x].s, W[y].e) }; picked(); },
    openmark(a, b) { open(ofLevel(LEVEL[S.step.k]).find(m => m.start === +a && m.end === +b)); draw(); intoView(); },
    show(i) { const p = S.it.problems[+i]; S.todo = { step: p.step, at: p.at.map(x => [...x]) }; onward(); },
    goto(k, r) { S.todo = null; goTo(k, r); },
    side(k) { S.side = k; draw(); }, at(i) { S.at = { i: +i }; draw(); intoView(); },
    again() { S.feedback = null; S.at = S.side = null; go(STEPS[2]); }, onward() { S.at = S.side = null; nextItem(); },
    take(n) { const r = S.arts.flatMap(a => a.refs).find(x => x.key === S.cmp); return decide(r.marks[n], n); }, nothing: () => decide([], 'nothing to mark'),
    differently() { S.free = []; S.error = null; clear(); draw(); }, nofree() { S.free = null; clear(); draw(); },
    final() { const L = S.free; S.error = null; return decide(L, 'marked again', L); }
  }
};
