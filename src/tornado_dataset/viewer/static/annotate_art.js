/* Drawings of the annotation form: small sketch maps for classes, pairs and combine, and the role glyphs.
   Same shapes and colours as docs/annotation/index.html: blue = landmark, pink = described place, yellow = path. */
const Art = (() => {
  let uid = 0;
  const rng = s => () => { s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const quilt = (w, h, seed, c = 44) => {
    const r = rng(seed), f = () => `fill="var(--f${r() * 5 | 0})"`, R = (x, y, a, b) => `<rect x="${x}" y="${y}" width="${a}" height="${b}" ${f()}/>`;
    let o = '';
    for (let y = 0; y < h; y += 2 * c) for (let x = 0; x < w; x += 2 * c) {
      const k = r();
      o += k < .3 ? R(x, y, 2 * c, 2 * c) : k < .5 ? R(x, y, 2 * c, c) + R(x, y + c, 2 * c, c) : k < .7 ? R(x, y, c, 2 * c) + R(x + c, y, c, 2 * c)
        : R(x, y, c, c) + R(x + c, y, c, c) + R(x, y + c, c, c) + R(x + c, y + c, c, c);
    }
    return `<g stroke="var(--hedge)" stroke-width="1.5">${o}</g>`;
  };
  const SH = 'M-1-.55H-.45V-1H.5V-.7H1V.35H.7V.85H.1V1H-.7V.5H-1Z';
  const blk = (x, y, r, a) => `<path d="${SH}" transform="translate(${x} ${y}) scale(${r})" vector-effect="non-scaling-stroke" stroke-linejoin="round" ${a}/>`;
  const tx = (x, y, s, c = '', a = 'middle') => `<text x="${x}" y="${y}" class="${c}" text-anchor="${a}">${s}</text>`;
  const town = (x, y, r, n, part) => {
    const id = 'c' + uid++, box = part && `x="${x + part[0] * r}" y="${y + part[1] * r}" width="${part[2] * r}" height="${part[3] * r}"`;
    return blk(x, y, r, 'fill="var(--blue)" stroke="var(--blues)" stroke-width="2"')
      + (part ? `<clipPath id="${id}">${blk(x, y, r, '')}</clipPath><rect clip-path="url(#${id})" ${box} fill="var(--pink)" stroke="var(--pinks)" stroke-width="2.5"/><clipPath id="${id}b"><rect ${box}/></clipPath><g clip-path="url(#${id}b)">${blk(x, y, r, 'fill="none" stroke="var(--pinks)" stroke-width="2.5"')}</g>` : '')
      + (n ? tx(x, y + 6, n) : '');
  };
  const PK = 'fill="var(--pink)" fill-opacity=".8" stroke="var(--pinks)" stroke-width="2.5"';
  const spot = (x, y, r = 11) => `<circle cx="${x}" cy="${y}" r="${r}" fill="var(--pinks)" stroke="var(--hedge)" stroke-width="3"/>`;
  const dash = d => `<path d="${d}" fill="none" stroke="var(--pinks)" stroke-width="4" stroke-dasharray="9 6"/>`;
  const road = (d, w = 9, c = 'road', k = 'case') => `<path d="${d}" fill="none" stroke="var(--${k})" stroke-width="${w + 3}"/><path d="${d}" fill="none" stroke="var(--${c})" stroke-width="${w}"/>`;
  const broad = (d, w) => road(d, w, 'blue', 'blues');
  const at = (x, y, deg, d) => [x + d * Math.sin(deg * Math.PI / 180), y - d * Math.cos(deg * Math.PI / 180)];
  const sector = (x, y, a, b, r0, r1) => { const p = (d, r) => at(x, y, d, r).map(v => v.toFixed(1)).join(' '); return `M${p(a, r0)}L${p(a, r1)}A${r1} ${r1} 0 0 1 ${p(b, r1)}L${p(b, r0)}A${r0} ${r0} 0 0 0 ${p(a, r0)}Z`; };
  const map = (w, h, seed, body, label) => `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${label}">${quilt(w, h, seed)}${body}</svg>`;

  const S = 'M-10 40C50 20 80 120 130 100S200 40 230 70';
  const classes = {
    BETWEEN: () => `<path d="M50 62C90 66 130 66 172 76V112C130 106 90 104 50 98Z" ${PK}/>` + town(42, 80, 33) + town(178, 94, 33),
    OFFSET_ALONG: () => `<path d="${S}" fill="none" stroke="var(--water)" stroke-width="24"/>` + dash('M46 45C80 60 90 114 130 100S170 66 186 58') + `<rect x="36" y="18" width="20" height="50" fill="var(--blue)" stroke="var(--blues)" stroke-width="2.5"/>` + spot(186, 58, 13),
    OFFSET: () => { const p = at(136, 112, 325, 98); return dash(`M136 112L${p}`) + town(136, 112, 34) + spot(...p, 13); },
    NEAR: () => `<circle cx="110" cy="75" r="64" ${PK}/>` + town(110, 75, 28),
    ALONG: () => `<path d="M-10 36C60 20 100 126 230 92" fill="none" stroke="var(--pinks)" stroke-width="59"/><path d="M-10 36C60 20 100 126 230 92" fill="none" stroke="var(--pink)" stroke-width="54"/>` + broad('M-10 36C60 20 100 126 230 92', 16),
    IN: () => town(110, 75, 60, '', [.1, -1.1, 1.2, 2.2]),
    OTHER: () => { const i = 'x' + uid++; return `<defs><pattern id="${i}" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="4" height="12" fill="var(--pinks)" fill-opacity=".45"/></pattern><mask id="${i}m"><rect width="220" height="150" fill="#fff"/><circle cx="110" cy="75" r="56" fill="#000"/></mask></defs><rect width="220" height="150" fill="url(#${i})" mask="url(#${i}m)"/><circle cx="110" cy="75" r="56" fill="none" stroke="var(--pinks)" stroke-width="2.5" stroke-dasharray="7 6"/>` + town(110, 75, 28); }
  };
  const seeds = { BETWEEN: 41, OFFSET_ALONG: 42, OFFSET: 43, NEAR: 44, ALONG: 45, IN: 46, OTHER: 47 };
  const RD = 'M52 150C52 90 150 160 142 86S196 86 196 34';
  const pairs = {
    'northern Joplin': () => town(120, 100, 60, '', [-1.1, -1.1, 2.2, 1.05]) + tx(114, 130, 'Joplin'),
    'north of Joplin': () => `<path d="${sector(120, 132, -26, 26, 40, 124)}" ${PK}/>` + town(120, 136, 40, 'Joplin'),
    'within 10 km of Moore': () => `<circle cx="120" cy="92" r="80" ${PK}/>` + town(120, 92, 34, 'Moore'),
    '10 km from Moore': () => `<circle cx="120" cy="92" r="78" fill="none" stroke="var(--pink)" stroke-width="16"/><circle cx="120" cy="92" r="78" fill="none" stroke="var(--pinks)" stroke-width="3"/>` + dash('M120 92L188 53') + town(120, 92, 34, 'Moore'),
    '10 miles from Moore': () => road(RD, 8) + dash('M52 146L192 38') + town(54, 144, 34, 'Moore') + spot(196, 34),
    '10 miles by road from Moore': () => road(RD, 8) + dash(RD) + town(54, 144, 34, 'Moore') + spot(196, 34),
    'the west side of Moore': () => town(120, 92, 64, '', [-1.1, -1.1, 1.05, 2.2]) + tx(154, 98, 'Moore'),
    'the west side of Highway 69': () => `<path d="M108 -6C96 60 136 116 122 190H70C84 116 44 60 56 -6Z" ${PK}/>` + broad('M114 -6C102 60 142 116 128 190', 13) + tx(148, 80, 'Highway', 'b', 'start') + tx(148, 102, '69', 'b', 'start')
  };
  const combine = {
    all: () => { const id = 'k' + uid++; return `<rect x="116" y="0" width="88" height="190" fill="var(--pink)" fill-opacity=".6"/>` + broad('M160 0V190', 10) + `<ellipse cx="160" cy="54" rx="104" ry="27" fill="var(--pink)" fill-opacity=".6" stroke="var(--pinks)" stroke-width="2" stroke-dasharray="6 5"/><clipPath id="${id}"><rect x="116" y="0" width="88" height="190"/></clipPath><ellipse clip-path="url(#${id})" cx="160" cy="54" rx="104" ry="27" fill="var(--pinks)"/>` + town(160, 146, 32, 'Moore') + tx(212, 112, 'near I-35', 'p', 'start'); },
    any: () => `<path d="${sector(86, 132, -26, 26, 34, 112)}" ${PK}/>` + town(86, 136, 32, 'Moore') + `<circle cx="234" cy="100" r="62" ${PK}/>` + town(234, 100, 34, 'Norman') + tx(158, 60, 'or').replace('<text', '<text style="font-size:24px"')
  };
  const ln = (a, b) => `<path d="M${a} 30H${b}" stroke="var(--ink)" stroke-width="8"/>`, ring = (x, r = 21) => `<circle cx="${x}" cy="30" r="${r}" fill="var(--bg)" stroke="var(--ink)" stroke-width="2"/>`,
    dt = x => `<circle cx="${x}" cy="30" r="8.5" fill="var(--ink)"/>`, sq = x => `<rect x="${x - 7.5}" y="22.5" width="15" height="15" fill="var(--ink)"/>`;
  const roles = {
    start: ring(32) + ln(32, 140) + dt(32), on_path: ring(70) + ln(0, 140), end: ring(108) + ln(0, 108) + sq(108),
    start_and_end: ring(70, 28) + ln(56, 84) + dt(56) + sq(84),
    none: `<path d="M0 48H140" stroke="var(--ink)" stroke-width="8" opacity=".28"/>` + `<circle cx="70" cy="22" r="18" fill="var(--bg)" stroke="var(--ink)" stroke-width="2"/>`
  };
  return {
    cls: k => map(220, 150, seeds[k], classes[k](), k),
    pair: (k, i) => map(240, 184, 50 + i, pairs[k](), k),
    combine: k => map(320, 190, k === 'all' ? 23 : 31, combine[k](), k),
    role: k => `<svg viewBox="0 0 140 60" role="img" aria-label="${k}">${roles[k]}</svg>`
  };
})();
