// Charts for The Return on Thinking. Plain SVG at the size of the page, redrawn when the page
// is resized, so type is always 14 px. Orange is AI today; everything else is ink or grey.
const INK = '#141414', GREY = '#666a6d', LIGHT = '#dedfdb', ORANGE = '#ee7a3c', PAGE = '#ffffff';
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const bn = v => '$' + Math.round(v / 1e9).toLocaleString('en-GB') + 'bn';
const times = v => '×' + v.toFixed(2);
const pct = v => Math.round(v * 100) + '%';
const byId = id => document.getElementById(id);
const day = iso => new Date(iso + 'T00:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
const month = iso => new Date(iso + 'T00:00:00Z').toLocaleDateString('en-GB', { month: 'short', year: 'numeric', timeZone: 'UTC' });
const quarter = q => q.replace(/^(\d{4})-Q(\d)$/, 'Q$2 $1');
const STAGE = { hedge: 'hedge', speculative: 'speculative', ponzi: 'Ponzi' };
const NAMES = { MSFT: 'Microsoft', GOOGL: 'Alphabet', AMZN: 'Amazon', META: 'Meta', ORCL: 'Oracle', NBIS: 'Nebius', CRWV: 'CoreWeave', IREN: 'IREN', APLD: 'Applied Digital', NVDA: 'Nvidia', AMD: 'AMD' };
const stage = s => STAGE[s] || s;
const load = name => fetch('data/' + name + '.json?t=' + Date.now()).then(r => { if (!r.ok) throw new Error(name + ' ' + r.status); return r.json(); });

const line = (x1, y1, x2, y2, o = '') => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${INK}" ${o}/>`;
const text = (x, y, s, o = '') => `<text x="${x}" y="${y}" font-size="14" fill="${INK}" ${o}>${esc(s)}</text>`;
const path = (pts, o = '') => `<path d="${pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('')}" fill="none" ${o}/>`;

// Draw into an element now and whenever its width changes. fn(width) returns { h, body }.
function draw(el, alt, fn) {
  if (typeof el === 'string') el = byId(el);
  el.classList.add('chart');
  let last = 0;
  const go = () => {
    const w = Math.round(el.clientWidth);
    if (!w || w === last) return;
    last = w;
    const { h, body } = fn(w);
    el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(alt)}">${body}</svg>`;
  };
  go();
  new ResizeObserver(go).observe(el);
}

// One series over time: the line, its first and last values, the dates below.
function series(el, points, alt, fmt, h = 150) {
  if (!points || !points.length) { (typeof el === 'string' ? byId(el) : el).textContent = 'No data yet.'; return; }
  const v = points.map(p => +p.value), max = Math.max(...v), n = points.length;
  draw(el, `${alt}: ${fmt(v[0])} in ${month(points[0].date)}, ${fmt(v[n - 1])} in ${month(points[n - 1].date)}`, w => {
    const x = i => 6 + (w - 12) * i / Math.max(n - 1, 1), y = q => h - 26 - (h - 64) * q / max;
    const end = [x(n - 1), y(v[n - 1])];
    return { h, body: line(0, h - 26, w, h - 26)
      + path(v.map((q, i) => [x(i), y(q)]), `stroke="${INK}" stroke-width="2"`)
      + `<circle cx="${end[0]}" cy="${end[1]}" r="4" fill="${INK}"/>`
      + (n > 1 ? text(0, y(v[0]) - 12, fmt(v[0])) : '')
      + text(w, Math.min(...v.slice(-Math.ceil(n * 0.12)).map(y)) - 12, fmt(v[n - 1]), 'text-anchor="end" font-weight="600"')
      + (n > 1 ? text(0, h - 6, month(points[0].date)) : '')
      + text(w, h - 6, month(points[n - 1].date), 'text-anchor="end"') };
  });
}

// Bars on one scale, the label above each.
function bars(el, rows, alt) {
  const max = Math.max(...rows.map(r => r.value));
  draw(el, alt, w => ({ h: rows.length * 68 - 12, body: rows.map((r, i) => {
    const y = i * 68;
    return text(0, y + 14, r.label) + text(w, y + 14, r.text, 'text-anchor="end" font-weight="600"')
      + `<rect x="0" y="${y + 24}" width="${(w * r.value / max).toFixed(1)}" height="28" fill="${r.colour || INK}"/>`;
  }).join('') }));
}

// The map: earnings across, value to the world up. Past booms as grey areas, AI as the orange path.
function boomMap(el, dials, map, tj) {
  const cp = dials.earnings_cp.cp_mid, cs = dials.benefit_cs.cs.mid, booms = map.historical_booms || [];
  const trail = ((tj && tj.series) || []).map(p => [p.cp[1], p.cs10[1]]);
  const xmax = 1.3, ymax = Math.max(3.2, cs.h30 + 0.3, ...booms.map(b => b.cs[1]));
  const alt = `AI in ${quarter(dials.quarter)}: earnings cover ${times(cp)} of the cost, benefit ${times(cs.h10)} over ten years and ${times(cs.h30)} over thirty. `
    + booms.map(b => `${b.name}: earnings ${b.cp[0]} to ${b.cp[1]}, benefit ${b.cs[0]} to ${b.cs[1]}`).join('. ');
  draw(el, alt, w => {
    const small = w < 560, h = small ? 560 : 580, L = 30, R = 8, T = 34, B = 52;
    const x = v => L + (w - L - R) * v / xmax, y = v => h - B - (h - T - B) * v / ymax;
    let s = '';
    for (const b of booms) {
      const x0 = x(b.cp[0]), y1 = y(b.cs[1]), bw = x(b.cp[1]) - x0, bh = y(b.cs[0]) - y1;
      s += `<rect x="${x0}" y="${y1}" width="${bw}" height="${bh}" fill="${LIGHT}" fill-opacity=".75" stroke="${PAGE}" stroke-width="2"/>`;
    }
    s += line(x(1), T, x(1), h - B, 'stroke-dasharray="2 4"') + line(L, y(1), w - R, y(1), 'stroke-dasharray="2 4"');
    for (const b of booms) {
      const x0 = x(b.cp[0]), x1 = x(b.cp[1]), y0 = y(b.cs[0]), y1 = y(b.cs[1]), dx = x1 - x0, dy = y1 - y0;
      const a = [x0 + .2 * dx, y0 + .14 * dy], z = [x1 - .2 * dx, y1 - .22 * dy], t = Math.atan2(z[1] - a[1], z[0] - a[0]);
      const wing = q => [z[0] - 10 * Math.cos(t + q), z[1] - 10 * Math.sin(t + q)];
      s += path([a, z], `stroke="${GREY}" stroke-width="1.5"`) + path([wing(.45), z, wing(-.45)], `stroke="${GREY}" stroke-width="1.5"`);
      const right = b.cp[1] > 1.1;
      (small ? b.name.replace(' & ', ' &|').split('|') : [b.name]).forEach((t, i) => {
        s += text(right ? x1 - 6 : x0 + 6, y1 + 18 + 16 * i, t, (right ? 'text-anchor="end"' : '') + ' style="stroke:none"');
      });
    }
    s += line(L, h - B, w - R, h - B) + line(L, T, L, h - B);
    for (const v of [0, .5, 1]) s += text(x(v), h - B + 20, v, 'text-anchor="middle"');
    for (let v = 1; v < ymax; v++) s += text(L - 8, y(v) + 5, v, 'text-anchor="end"');
    s += text(0, 16, small ? 'Value to the world ÷ cost' : 'Value to the world, divided by cost') + text(w - R, h - 8, small ? 'Earnings ÷ cost' : 'Earnings, divided by cost', 'text-anchor="end"');
    if (!small) s += text(x(1) + 8, h - B - 12, 'Pays its owners') + text(w - R, y(1) - 8, 'Pays the world', 'text-anchor="end"');
    if (trail.length > 1) {
      s += path(trail.map(p => [x(p[0]), y(p[1])]), `stroke="${ORANGE}" stroke-width="3" stroke-linejoin="round"`)
        + trail.map(p => `<circle cx="${x(p[0])}" cy="${y(p[1])}" r="3" fill="${ORANGE}"/>`).join('')
        + (small ? '' : text(x(trail[0][0]) + 10, y(trail[0][1]) + 5, quarter(tj.series[0].quarter)));
    }
    s += `<line x1="${x(cp)}" y1="${y(cs.h10)}" x2="${x(cp)}" y2="${y(cs.h30)}" stroke="${ORANGE}" stroke-width="2" stroke-dasharray="2 4"/>`
      + `<circle cx="${x(cp)}" cy="${y(cs.h30)}" r="5" fill="${PAGE}" stroke="${ORANGE}" stroke-width="2.5"/>`
      + text(x(cp) + 12, y(cs.h30) - 8, 'counting 30 years')
      + `<circle cx="${x(cp)}" cy="${y(cs.h10)}" r="9" fill="${ORANGE}"/>`
      + text(x(cp) + 16, y(cs.h10) + 5, 'AI, ' + quarter(dials.quarter), 'font-weight="600"');
    return { h, body: s };
  });
}

// One of the three trajectories, with the revision band, the called moves and the open last point.
function trajectory(el, S, key, band, label, fmt, ref) {
  const v = S.map(p => Array.isArray(p[key]) ? p[key][1] : p[key]), n = v.length;
  const max = Math.max(...v.map(q => q * (1 + band)), ref || 0) * 1.1;
  draw(el, `${label}: ${fmt(v[0])} in ${quarter(S[0].quarter)}, ${fmt(v[n - 1])} in ${quarter(S[n - 1].quarter)}`, w => {
    const h = 230, x = i => 8 + (w - 16) * i / (n - 1), y = q => h - 28 - (h - 60) * q / max;
    let s = `<path d="${v.map((q, i) => (i ? 'L' : 'M') + x(i) + ' ' + y(q * (1 + band))).join('')}${v.map((q, i) => 'L' + x(i) + ' ' + y(q * (1 - band))).reverse().join('')}Z" fill="${LIGHT}"/>`;
    if (ref) s += line(0, y(ref), w, y(ref), 'stroke-dasharray="2 4"') + text(0, y(ref) - 7, 'covers the cost');
    s += line(0, h - 28, w, h - 28) + path(v.map((q, i) => [x(i), y(q)]), `stroke="${INK}" stroke-width="2.5"`);
    S.forEach((p, i) => {
      const c = (p.calls || {})[key];
      if (c) { const d = c === 'up' ? -1 : 1, cy = y(v[i]) + (d < 0 ? -12 : 12);
        s += `<path d="M${x(i) - 6} ${cy}L${x(i) + 6} ${cy}L${x(i)} ${cy + 10 * d}Z" fill="${INK}"/>`; }
    });
    s += `<circle cx="${x(n - 1)}" cy="${y(v[n - 1])}" r="5" fill="${PAGE}" stroke="${INK}" stroke-width="2.5"/>`;
    s += text(0, h - 8, quarter(S[0].quarter)) + text(w, h - 8, quarter(S[n - 1].quarter), 'text-anchor="end"');
    return { h, body: s };
  });
}

// Fragility on its scale from hedge to Ponzi.
function scale(el, F) {
  draw(el, `Fragility ${pct(F)} on a scale where 33% marks speculative and 75% marks Ponzi`, w => {
    const at = v => w * v, cx = Math.max(8, Math.min(w - 8, at(F)));
    return { h: 62, body: `<rect x="0" y="12" width="${w}" height="12" fill="${LIGHT}"/>`
      + line(at(.33), 6, at(.33), 30) + line(at(.75), 6, at(.75), 30)
      + `<circle cx="${cx}" cy="18" r="9" fill="${ORANGE}"/>`
      + text(0, 50, 'Hedge') + text(at(.33), 50, 'Speculative') + text(at(.75), 50, 'Ponzi') };
  });
}

const failed = e => { console.error(e); const m = byId('meta'); if (m) m.textContent = 'The data could not be loaded. Please reload the page.'; };
