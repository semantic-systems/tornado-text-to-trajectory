/* The questions about the roles of a place (schema v3): one place, one question at a time. */
'use strict';
const FIELDS = ['indicator', 'qualifiers', 'distance', 'direction', 'part', 'landmarks'];
const LABEL = { indicator: 'indicator', qualifiers: 'qualifier', distance: 'distance', direction: 'direction', part: 'part', landmarks: 'landmark' };
const MANY = new Set(['qualifiers', 'landmarks']);
const CLASSES = ['BETWEEN', 'OFFSET_ALONG', 'OFFSET', 'NEAR', 'ALONG', 'IN', 'OTHER'];
const ROLES = ['start', 'on_path', 'end', 'start_and_end'];
const COMPASS = /\b(?:(?:[Nn]orth|[Ss]outh|[Ee]ast|[Ww]est)(?:[- ]?(?:north|south|east|west))*|[NSEW]|[NS][EW]|[NS]{2}[EW]|[EW][NS][EW]|(?:[Uu]p|[Dd]own)(?:stream|river))\b/;

/* ── one place ────────────────────────────────────────────────────────── */
const newRel = () => ({ indicator: null, qualifiers: [], distance: null, direction: null, part: null, landmarks: [], junction: null, class: null, ambiguous: false });
const empty = () => ({ relations: [], combine: null, path_trigger: null, path_role: null });
const needsName = x => !x.text || x.other || !/[\p{Lu}\d]/u.test(x.text);
const named = x => !needsName(x) || !!x.refers_to || x.unnamed === true;
const asksJunction = r => r.landmarks.length > 1 && r.class && r.class !== 'BETWEEN';

function steps(it) {
  const a = it.ans, out = [];
  if (it.desc) {
    out.push({ k: 'count', name: 'Relations' });
    const many = a.relations.length > 1;
    a.relations.forEach((r, i) => {
      out.push({ k: 'words', r: i, name: many ? `Words ${i + 1}` : 'Words' });
      if (r.landmarks.some(needsName)) out.push({ k: 'names', r: i, name: many ? `Name ${i + 1}` : 'Name' });
      out.push({ k: 'class', r: i, name: many ? `Class ${i + 1}` : 'Class' });
    });
    if (many) out.push({ k: 'combine', name: 'Together' });
  }
  out.push({ k: 'trigger', path: true, name: 'Tornado here?' });
  if (a.path_trigger) out.push({ k: 'role', path: true, name: 'Role' });
  out.push({ k: 'check', name: 'Check' });
  return out;
}
function isDone(it, st) {
  const a = it.ans, r = a.relations[st.r];
  switch (st.k) {
    case 'count': return a.relations.length > 0;
    case 'words': return r.landmarks.length > 0;
    case 'names': return r.landmarks.every(named);
    case 'class': return !!r.class && (!asksJunction(r) || r.junction !== null);
    case 'combine': return !!a.combine;
    case 'trigger': return !!a.path_trigger || a.path_role === 'none';
    case 'role': return ROLES.includes(a.path_role);
    default: return it.status === 'done';
  }
}

/* ── a phrase with its field labels ───────────────────────────────────── */
function gloss(txt, a, b, rel, { live = false, others = [] } = {}) {
  const W = txt.words(a, b), own = Array(W.length).fill(null), dir = Array(W.length).fill(false), inn = (w, v) => v?.span && w.s >= v.span[0] && w.e <= v.span[1];
  const put = (v, f, id) => W.forEach((w, i) => { if (inn(w, v)) own[i] = { f, id }; });
  if (rel) {
    for (const f of ['distance', 'part']) put(rel[f], f, f);
    rel.qualifiers.forEach((q, i) => put(q, 'qualifiers', 'q' + i)); rel.landmarks.forEach((q, i) => put(q, 'landmarks', 'l' + i));
    put(rel.indicator, 'indicator', 'ind');
    W.forEach((w, i) => { if (inn(w, rel.direction)) { if (own[i]?.f === 'indicator') dir[i] = true; else own[i] = { f: 'direction', id: 'dir' }; } });
  }
  const used = w => others.some(r => [r.indicator, r.distance, r.direction, r.part, ...r.qualifiers, ...r.landmarks].some(v => inn(w, v)));
  const word = i => `<span class="tk${live ? '' : ' off'}${!own[i] && used(W[i]) ? ' used' : ''}" data-i="${i}">${esc(W[i].t)}</span>`;
  const gap = i => i && W[i].s > W[i - 1].e ? `<span class="gp" data-g="${i}"> </span>` : '';
  const run = (i, same) => { let j = i; while (j + 1 < W.length && same(j + 1)) j++; return j; };
  const cell = (i, j, f, lab) => `<span class="c ${f === 'landmarks' ? 'b' : 'p'}"><u></u><b>${Array.from({ length: j - i + 1 }, (_, k) => (k ? gap(i + k) : '') + word(i + k)).join('')}</b><i>${lab}</i></span>`;
  let out = '';
  for (let i = 0; i < W.length;) {
    const o = own[i]; out += gap(i);
    if (!o) { out += `<span class="c"><u></u><b>${word(i)}</b><i></i></span>`; i++; continue; }
    const j = run(i, k => own[k]?.id === o.id);
    if (o.f !== 'indicator') { out += cell(i, j, o.f, LABEL[o.f]); i = j + 1; continue; }
    let inner = '';
    for (let k = i; k <= j;) { const m = run(k, q => q <= j && dir[q] === dir[k]); inner += `<span class="s"><b>${Array.from({ length: m - k + 1 }, (_, q) => (k + q > i ? gap(k + q) : '') + word(k + q)).join('')}</b><i>${dir[k] ? 'direction' : ''}</i></span>`; k = m + 1; }
    out += `<span class="c p ind"><u>indicator</u><span class="row">${inner}</span></span>`; i = j + 1;
  }
  return out + (rel?.landmarks.some(x => !x.text) ? '<span class="gp"> </span><span class="c b ghost"><u></u><b>left out</b><i>landmark</i></span>' : '');
}
function exampleGloss(e) {                                // an example of the guide: strings → places
  const t = new Text(e.pre + e.ref), full = e.pre + e.ref, lo = e.pre.length, find = (s, from = lo) => s ? { text: s, span: [full.indexOf(s, from), full.indexOf(s, from) + s.length] } : null, r = e.relations[0];
  const ind = find(r.indicator);
  return `<div class="gl">${gloss(t, [...e.pre].length, t.c.length, { indicator: ind, qualifiers: r.qualifiers.map(q => find(q)), distance: find(r.distance), direction: find(r.direction, ind && r.indicator.includes(r.direction) ? ind.span[0] : lo), part: find(r.part), landmarks: r.landmarks.map(x => ({ ...find(x.text) })) })}</div>`;
}

/* ── the article ──────────────────────────────────────────────────────── */
function articleHTML(art, cur) {
  const T = art.T ??= new Text(art.text), refs = [...art.refs].sort((a, b) => a.start - b.start), cuts = [0];
  refs.forEach(r => cuts.push(r.start, r.end)); cuts.push(T.c.length);
  art.words = [];
  let out = '';
  for (let k = 0; k + 1 < cuts.length; k++) {
    const ref = k % 2 ? refs[(k - 1) / 2] : null, h = wordsHTML(art, cuts[k], cuts[k + 1]);
    const st = ref && (S.items?.find(i => i.key === ref.key)?.status || ref.saved?.status);
    out += ref ? `<span class="ref${ref.key === cur ? ' cur' : ''}${st === 'done' ? ' done' : ''}" data-ref="${esc(ref.key)}">${h}</span>` : h;
  }
  return out;
}

/* ── marking words ────────────────────────────────────────────────────── */
function pickedInArticle() {
  const it = S.it, st = S.step, v = { text: S.sel.text, span: [S.sel.s, S.sel.e] };
  if (st.k === 'trigger') { it.ans.path_trigger = v; if (it.ans.path_role === 'none') it.ans.path_role = null; }
  if (st.k === 'names') { const x = openName(it, st); if (x) { x.refers_to = v.text; delete x.unnamed; S.nameAt = null; S.sel = null; } }
  touch(it); draw();
}
const openName = (it, st) => { const L = it.ans.relations[st.r].landmarks; return L[S.nameAt ?? L.findIndex(x => !named(x))]; };

function assign(f) {
  const it = S.it, st = S.step, r = it.ans.relations[st.r]; if (st.k !== 'words' || S.sel?.zone !== 'desc') { S.nudge = true; draw(); S.nudge = false; return; }
  let { a, b } = S.sel; const W = S.words;
  if (f === 'landmarks' || f === 'part') { while (a < b && /^(the|a|an)$/i.test(W[a].t)) a++; if (f === 'part') while (b > a && /^of$/i.test(W[b].t)) b--; }
  const v = { text: it.art.T.slice(W[a].s, W[b].e), span: [W[a].s, W[b].e] }, hits = x => x?.span && x.span[0] < v.span[1] && v.span[0] < x.span[1];
  for (const g of FIELDS) {                               // a word belongs to one field; only the direction may stand inside the indicator
    if ((g === 'indicator' && f === 'direction') || (g === 'direction' && f === 'indicator')) continue;
    if (MANY.has(g)) r[g] = r[g].filter(x => !hits(x)); else if (hits(r[g])) r[g] = null;
  }
  if (f === 'landmarks') { r.landmarks.push({ ...v, refers_to: '' }); r.landmarks.sort((x, y) => (x.span?.[0] ?? 1e9) - (y.span?.[0] ?? 1e9)); }
  else if (f === 'qualifiers') { r.qualifiers.push(v); r.qualifiers.sort((x, y) => x.span[0] - y.span[0]); }
  else r[f] = v;
  S.sel = null; say(`${v.text}: ${LABEL[f]}`); touch(it); draw(); $('[data-zone=desc]')?.focus({ preventScroll: true });
}
function hiddenDirection(r) {                             // “NNW of” holds a direction word that is not copied yet
  if (!r.indicator || r.direction) return null;
  const m = r.indicator.text.match(COMPASS); if (!m || !m[0]) return null;
  const s = r.indicator.span[0] + [...r.indicator.text.slice(0, m.index)].length; return { text: m[0], span: [s, s + [...m[0]].length] };
}

/* ── the questions ────────────────────────────────────────────────────── */
const Q = {
  read(it) {
    const n = it.art.refs.length;
    return { h: 'Read the article first', p: `${n === 1 ? 'One place is' : `${n} places are`} underlined in it. The form asks about ${n === 1 ? 'it' : 'them, one after the other'}.`, b: `<h2>${G.steps.read.title}</h2>${rules(G.steps.read)}`, go: 'I have read it' };
  },
  count(it) {
    const n = it.ans.relations.length;
    return { h: 'How many relations does this description state?', p: 'Count how often it ties the place to a landmark.', strip: null,
      b: `<div class="nums">${[1, 2, 3, 4].map(k => opt('count:' + k, n === k, `<strong>${k}</strong>`, '')).join('')}</div>` };
  },
  words(it, st) {
    const r = it.ans.relations[st.r], many = it.ans.relations.length > 1, armed = S.sel?.zone === 'desc', hid = hiddenDirection(r);
    const val = f => f === 'landmarks' ? r.landmarks.map((x, i) => chip(x.text || 'left out', `drop:landmarks:${i}`, x.text ? 'b' : 'b ghost')).join('')
      : f === 'qualifiers' ? r.qualifiers.map((x, i) => chip(x.text, `drop:qualifiers:${i}`, 'p')).join('') : r[f] ? chip(r[f].text, `drop:${f}`, 'p') : '';
    const extra = f => f === 'direction' && hid ? `<button type="button" class="hint" data-do="copydir">Copy “${esc(hid.text)}” here too</button>`
      : f === 'landmarks' && !r.landmarks.length ? '<button type="button" class="hint quiet" data-do="leftout">It is left out</button>' : '';
    return { h: many ? `Relation ${st.r + 1} of ${it.ans.relations.length}: which words does it use?` : 'Which words does the relation use?', strip: { live: true, rel: r, others: it.ans.relations.filter((_, i) => i !== st.r) },
      p: armed ? `Where does <mark>${esc(S.sel.text)}</mark> belong? Choose a field.` : `<span class="${S.nudge ? 'nudge' : ''}">Mark words above: click a word, or drag over several.</span>`,
      b: `<ul class="fields${armed ? ' armed' : ''}">${FIELDS.map((f, i) => `<li class="${f === 'landmarks' ? 'b' : 'p'}"><button type="button" class="fld" data-do="assign:${f}"><kbd>${i + 1}</kbd><strong>${LABEL[f]}</strong><span>${G.fields[f].what}</span></button><div>${val(f)}${extra(f)}</div></li>`).join('')}</ul>`,
      warn: armed ? '' : !r.landmarks.length ? (r.indicator || r.part || r.distance ? 'Mark the landmark, or choose “It is left out”.' : '')
        : r.qualifiers.length && !(r.indicator || r.part || r.distance || r.direction) ? 'A qualifier never stands alone. Is there an indicator?' : '' };
  },
  names(it, st) {
    const L = it.ans.relations[st.r].landmarks, x = openName(it, st), i = L.indexOf(x), word = x?.text;
    const rows = L.map((y, k) => ({ y, k })).filter(({ y }) => needsName(y) && y !== x);
    return { h: !x ? 'The names behind the words' : word ? `What does “${esc(word)}” stand for?` : 'Which place is left out?', strip: { rel: it.ans.relations[st.r] }, arm: !!x,
      p: x ? 'Mark the name in the article: click a word, or drag over several.' : 'All names are set.',
      b: (x ? `<div class="stack">${opt('unnamed:' + i, false, `<strong>The article gives no name</strong>${word ? `<span>as in “near the dam”</span>` : ''}`, '1')}</div>` : '')
        + (rows.length ? `<ul class="set">${rows.map(({ y, k }) => `<li><b>${esc(y.text || 'left out')}</b>${y.refers_to ? chip(y.refers_to, 'rename:' + k, 'b') : y.unnamed ? chip('no name', 'rename:' + k, 'ghost') : '<span>open</span>'}</li>`).join('')}</ul>` : '') };
  },
  class(it, st) {
    const r = it.ans.relations[st.r];
    return { h: it.ans.relations.length > 1 ? `Relation ${st.r + 1}: the described place is …` : 'The described place is …', strip: { rel: r, others: it.ans.relations.filter((_, i) => i !== st.r) }, p: '',
      b: `<div class="tiles">${CLASSES.map((c, i) => opt('class:' + c, r.class === c, `<span class="pic">${Art.cls(c)}</span><span class="txt"><strong>${c}</strong><span>${G.classes[c].is}</span></span>`, i + 1, 'tile')).join('')}</div>`
        + (asksJunction(r) ? `<div class="sub"><h3>Do the landmarks meet at one point, and is the place tied to that point?</h3><div class="two">${opt('junction:1', r.junction === true, '<strong>Yes, a junction</strong><span>the corner of Main St and 3rd Ave</span>', 'Y')}${opt('junction:0', r.junction === false, '<strong>No</strong><span>near Moore, Inola and Westport</span>', 'N')}</div></div>` : '')
        + (r.class ? `<label class="box"><input type="checkbox" data-in="ambiguous" ${r.ambiguous ? 'checked' : ''}><span><strong>Two readings remain</strong>, even after reading the article. I record the more likely one.</span></label>` : ''),
      warn: asksJunction(r) && r.junction === null ? 'The question about the junction is open.' : '' };
  },
  combine(it) {
    return { h: 'How do the relations work together?', strip: null, p: '', b: `<div class="two pics">${[['all', 'They describe one place', '2 miles north of Moore near I-35'], ['any', 'They are alternatives or a list', 'north of Moore or near Norman']].map(([k, t, e], i) => opt('combine:' + k, it.ans.combine === k, `<span class="pic">${Art.combine(k)}</span><strong>${k}</strong><span>${t}</span><q>${e}</q>`, i + 1)).join('')}</div>` };
  },
  trigger(it) {
    const t = it.ans.path_trigger;
    return { h: 'Do any words say that the tornado was at this place, or did damage there?', strip: null, arm: true,
      p: t ? 'You marked:' : 'If yes, mark these words in the article: click a word, or drag over several.',
      b: (t ? `<p class="got">${chip(t.text, 'untrigger', 'y')}</p>` : '') + `<div class="stack">${opt('notrigger', it.ans.path_role === 'none', '<strong>No, there are no such words</strong>', '1')}</div>` };
  },
  role(it) {
    const t = it.ans.path_trigger;
    return { h: `What does “${esc(t.text)}” say about the path here?`, strip: null, p: '', b: `<div class="stack roles">${ROLES.map((k, i) => opt('role:' + k, it.ans.path_role === k, `<span class="pic">${Art.role(k)}</span><span class="txt"><strong>${k}</strong><span>${G.roles[k].is}</span></span>`, i + 1)).join('')}</div>` };
  },
  check(it) {
    const P = it.problems, bad = P?.length, T = it.art.T, left = it.desc ? uncopied(it) : [];
    return { h: 'Look it over, then save', strip: it.desc ? false : null, p: '',
      b: summary(it.ans, it, true)
        + (left.length ? `<p class="soft">Not copied: ${left.map(w => `“${esc(w)}”`).join(', ')}</p>` : '')
        + (P == null ? '<p class="soft">Checking …</p>' : bad ? `<ul class="bad">${P.map(p => `<li><span>${it.desc && p.relation != null && it.ans.relations.length > 1 ? `Relation ${p.relation + 1}: ` : ''}${esc(p.text)}</span><button type="button" data-do="goto:${p.step}:${p.relation ?? ''}">Change it</button></li>`).join('')}</ul>` : '<p class="good">The automatic checks found no problem.</p>')
        + `<div class="note"><label for="note">Note${bad && complete(it) ? ', needed to save it like this' : ' (optional)'}</label><textarea id="note" data-in="note" rows="2" placeholder="Anything unclear about this place">${esc(it.note)}</textarea><label class="box"><input type="checkbox" data-in="flag" ${it.flag ? 'checked' : ''}><span>The marked text is wrong, for example too long or not a place</span></label></div>`,
      go: S.compare ? 'Save the final answer' : it.status === 'done' ? 'Next place' : 'Save and go on', stop: P == null || (bad && !(it.note.trim() && complete(it))) };
  }
};
const complete = it => steps(it).every(s => s.k === 'check' || s.k === 'words' || isDone(it, s));
function uncopied(it) {
  const inn = (w, v) => v?.span && w.s >= v.span[0] && w.e <= v.span[1];
  return it.art.T.words(it.ref.start, it.ref.end).filter(w => /[\p{L}\d]/u.test(w.t) && !/^(the|a|an|of|and|or)$/i.test(w.t)
    && !it.ans.relations.some(r => [r.indicator, r.distance, r.direction, r.part, ...r.qualifiers, ...r.landmarks].some(v => inn(w, v)))).map(w => w.t);
}
function summary(ans, it, edit) {
  const go = (k, r) => edit ? `<button type="button" class="chg" data-do="goto:${k}:${r ?? ''}">Change</button>` : '', T = it.art.T;
  const rel = (r, i) => `<li><div class="gl small">${gloss(T, it.ref.start, it.ref.end, r)}</div><p><strong>${r.class || 'no class'}</strong>${r.junction ? ' · junction' : ''}${r.ambiguous ? ' · two readings' : ''}${r.landmarks.filter(x => x.refers_to).map(x => ` · ${esc(x.text || 'left out')} = ${esc(x.refers_to)}`).join('')}${go('class', i)}</p></li>`;
  return `<ul class="sum">${it.desc ? ans.relations.map(rel).join('') : ''}${it.desc && ans.relations.length > 1 ? `<li><p>Together: <strong>${ans.combine || 'open'}</strong>${go('combine')}</p></li>` : ''}
    <li class="y"><p>${ans.path_trigger ? `<mark class="y">${esc(ans.path_trigger.text)}</mark> ` : ''}<strong>${ans.path_role || 'no role yet'}</strong>${ans.path_role === 'none' ? ' <span class="soft">no words say that the tornado was here</span>' : ''}${go(ans.path_trigger ? 'role' : 'trigger')}</p></li></ul>`;
}

/* ── the guideline beside the question ────────────────────────────────── */
const pairs = list => list.map(p => { const i = G.pairs.indexOf(p); return `<figure class="pair"><div>${['a', 'b'].map((k, j) => `<div>${Art.pair(p[k][0], i * 2 + j)}<q>${p[k][0]}</q><strong>${p[k][1]}</strong></div>`).join('')}</div><figcaption>${p.say}</figcaption></figure>`; }).join('');
const leaveOut = t => t ? `<h3>${t.title}</h3><dl class="out">${t.rows.map(([w, rest, left, so]) => `<div><dt><s>${esc(w)}</s> ${esc(rest)}</dt><dd>${esc(left)}: <strong>${esc(so)}</strong></dd></div>`).join('')}</dl>` : '';
const Help = {
  count: x => rules(x) + `<h3>Count with these</h3><dl class="cnt">${x.count.map(([a, n, w]) => `<div><dt>${n}</dt><dd>“${esc(a)}”<span>${esc(w)}</span></dd></div>`).join('')}</dl>`,
  words: x => x.examples.map(exampleGloss).join('') + leaveOut(x.test) + rules(x) + hard('words', x.hard),
  names: x => x.examples.map(e => exampleGloss(e) + `<p class="soft">${e.note}</p>`).join('') + rules(x),
  class(x, it, st) {
    const c = it.ans.relations[st.r].class, C = c && G.classes[c];
    if (!c) return rules(x) + G.pairs.map(p => `<h3>${p.name}</h3><dl class="hard typ">${['a', 'b'].map(k => `<div><dd>“${esc(p[k][0])}”</dd><dt>${p[k][1]}</dt></div>`).join('')}</dl>${p.tell ? `<p class="say">${p.say}</p>` : ''}`).join('') + hard('class', x.hard);
    const P = G.pairs.filter(p => p.a[1] === c || p.b[1] === c), own = x.hard.filter(([, b]) => b.split(',')[0] === c);
    return `<ul class="ex">${C.examples.map(e => `<li>“${esc(e)}”</li>`).join('')}</ul>` + (P.length ? `<h3>Easy to confuse with</h3>${pairs(P)}` : '') + hard('class', own);
  },
  combine: x => rules(x) + `<h3>Compare</h3><dl class="hard typ">${x.compare.map(([a, b]) => `<div><dd>“${esc(a)}”</dd><dt>${b}</dt></div>`).join('')}</dl>`,
  trigger: x => { let t = esc(x.story.text); for (const [r, w] of x.story.refs) { t = t.replace(r, `<em>${r}</em>`); if (w) t = t.replace(w, `<mark class="y">${w}</mark>`); }
    return `<blockquote>${t}</blockquote><dl class="hard">${x.story.refs.map(([r, w, o]) => `<div><dt>${r}</dt><dd>${w ? `<mark class="y">${w}</mark>` : 'no words'}</dd></div>`).join('')}</dl>` + rules(x); },
  role: x => `<dl class="hard typ">${ROLES.map(k => `<div><dt>${k}</dt><dd>${G.roles[k].like.join(', ')}</dd></div>`).join('')}</dl>` + rules(x) + fold('role', 'Examples with from … to …', x.tracks.map(([q, l]) => `<div class="trk"><q>${esc(q)}</q><ol>${l.map(([n, r]) => `<li class="${r}"><b>${r}</b><span>${esc(n)}</span></li>`).join('')}</ol></div>`).join(''))
};
function helpHTML(it, st) {
  const x = G.steps[st.k];
  return `<h2>${st.k === 'class' && it.ans.relations[st.r].class || x.title}</h2>${st.k === 'check' && !it.desc ? rules({ rules: x.name }) : (Help[st.k] || rules)(x, it, st)}${more()}`;
}

const artPane = (it, arm) => `<section class="art${arm ? ' arm' : ''}${arm && S.step.k === 'names' ? ' names' : ''}" aria-label="Article"><div class="paper">${arm ? `<p class="call">${S.step.k === 'names' ? 'Mark the name here' : 'Mark the words here'}</p>` : ''}<h2>${esc(it.art.title)}</h2>${it.art.date ? `<p class="date">${esc(it.art.date)}</p>` : ''}<div class="body"${arm ? ' data-zone="art"' : ''}>${articleHTML(it.art, S.step?.k === 'read' ? null : it.key)}</div></div></section>`;

const tip = (h, t) => t ? `<div class="tip"><h3>${h}</h3><p>${esc(t.say)}</p></div>` : '';
const inAlong = D => D.some(d => d.field === 'class' && [d.a, d.b].sort().join() === 'ALONG,IN');
const swapped = D => D.some(d => d.field === 'indicator' && D.some(e => e.field === 'qualifiers' && e.relation === d.relation));
function feedbackHTML() {
  const it = S.it, f = S.feedback, n = f.differences.length;
  return barFor(it) + `<main class="work">${artPane(it)}<section class="task"><p class="desc plainref"><span>${esc(it.ref.text)}</span></p>
    <h1 tabindex="-1">${n ? `${n === 1 ? 'One point differs' : `${n} points differ`} from the guide` : 'Same as the guide'}</h1><p class="why">${esc(f.why)}</p>
    ${n ? diffTable(f.differences, 'You', 'Guide', it.ans.relations.length > 1) : ''}${swapped(f.differences) ? tip('Indicator or qualifier?', G.steps.words.test) : ''}${inAlong(f.differences) ? tip('Line or area?', G.steps.class.test) : ''}<h3 class="solh">The guide’s answer</h3>${summary(f.solution, it)}
    <footer class="go">${n ? '<button type="button" class="plain" data-do="again">Change my answer</button>' : '<span></span>'}<button type="button" class="prime" data-do="onward">Next place</button></footer></section>
    <aside class="help"><h2>Good to know</h2><ul class="rules"><li>The practice does not count. It shows how the guide decides.</li><li>If you find the guide’s answer wrong or unclear, write it down for the discussion.</li></ul></aside></main>`;
}

/* ── comparison ───────────────────────────────────────────────────────── */
function compareHTML() {
  const all = S.arts.flatMap(a => a.refs.map(r => ({ a, r }))).filter(x => x.r.compare), open = all.filter(x => !x.r.compare.agreed), cur = S.cmp && all.find(x => x.r.key === S.cmp);
  const done = open.filter(x => x.r.compare.resolved?.status === 'done').length, tally = {};
  open.forEach(({ r }) => new Set(Object.values(r.compare.differences).flat().map(d => d.field)).forEach(f => { tally[f] = (tally[f] || 0) + 1; }));
  const list = `<nav class="cmpl"><p class="soft">${all.length - open.length} of ${all.length} places have the same answers. ${done} of ${open.length} others are decided.</p>${open.map(({ r }) => `<button type="button" data-do="cmp:${esc(r.key)}" class="${r.key === S.cmp ? 'on' : ''}"><span>${esc(r.text)}</span><small>${r.compare.resolved?.status === 'done' ? 'decided' : Object.values(r.compare.differences).flat().map(d => Task.fields[d.field]).filter((x, i, l) => l.indexOf(x) === i).join(', ') || 'flagged'}</small></button>`).join('')}
    ${open.length ? `<h3>Where they differ</h3><dl class="hard typ">${Object.entries(tally).sort((x, y) => y[1] - x[1]).map(([f, n]) => `<div><dt>${Task.fields[f]}</dt><dd>${n}</dd></div>`).join('')}</dl>` : ''}</nav>`;
  if (!cur) return bar('<b>Compare the answers</b>') + `<main class="cmp">${list}<section class="task"><h1>${open.length ? 'Choose a place on the left' : 'All answers are the same'}</h1></section></main>`;
  const c = cur.r.compare, it = makeItem(cur.a, cur.r, 'resolved'); cur.a.T ??= new Text(cur.a.text);
  S.it = it;
  return bar('<b>Compare the answers</b>', '<span id="save" role="status"></span>') + `<main class="cmp three">${list}${artPane(it)}<section class="task"><p class="desc plainref"><span>${esc(cur.r.text)}</span></p>
    <h1 tabindex="-1">${c.resolved?.status === 'done' ? `Decided${c.resolved.origin ? `: ${esc(c.resolved.origin)}` : ''}` : 'Which answer is right?'}</h1>
    <div class="sides">${c.names.map(n => `<div><h3>${esc(n)}</h3>${summary(c.answers[n].answer, it)}${c.answers[n].flag ? '<p class="soft">Says: the marked text is wrong</p>' : ''}${c.answers[n].note ? `<p class="soft">Note: ${esc(c.answers[n].note)}</p>` : ''}<div class="acts"><button type="button" class="prime" data-do="take:${esc(n)}">Take this</button><button type="button" class="plain" data-do="edit:${esc(n)}">Change it first</button></div></div>`).join('')}</div>
    ${Object.entries(c.differences).filter(([, d]) => d.length).map(([n, d]) => diffTable(d, esc(c.names[0]), esc(n), true)).join('')}</section></main>`;
}

/* ── the task ─────────────────────────────────────────────────────────── */
Task = {
  unit: 'place', reads: true, steps, isDone, empty, Q, feedback: feedbackHTML, compare: compareHTML, help: helpHTML, picked: pickedInArticle,
  home: { title: 'Describe where the tornado was', lead: 'Each article has places marked in it. For every place, the form asks one question at a time and shows the matching guideline beside it.',
    practice: 'Four short made-up articles. After each place you see the solution and the reason.' },
  fields: { relation: 'Relation', class: 'Class', landmarks: 'Landmarks', refers_to: 'Name behind the word', indicator: 'Indicator', qualifiers: 'Qualifiers', distance: 'Distance', direction: 'Direction', part: 'Part', junction: 'Junction', ambiguous: 'Two readings', combine: 'Together', path_trigger: 'Words for the path', path_role: 'Role' },
  score: p => `${p.same} like the guide at the first try`,
  start: it => Object.assign(it, { desc: it.ref.level === 'description', spare: [] }),
  mayStayOpen: it => !!it.note.trim() && complete(it),
  undecided: r => r.compare && !r.compare.agreed && r.compare.resolved?.status !== 'done',
  article: (it, q) => artPane(it, q.arm),
  strip(it, q, st) {
    const T = it.art.T ??= new Text(it.art.text); S.words = T.words(it.ref.start, it.ref.end);
    return st.k === 'read' || q.strip === false ? '' : it.desc && !st.path
      ? `<div class="gl desc${q.strip?.live ? ' live' : ''}${it.ref.text.length > 48 ? ' long' : ''}" ${q.strip?.live ? 'data-zone="desc" tabindex="0" aria-label="Words of the description. Arrow keys move, Shift extends, digits choose the field."' : ''}>${gloss(T, it.ref.start, it.ref.end, q.strip?.rel, { live: q.strip?.live, others: q.strip?.others })}</div>`
      : `<p class="desc plainref"><span>${esc(it.ref.text)}</span></p>`;
  },
  drawn() {
    const tr = S.view === 'work' && (S.step.k === 'role' || S.step.k === 'check' || S.feedback) && S.it.ans.path_trigger;
    if (tr) $$('.body .tk, .body .gp').forEach(t => { const w = S.it.art.words[+(t.dataset.i ?? t.dataset.g)]; if (w && w.s >= tr.span[0] && w.e <= tr.span[1] && !(t.dataset.g && w.s === tr.span[0])) t.classList.add('trg'); });
    const z = $('.arm [data-zone=art]');
    if (z && S.step.k === 'trigger' && S.it.ans.path_trigger) { const s = S.it.ans.path_trigger.span, W = S.it.art.words, a = W.findIndex(w => w.s >= s[0]), b = W.findLastIndex(w => w.e <= s[1]); S.sel = { zone: 'art', a, b }; paint(z, a, b); }
    else if (S.sel?.zone === 'desc' && $('[data-zone=desc]')) paint($('[data-zone=desc]'), S.sel.a, S.sel.b);
  },
  clicked(e) {
    const ref = e.target.closest?.('.art:not(.arm) .ref');
    if (!ref || S.view !== 'work' || S.compare || ref.dataset.ref === S.it.key) return false;
    openItem(S.items.find(i => i.key === ref.dataset.ref)); return true;
  },
  input(k, el) { if (k === 'ambiguous') { S.it.ans.relations[S.step.r].ambiguous = el.checked; touch(S.it); } },
  key(e, press) {
    const strip = $('[data-zone=desc]');
    if (strip && document.activeElement === strip && /^Arrow(Left|Right)$/.test(e.key)) {
      e.preventDefault(); const d = e.key === 'ArrowLeft' ? -1 : 1, n = S.words.length, o = S.sel?.zone === 'desc' ? S.sel : null; let a, b;
      if (!o) a = b = d > 0 ? 0 : n - 1; else if (e.shiftKey) { a = o.anchor ?? o.a; b = Math.max(0, Math.min(n - 1, (o.head ?? o.b) + d)); } else a = b = Math.max(0, Math.min(n - 1, (d > 0 ? o.b : o.a) + d));
      const [x, y] = a > b ? [b, a] : [a, b], W = S.words; S.sel = { zone: 'desc', a: x, b: y, anchor: a, head: b, s: W[x].s, e: W[y].e, text: S.it.art.T.slice(W[x].s, W[y].e) }; say(S.sel.text); draw(); $('[data-zone=desc]').focus(); return true;
    }
    if (/^[1-4]$/.test(e.key) && S.step.k === 'count') return press('count:' + e.key);
    return /^[yn]$/i.test(e.key) && press('junction:' + (/y/i.test(e.key) ? 1 : 0));
  },
  Do: {
    count(n) { const it = S.it, R = it.ans.relations; n = +n; if (R.length !== n) { while (R.length > n) it.spare.unshift(R.pop()); while (R.length < n) R.push(it.spare.shift() || newRel()); if (n < 2) it.ans.combine = null; touch(it); } forward(); },
    assign, copydir() { const r = S.it.ans.relations[S.step.r]; r.direction = hiddenDirection(r); touch(S.it); draw(); },
    leftout() { const r = S.it.ans.relations[S.step.r]; r.landmarks.push({ text: '', span: null, refers_to: '' }); touch(S.it); draw(); },
    drop(f, i) { const r = S.it.ans.relations[S.step.r]; if (MANY.has(f)) r[f].splice(+i, 1); else r[f] = null; touch(S.it); draw(); },
    unnamed(i) { const x = S.it.ans.relations[S.step.r].landmarks[+i]; x.unnamed = true; x.refers_to = ''; S.nameAt = null; touch(S.it); if (isDone(S.it, S.step)) forward(); else draw(); },
    rename(i) { const x = S.it.ans.relations[S.step.r].landmarks[+i]; x.refers_to = ''; delete x.unnamed; S.nameAt = +i; touch(S.it); draw(); },
    class(c) { const r = S.it.ans.relations[S.step.r]; if (r.class !== c) { r.class = c; if (!asksJunction(r)) r.junction = null; touch(S.it); } draw(); if (asksJunction(r) && r.junction === null) $('.sub')?.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); },
    junction(v) { S.it.ans.relations[S.step.r].junction = v === '1'; touch(S.it); draw(); },
    combine(k) { if (S.it.ans.combine !== k) { S.it.ans.combine = k; touch(S.it); } forward(); },
    notrigger() { const a = S.it.ans; if (a.path_role !== 'none' || a.path_trigger) { a.path_trigger = null; a.path_role = 'none'; touch(S.it); } S.sel = null; forward(); },
    untrigger() { S.it.ans.path_trigger = null; S.it.ans.path_role = null; S.sel = null; touch(S.it); draw(); },
    role(k) { if (S.it.ans.path_role !== k) { S.it.ans.path_role = k; touch(S.it); } forward(); },
    async take(n) { const it = S.it, a = it.ref.compare.answers[n]; Object.assign(it, { ans: clone(a.answer), note: a.note, flag: false, origin: n, n: it.ref.compare.resolved?.n || 0 }); try { await push(it, 'done'); } catch { return; } showCompare(); },
    edit(n) { const it = S.it, a = it.ref.compare.answers[n]; Object.assign(it, { ans: { ...empty(), ...clone(a.answer) }, note: a.note, origin: `changed from ${n}`, n: it.ref.compare.resolved?.n || 0, status: 'draft', dirty: true }); S.compare = true; S.items = [it]; S.step = steps(it).at(-1); S.view = 'work'; S.feedback = null; draw(); }
  }
};
