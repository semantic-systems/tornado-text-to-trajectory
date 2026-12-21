(() => {
  const TA = (window.TA = window.TA || {});
  TA.measure = TA.measure || 'strict';
  const f1 = d3.format('.1f');
  const sf = (v) => (v > 0 ? '+' : v < 0 ? '−' : '±') + d3.format('.1f')(Math.abs(v));
  const DS = ['lgl', 'geovirus', 'trnews', 'geowebnews', 'humset467', 'harvey2017', 'fgloctweet', 'gandr'];
  const NAME = { lgl: 'LGL', geovirus: 'GeoVirus', trnews: 'TR-News', geowebnews: 'GeoWebNews',
    humset467: 'HumSet-467', harvey2017: 'Harvey2017†', fgloctweet: 'FGLOCTweet†', gandr: 'GANDR†' };
  const GROUPS = [['News articles · toponyms', DS.slice(0, 4)], ['Reports and tweets · references', DS.slice(4, 7)],
    ['Descriptions', ['gandr']]];
  const MODELS = ['Gemma 4 31B', 'Qwen3.8-27B', 'Gemma 4 26B-A4B', 'Gemma 4 E4B'];
  const STEP = ['LLM alone, no examples', '+ three examples', '+ names trimmed', '+ organisations dropped',
    '+ repeated names', '+ vote with NER models', '+ adjudicator'];
  const MUTED = 'var(--cds-chart-muted)';
  const color = (i) => (i === 'muted' ? MUTED : dash.colors[+i]);
  const modelColor = (m) => { const i = MODELS.indexOf(m); return i < 3 ? dash.colors[i] : MUTED; };
  const num = (v) => (v === '' || v == null ? null : +v);
  const ci = (lo, hi) => (lo == null ? '' : `  [${f1(lo)}–${f1(hi)}]`);

  // legend swatches and the measure switch (outside drawings: style and aria only)
  for (const s of document.querySelectorAll('.ta [data-swatch]')) s.style.background = color(s.dataset.swatch);
  for (const s of document.querySelectorAll('.ta [data-swatch-h]')) s.style.borderColor = color(s.dataset.swatchH);
  const segs = document.querySelectorAll('.ta [data-measure]');
  for (const b of segs) {
    b.addEventListener('click', () => {
      TA.measure = b.dataset.measure;
      for (const o of segs) o.setAttribute('aria-pressed', String(o === b));
      dash.draw('baselines');
      dash.draw('models');
    });
  }
  const opened = new Set();
  window.addEventListener('beforeprint', () => {
    for (const d of document.querySelectorAll('.ta details')) if (!d.open) { opened.add(d); d.open = true; }
  });
  window.addEventListener('afterprint', () => { for (const d of opened) d.open = false; opened.clear(); });

  function ready(el, ids) {
    const st = ids.map((id) => dash.data(id));
    if (st.some((s) => s.status === 'loading')) return null;
    el.classList.remove('dash-skeleton');
    if (st.some((s) => s.status !== 'ok')) {
      const p = document.createElement('p');
      p.className = 'ta-fail';
      p.textContent = st.some((s) => s.status === 'error') ? 'These numbers could not be loaded.' : '—';
      el.replaceChildren(p);
      return null;
    }
    return st.map((s) => s.data);
  }

  function pointer(el, ev) { const r = el.getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top]; }

  function tip(el) {
    const t = document.createElement('div');
    t.className = 'ta-tip';
    t.hidden = true;
    el.append(t);
    return {
      show(lines, cx, cy) {
        t.replaceChildren(...lines.map((l) => {
          const d = document.createElement('div');
          if (l.cls) d.className = l.cls;
          d.textContent = l.t;
          return d;
        }));
        t.hidden = false;
        const w = t.offsetWidth, h = t.offsetHeight;
        let x = cx + 14, y = cy + 14;
        if (x + w > el.clientWidth) x = Math.max(0, cx - w - 14);
        if (y + h > el.clientHeight) y = Math.max(0, cy - h - 14);
        t.style.left = `${x}px`;
        t.style.top = `${y}px`;
      },
      hide() { t.hidden = true; },
    };
  }

  function textWidth(svg, cls, texts) {
    const probe = svg.append('text').attr('class', cls);
    let w = 0;
    for (const s of texts) if (s) w = Math.max(w, probe.text(s).node().getComputedTextLength());
    probe.remove();
    return Math.ceil(w);
  }

  // rows of dots on one x scale: {kind:'group', label} or {label, sub?, marks, link?, right?, tip}
  function dotPlot(el, rows, o) {
    el.replaceChildren();
    const W = Math.max(300, el.clientWidth);
    const svg = d3.select(el).append('svg').attr('width', W).attr('role', 'img').attr('aria-label', o.aria);
    const data = rows.filter((r) => r.kind !== 'group');
    const lw = textWidth(svg, 'ta-name', data.flatMap((r) => [r.label, r.sub]));
    const rw = o.right ? Math.max(36, textWidth(svg, 'ta-val', [o.rightHead, ...data.map((r) => r.right)])) + 14 : 10;
    const m = { l: lw + 16, r: rw, t: o.rightHead ? 18 : 4, b: 44 };
    let y = m.t;
    for (const r of rows) {
      r.h = r.kind === 'group' ? 26 : r.sub ? 36 : 26;
      r.y0 = y;
      r.y = r.kind === 'group' ? y + 18 : y + r.h / 2;
      y += r.h;
    }
    svg.attr('height', y + m.b);
    const x = d3.scaleLinear().domain(o.domain).range([m.l, W - m.r]);
    const ticks = x.ticks(Math.max(3, Math.min(8, Math.floor((W - m.l - m.r) / 56))));
    svg.append('g').selectAll('line').data(ticks).join('line').attr('class', 'ta-grid')
      .attr('x1', x).attr('x2', x).attr('y1', m.t).attr('y2', y);
    const ax = svg.append('g').attr('class', 'ta-axis').attr('transform', `translate(0,${y + 2})`)
      .call(d3.axisBottom(x).tickValues(ticks).tickSize(0).tickPadding(6).tickFormat(d3.format('d')));
    ax.select('.domain').remove();
    svg.append('text').attr('class', 'ta-lbl').attr('x', W - m.r).attr('y', y + 36).attr('text-anchor', 'end').text(o.xlabel);
    if (o.rightHead) svg.append('text').attr('class', 'ta-lbl').attr('x', W).attr('y', 11).attr('text-anchor', 'end').text(o.rightHead);
    const tp = tip(el);
    for (const r of rows) {
      if (r.kind === 'group') {
        svg.append('text').attr('class', 'ta-group').attr('x', 0).attr('y', r.y).text(r.label);
        continue;
      }
      const g = svg.append('g');
      if (r.sub) {
        g.append('text').attr('class', 'ta-name').attr('x', m.l - 10).attr('y', r.y - 3).attr('text-anchor', 'end').text(r.label);
        g.append('text').attr('class', 'ta-lbl').attr('x', m.l - 10).attr('y', r.y + 11).attr('text-anchor', 'end').text(r.sub);
      } else {
        g.append('text').attr('class', 'ta-name').attr('x', m.l - 10).attr('y', r.y).attr('dy', '0.32em')
          .attr('text-anchor', 'end').text(r.label);
      }
      if (r.link) g.append('line').attr('class', 'ta-link').attr('x1', x(r.link[0])).attr('x2', x(r.link[1]))
        .attr('y1', r.y).attr('y2', r.y).style('opacity', r.linkOpacity ?? 1);
      for (const k of r.marks) if (k.lo != null) {
        g.append('line').attr('x1', x(k.lo)).attr('x2', x(k.hi)).attr('y1', r.y).attr('y2', r.y)
          .style('stroke', k.color).style('stroke-width', 2).style('stroke-linecap', 'round').style('opacity', 0.45);
      }
      for (const k of r.marks) {
        const c = g.append('circle').attr('cx', x(k.v)).attr('cy', r.y + (k.dy || 0)).attr('r', k.r || 4.5);
        if (k.hollow) c.attr('class', 'ta-dot-h').style('stroke', k.color);
        else c.attr('class', 'ta-dot').style('fill', k.color);
      }
      if (o.right && r.right) g.append('text').attr('class', 'ta-val').attr('x', W).attr('y', r.y).attr('dy', '0.32em')
        .attr('text-anchor', 'end').text(r.right);
      g.append('rect').attr('class', 'ta-band').attr('x', 0).attr('y', r.y0).attr('width', W).attr('height', r.h)
        .attr('tabindex', 0).attr('aria-label', r.tip.map((l) => l.t).join('; '))
        .on('mousemove', (ev) => { const [px, py] = pointer(el, ev); tp.show(r.tip, px, py); })
        .on('mouseleave blur', () => tp.hide())
        .on('focus', () => tp.show(r.tip, m.l, r.y0 + r.h - 14));
    }
  }

  // 1 — pipeline, LLM alone, NER models
  dash.draw('baselines', (el) => {
    const d = ready(el, ['baselines']);
    if (!d) return;
    const meas = TA.measure;
    const data = d[0].filter((r) => r.measure === meas).map((r) => ({ ...r, f1: +r.f1, lo: num(r.lo), hi: num(r.hi) }));
    const rows = [];
    for (const [label, ids] of GROUPS) {
      rows.push({ kind: 'group', label });
      for (const id of ids) {
        const rs = data.filter((r) => r.dataset === id);
        const p = rs.find((r) => r.kind === 'pipeline');
        if (!p) continue;
        const l = rs.find((r) => r.kind === 'llm');
        const n = rs.filter((r) => r.kind === 'ner').sort((a, b) => b.f1 - a.f1);
        const unit = id === 'gandr' ? 'share found' : meas === 'strict' ? 'strict F1' : 'relaxed F1';
        rows.push({
          label: NAME[id], right: f1(p.f1),
          marks: [...n.map((r) => ({ v: r.f1, hollow: true, color: MUTED, r: 4 })),
            ...(l ? [{ v: l.f1, color: dash.colors[1] }] : []),
            { v: p.f1, lo: p.lo, hi: p.hi, color: dash.colors[0], r: 5 }],
          tip: [{ t: `${NAME[id]} · ${unit}`, cls: 'ta-tip-h' },
            ...[p, l, ...n].filter(Boolean).map((r) => ({
              t: `${r.system}  ${f1(r.f1)}${ci(r.lo, r.hi)}${r.vs_pipeline === 'not significant' ? '  · not significantly different' : ''}`,
              cls: r === p ? '' : 'ta-tip-m' }))],
        });
      }
    }
    const lo = Math.floor(d3.min(data, (r) => Math.min(r.f1, r.lo ?? r.f1)) / 5) * 5;
    dotPlot(el, rows, { domain: [lo, 100], right: true, rightHead: 'Pipeline',
      xlabel: meas === 'strict' ? 'Strict F1, identical span (GANDR: share found)' : 'Relaxed F1, any overlap (GANDR: share found)',
      aria: `${meas === 'strict' ? 'Strict' : 'Relaxed'} F1 of the pipeline, the LLM alone and four NER models on eight test sets` });
  });

  // 2 — published results
  dash.draw('published', (el) => {
    const d = ready(el, ['published']);
    if (!d) return;
    const data = d[0].map((r) => ({ ...r, published: +r.published, ours: num(r.ours), diff: num(r.diff) }));
    const rows = [];
    let last = null;
    for (const r of data) {
      if (r.dataset !== last) { rows.push({ kind: 'group', label: NAME[r.dataset] }); last = r.dataset; }
      const same = r.same_articles === 'yes';
      const marks = [{ v: r.published, hollow: true, color: 'var(--color-fg)', r: 4.5 }];
      if (r.ours != null) marks.push({ v: r.ours, hollow: !same, color: dash.colors[0], r: 5 });
      rows.push({
        label: r.system, sub: `${r.source} · ${r.rule}`, marks,
        link: r.ours != null ? [r.published, r.ours] : null, linkOpacity: same ? 1 : 0.3,
        right: r.diff != null ? sf(r.diff) : '',
        tip: [{ t: `${r.system} · ${r.source}`, cls: 'ta-tip-h' },
          { t: `Published  ${f1(r.published)}  (${r.rule})` },
          { t: r.ours == null ? 'Ours  –  (counting rule not stated)'
            : `Ours  ${f1(r.ours)}  ${same ? '(same articles, same rule)' : '(other test articles)'}` },
          ...(r.diff != null ? [{ t: `Difference  ${sf(r.diff)}`, cls: 'ta-tip-m' }] : [])],
      });
    }
    const lo = Math.floor(d3.min(data, (r) => Math.min(r.published, r.ours ?? 100)) / 5) * 5;
    dotPlot(el, rows, { domain: [lo, 100], right: true, rightHead: 'Difference',
      xlabel: "F1 under each paper's own counting rule",
      aria: 'Published F1 scores beside ours, counted with the same rule' });
  });

  // 3 — four LLMs
  dash.draw('models', (el) => {
    const d = ready(el, ['models']);
    if (!d) return;
    const meas = TA.measure;
    const data = d[0].filter((r) => r.measure === meas).map((r) => ({ ...r, f1: +r.f1, lo: num(r.lo), hi: num(r.hi) }));
    const rows = [];
    for (const [label, ids] of GROUPS) {
      rows.push({ kind: 'group', label });
      for (const id of ids) {
        const rs = MODELS.map((m) => data.find((r) => r.dataset === id && r.model === m)).filter(Boolean);
        if (!rs.length) continue;
        rows.push({
          label: NAME[id],
          marks: [...rs].reverse().map((r) => ({ v: r.f1, color: modelColor(r.model), r: 4.5,
            dy: (MODELS.indexOf(r.model) - 1.5) * 4 })),
          tip: [{ t: `${NAME[id]} · ${id === 'gandr' ? 'share found' : meas === 'strict' ? 'strict F1' : 'relaxed F1'}`, cls: 'ta-tip-h' },
            ...rs.map((r) => ({ t: `${r.model}  ${f1(r.f1)}${ci(r.lo, r.hi)}${r.vs_gemma_31b === 'significant' ? '  · significantly different from 31B' : ''}`,
              cls: r.model === MODELS[0] ? '' : 'ta-tip-m' }))],
        });
      }
    }
    const lo = Math.floor(d3.min(data, (r) => r.f1) / 5) * 5;
    dotPlot(el, rows, { domain: [lo, 100],
      xlabel: meas === 'strict' ? 'Strict F1, identical span (GANDR: share found)' : 'Relaxed F1, any overlap (GANDR: share found)',
      aria: `${meas === 'strict' ? 'Strict' : 'Relaxed'} F1 of the pipeline with four LLMs on eight test sets` });
  });

  // 4 — steps, small multiples
  dash.draw('steps', (el) => {
    const d = ready(el, ['steps', 'step_tests']);
    if (!d) return;
    const pts = d[0].map((r) => ({ ...r, step_no: +r.step_no, f1: +r.f1 }));
    const tests = d[1].map((r) => ({ ...r, step_no: +r.step_no, mean_f1: +r.mean_f1, diff: num(r.diff), lo: num(r.lo),
      hi: num(r.hi), p_holm: num(r.p_holm) }));
    el.replaceChildren();
    const W = Math.max(300, el.clientWidth);
    const cols = W >= 880 ? 4 : W >= 470 ? 2 : 1;
    const gap = 22, pw = (W - gap * (cols - 1)) / cols, ph = 176;
    const nRows = Math.ceil(DS.length / cols);
    const svg = d3.select(el).append('svg').attr('width', W).attr('height', nRows * ph + (nRows - 1) * gap)
      .attr('role', 'img').attr('aria-label', 'Strict F1 after each step of the pipeline, per test set and LLM');
    const tp = tip(el);
    const steps = d3.range(7);
    DS.forEach((id, i) => {
      const ox = (i % cols) * (pw + gap), oy = Math.floor(i / cols) * (ph + gap);
      const g = svg.append('g').attr('transform', `translate(${ox},${oy})`);
      const m = { l: 30, r: 6, t: 24, b: 36 };
      const P = pts.filter((p) => p.dataset === id), T = tests.filter((t) => t.dataset === id);
      const x = d3.scalePoint().domain(steps).range([m.l, pw - m.r]);
      const ext = d3.extent(P, (p) => p.f1);
      const y = d3.scaleLinear().domain([ext[0] - 1, ext[1] + 1]).nice(4).range([ph - m.b, m.t]);
      g.append('text').attr('class', 'ta-name').attr('x', 0).attr('y', 13).text(NAME[id]);
      const yt = y.ticks(3);
      g.append('g').selectAll('line').data(yt).join('line').attr('class', 'ta-grid')
        .attr('x1', m.l).attr('x2', pw - m.r).attr('y1', y).attr('y2', y);
      g.append('g').selectAll('text').data(yt).join('text').attr('class', 'ta-lbl')
        .attr('x', m.l - 6).attr('y', y).attr('dy', '0.32em').attr('text-anchor', 'end').text(d3.format('d'));
      for (const t of T) if (t.step_no > 0) {
        g.append('circle').attr('cx', x(t.step_no)).attr('cy', ph - m.b + 10).attr('r', 3.5)
          .attr('class', t.significant === 'yes' ? 'ta-sig' : 'ta-nsig');
      }
      g.append('g').selectAll('text').data(steps).join('text').attr('class', 'ta-lbl')
        .attr('x', (s) => x(s)).attr('y', ph - m.b + 28).attr('text-anchor', 'middle').text((s) => s);
      const line = d3.line().x((p) => x(p.step_no)).y((p) => y(p.f1));
      for (const mo of [...MODELS].reverse()) {
        const s = P.filter((p) => p.model === mo).sort((a, b) => a.step_no - b.step_no);
        g.append('path').attr('class', 'ta-line').attr('d', line(s)).style('stroke', modelColor(mo));
      }
      const cross = g.append('line').attr('class', 'ta-cross').attr('y1', m.t).attr('y2', ph - m.b).attr('visibility', 'hidden');
      const show = (s, px, py) => {
        const t = T.find((q) => q.step_no === s);
        const lines = [{ t: `${NAME[id]} · ${s} ${STEP[s]}`, cls: 'ta-tip-h' },
          ...MODELS.map((mo) => { const p = P.find((q) => q.model === mo && q.step_no === s); return { t: `${mo}  ${p ? f1(p.f1) : '–'}` }; })];
        if (t && t.diff != null) {
          lines.push({ t: `Mean change  ${sf(t.diff)}  [${sf(t.lo)}, ${sf(t.hi)}]  p ${d3.format('.2g')(t.p_holm)}${t.significant === 'yes' ? '' : '  · not significant'}`, cls: 'ta-tip-m' });
        } else if (t) lines.push({ t: `Mean  ${f1(t.mean_f1)}`, cls: 'ta-tip-m' });
        cross.attr('x1', x(s)).attr('x2', x(s)).attr('visibility', 'visible');
        tp.show(lines, px, py);
      };
      const hide = () => { cross.attr('visibility', 'hidden'); tp.hide(); };
      g.append('rect').attr('class', 'ta-band').attr('x', m.l - 10).attr('y', m.t - 6).attr('width', pw - m.l - m.r + 20)
        .attr('height', ph - m.t - m.b + 40).attr('tabindex', 0).attr('aria-label', `${NAME[id]}: strict F1 after each step`)
        .on('mousemove', (ev) => {
          const [px, py] = pointer(el, ev);
          const s = Math.max(0, Math.min(6, Math.round((px - ox - m.l) / x.step())));
          show(s, px, py);
        })
        .on('mouseleave blur', hide)
        .on('focus', () => show(6, ox + m.l, oy + ph - m.b));
    });
  });

  // 5 — NER models left out of the vote
  dash.draw('members', (el) => {
    const d = ready(el, ['members']);
    if (!d) return;
    const data = d[0].map((r) => ({ ...r, diff: +r.diff, lo: +r.lo, hi: +r.hi }));
    const MEM = ['Stanza', 'Flair (CoNLL)', 'GazPNE2'];
    const ids = DS.filter((x) => data.some((r) => r.dataset === x));
    el.replaceChildren();
    const W = Math.max(300, el.clientWidth);
    const svg = d3.select(el).append('svg').attr('width', W).attr('role', 'img')
      .attr('aria-label', 'Change in strict F1 that each NER model brings to the vote, per test set');
    const L = textWidth(svg, 'ta-name', ids.map((id) => NAME[id])) + 16;
    const cols = W - L >= 480 ? 3 : 1;
    const gap = 20, rowH = 26, top = 24;
    const pw = cols === 3 ? (W - L - gap * 2) / 3 : W - L - 4;
    const D = Math.ceil(d3.max(data, (r) => Math.max(Math.abs(r.lo), Math.abs(r.hi))));
    const blockH = top + ids.length * rowH + 30;
    const totalH = cols === 3 ? blockH + 22 : blockH * 3 + gap * 2 + 22;
    svg.attr('height', totalH);
    const tp = tip(el);
    const tf = (t) => (t === 0 ? '0' : d3.format('+d')(t));
    MEM.forEach((mem, j) => {
      const ox = cols === 3 ? L + j * (pw + gap) : L, oy = cols === 3 ? 0 : j * (blockH + gap);
      const g = svg.append('g').attr('transform', `translate(${ox},${oy})`);
      const x = d3.scaleLinear().domain([-D, D]).range([0, pw]);
      g.append('text').attr('class', 'ta-name').attr('x', x(0)).attr('y', 13).attr('text-anchor', 'middle').text(mem);
      const ticks = x.ticks(pw > 220 ? 5 : 3);
      g.append('g').selectAll('line').data(ticks).join('line').attr('class', (t) => (t === 0 ? 'ta-zero' : 'ta-grid'))
        .attr('x1', x).attr('x2', x).attr('y1', top).attr('y2', top + ids.length * rowH);
      const ax = g.append('g').attr('class', 'ta-axis').attr('transform', `translate(0,${top + ids.length * rowH + 2})`)
        .call(d3.axisBottom(x).tickValues(ticks.filter((v) => Math.abs(v) < D)).tickSize(0).tickPadding(6).tickFormat(tf));
      ax.select('.domain').remove();
      ids.forEach((id, i) => {
        const yy = top + i * rowH + rowH / 2;
        const r = data.find((q) => q.dataset === id && q.member === mem);
        if (j === 0 || cols === 1) {
          svg.append('text').attr('class', 'ta-name').attr('x', L - 10).attr('y', oy + yy).attr('dy', '0.32em')
            .attr('text-anchor', 'end').text(NAME[id]);
        }
        if (!r) return;
        g.append('line').attr('class', 'ta-ci').attr('x1', x(r.lo)).attr('x2', x(r.hi)).attr('y1', yy).attr('y2', yy);
        g.append('circle').attr('cx', x(r.diff)).attr('cy', yy).attr('r', 4.5).attr('class', r.significant === 'yes' ? 'ta-sig' : 'ta-nsig');
        const lines = [{ t: `${NAME[id]} · ${mem}`, cls: 'ta-tip-h' },
          { t: `${sf(r.diff)}  [${sf(r.lo)}, ${sf(r.hi)}]` },
          { t: r.significant === 'yes' ? 'significant' : 'not significant', cls: 'ta-tip-m' }];
        g.append('rect').attr('class', 'ta-band').attr('x', 0).attr('y', top + i * rowH).attr('width', pw).attr('height', rowH)
          .attr('tabindex', 0).attr('aria-label', lines.map((l) => l.t).join('; '))
          .on('mousemove', (ev) => { const [px, py] = pointer(el, ev); tp.show(lines, px, py); })
          .on('mouseleave blur', () => tp.hide())
          .on('focus', () => tp.show(lines, ox + x(r.diff), oy + yy + 8));
      });
    });
    svg.append('text').attr('class', 'ta-lbl').attr('x', W).attr('y', totalH - 4).attr('text-anchor', 'end')
      .text('Strict F1 of the full vote minus the vote without the model');
  });

  // number tables
  const table = (name, id, cols) => dash.draw(name, (tb) => {
    const s = dash.data(id);
    if (s.status !== 'ok') { tb.replaceChildren(); return; }
    tb.replaceChildren(...s.data.map((r) => {
      const tr = document.createElement('tr');
      tr.dataset.key = r.key;
      for (const [c, isNum] of cols) {
        const td = document.createElement('td');
        if (isNum) td.className = 'num';
        td.textContent = r[c] ?? '';
        tr.append(td);
      }
      return tr;
    }));
  });
  table('tbl-baselines', 'baselines', [['dataset_name'], ['measure'], ['system'], ['f1', 1], ['lo', 1], ['hi', 1], ['vs_pipeline']]);
  table('tbl-published', 'published', [['dataset_name'], ['source'], ['system'], ['rule'], ['same_articles'], ['published', 1], ['ours', 1], ['diff', 1]]);
  table('tbl-models', 'models', [['dataset_name'], ['measure'], ['model'], ['f1', 1], ['lo', 1], ['hi', 1], ['vs_gemma_31b']]);
  table('tbl-steps', 'step_tests', [['dataset_name'], ['step'], ['mean_f1', 1], ['diff', 1], ['lo', 1], ['hi', 1], ['p_holm', 1], ['significant']]);
  table('tbl-members', 'members', [['dataset_name'], ['member'], ['diff', 1], ['lo', 1], ['hi', 1], ['significant']]);
})();
