/* VentureMate shared helpers: api, toast, theme, tilt, charts, illustrations, help assistant */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pkr = n => n == null ? '—' : 'PKR ' + Number(n).toLocaleString('en-US');

async function api(url, opts = {}) {
  const o = { headers: { 'Content-Type': 'application/json' }, ...opts };
  if (o.body && typeof o.body !== 'string') o.body = JSON.stringify(o.body);
  let r, d;
  try { r = await fetch(url, o); d = await r.json(); } catch { throw new Error('Server se connection nahi ho saka.'); }
  if (r.status === 401 && d.login) { location.href = '/login'; throw new Error(d.error); }
  if (!d.ok) throw new Error(d.error || 'Something went wrong.');
  return d;
}
function toast(msg, kind = '') {
  let t = $('#toast'); if (!t) { t = document.createElement('div'); t.id = 'toast'; document.body.append(t); }
  const d = document.createElement('div'); d.className = kind; d.textContent = msg; t.append(d); setTimeout(() => d.remove(), 3600);
}
async function busy(btn, fn) {
  const old = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spin"></span> Please wait…';
  try { return await fn(); } catch (e) { toast(e.message, 'bad'); } finally { btn.disabled = false; btn.innerHTML = old; }
}

/* themes */
const THEMES = { sunrise: ['#ff4f8b', '#7a4dff'], ocean: ['#00a6ff', '#3a5bff'], candy: ['#ff3d9a', '#ff8a00'] };
function setTheme(t) { document.documentElement.dataset.theme = t; try { localStorage.setItem('vm-theme', t) } catch { } }
try { setTheme(localStorage.getItem('vm-theme') || 'sunrise') } catch { }
function themeDots() {
  return `<div class="dots" title="Change theme">${Object.entries(THEMES).map(([k, [a, b]]) =>
    `<span onclick="setTheme('${k}')" title="${k}" style="background:linear-gradient(135deg,${a},${b})"></span>`).join('')}</div>`;
}

/* interactive: tilt cards + parallax layers */
function enhance(root = document) {
  $$('.tilt', root).forEach(el => {
    if (el._t) return; el._t = 1;
    el.addEventListener('mousemove', e => {
      const b = el.getBoundingClientRect(), x = (e.clientX - b.left) / b.width, y = (e.clientY - b.top) / b.height;
      el.style.transform = `perspective(700px) rotateX(${(.5 - y) * 8}deg) rotateY(${(x - .5) * 10}deg) translateY(-3px)`;
      el.style.setProperty('--mx', x * 100 + '%'); el.style.setProperty('--my', y * 100 + '%');
    });
    el.addEventListener('mouseleave', () => el.style.transform = '');
  });
  $$('.art', root).forEach(art => {
    if (art._p) return; art._p = 1;
    const hero = art.closest('.hero,.authart') || art;
    hero.addEventListener('mousemove', e => {
      const b = hero.getBoundingClientRect(), x = (e.clientX - b.left) / b.width - .5, y = (e.clientY - b.top) / b.height - .5;
      $$('.layer', art).forEach((l, i) => l.style.transform = `translate(${x * (14 + i * 14)}px,${y * (10 + i * 12)}px)`);
    });
  });
}
document.addEventListener('DOMContentLoaded', () => enhance());

/* inline SVG illustrations (no external images needed) */
const ART = {
  hero: `<svg viewBox="0 0 400 300"><g class="layer"><circle cx="200" cy="150" r="125" fill="#fff" opacity=".14"/><circle cx="200" cy="150" r="88" fill="#fff" opacity=".14"/></g>
  <g class="layer"><rect x="55" y="170" width="34" height="80" rx="8" fill="#ffd166"/><rect x="100" y="140" width="34" height="110" rx="8" fill="#06d6a0"/><rect x="145" y="105" width="34" height="145" rx="8" fill="#4cc9f0"/><path d="M50 150 L120 112 L170 128 L260 55" stroke="#fff" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M240 52 L262 54 L254 76" stroke="#fff" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g>
  <g class="layer float"><g transform="translate(290,70) rotate(35)"><path d="M0 -62 C26 -42 28 -6 18 26 L-18 26 C-28 -6 -26 -42 0 -62Z" fill="#fff"/><circle cx="0" cy="-20" r="10" fill="#4cc9f0"/><path d="M-18 14 L-38 40 L-14 30Z M18 14 L38 40 L14 30Z" fill="#ffd166"/><path d="M-8 30 Q0 70 8 30Z" fill="#ff9f1c"><animate attributeName="d" dur=".5s" repeatCount="indefinite" values="M-8 30 Q0 70 8 30Z;M-8 30 Q0 50 8 30Z;M-8 30 Q0 70 8 30Z"/></path></g></g>
  <g class="layer float d2"><circle cx="82" cy="70" r="24" fill="#ffd166"/><text x="82" y="79" text-anchor="middle" font-size="24" font-weight="800" fill="#b8690b">₨</text></g>
  <g class="layer float d3"><circle cx="330" cy="225" r="19" fill="#ffd166"/><text x="330" y="232" text-anchor="middle" font-size="19" font-weight="800" fill="#b8690b">₨</text></g>
  <g class="layer float d2"><path d="M335 120l5 11 12 2-9 8 2 12-10-6-10 6 2-12-9-8 12-2z" fill="#fff" opacity=".9"/></g></svg>`,
  bulb: `<svg viewBox="0 0 120 120"><circle cx="60" cy="52" r="34" fill="#ffd166"><animate attributeName="opacity" values="1;.75;1" dur="2s" repeatCount="indefinite"/></circle><rect x="45" y="84" width="30" height="16" rx="5" fill="#8d8aa8"/><path d="M48 106h24" stroke="#8d8aa8" stroke-width="6" stroke-linecap="round"/><path d="M50 56l10 10 10-10" stroke="#fff" stroke-width="4" fill="none" stroke-linecap="round"/></svg>`,
  wallet: `<svg viewBox="0 0 120 120"><rect x="14" y="34" width="92" height="64" rx="14" fill="#7a4dff"/><rect x="14" y="26" width="76" height="20" rx="8" fill="#ff4f8b"/><circle cx="86" cy="66" r="10" fill="#ffd166"/><g class="float"><circle cx="40" cy="20" r="11" fill="#ffd166"/><text x="40" y="25" text-anchor="middle" font-size="13" font-weight="800" fill="#b8690b">₨</text></g></svg>`,
  chart: `<svg viewBox="0 0 120 120"><rect x="14" y="66" width="20" height="40" rx="6" fill="#4cc9f0"/><rect x="42" y="46" width="20" height="60" rx="6" fill="#06d6a0"/><rect x="70" y="26" width="20" height="80" rx="6" fill="#ffb703"/><path d="M14 54 L50 34 L84 18" stroke="#ff4f8b" stroke-width="5" fill="none" stroke-linecap="round"><animate attributeName="stroke-dasharray" values="0 140;140 0" dur="2.4s" repeatCount="indefinite"/></path></svg>`,
  chat: `<svg viewBox="0 0 120 120"><rect x="12" y="18" width="80" height="54" rx="18" fill="#00b8f0"/><path d="M30 72 L28 98 L54 72Z" fill="#00b8f0"/><circle cx="36" cy="45" r="5" fill="#fff"><animate attributeName="cy" values="45;40;45" dur="1s" repeatCount="indefinite"/></circle><circle cx="52" cy="45" r="5" fill="#fff"><animate attributeName="cy" values="45;40;45" dur="1s" begin=".2s" repeatCount="indefinite"/></circle><circle cx="68" cy="45" r="5" fill="#fff"><animate attributeName="cy" values="45;40;45" dur="1s" begin=".4s" repeatCount="indefinite"/></circle><rect x="62" y="62" width="46" height="34" rx="14" fill="#ff4f8b"/></svg>`,
  empty: `<svg viewBox="0 0 120 90"><circle cx="60" cy="45" r="34" fill="#efe9ff"/><path d="M42 50 Q60 30 78 50" stroke="#7a4dff" stroke-width="5" fill="none" stroke-linecap="round"/><circle cx="48" cy="38" r="4" fill="#7a4dff"/><circle cx="72" cy="38" r="4" fill="#7a4dff"/></svg>`
};
const emptyBox = t => `<div class="empty">${ART.empty}<div>${esc(t)}</div></div>`;

/* tiny SVG charts */
function spark(vals, color = 'var(--c2)') {
  vals = (vals || []).filter(v => v != null); if (vals.length < 2) return '<svg viewBox="0 0 100 40"></svg>';
  const mn = Math.min(...vals), mx = Math.max(...vals), r = mx - mn || 1;
  const pts = vals.map((v, i) => [i / (vals.length - 1) * 100, 34 - (v - mn) / r * 28]);
  const d = pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ');
  const id = 'g' + Math.random().toString(36).slice(2, 7);
  return `<svg viewBox="0 0 100 40" preserveAspectRatio="none"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color}" stop-opacity=".35"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs><path d="${d} L100 40 L0 40Z" fill="url(#${id})"/><path d="${d}" stroke="${color}" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/><circle cx="${pts.at(-1)[0]}" cy="${pts.at(-1)[1]}" r="3" fill="${color}"/></svg>`;
}
function lineChart(labels, series, h = 240) { // series: [{name,color,data,forecast}]
  const W = 640, P = { l: 44, r: 14, t: 14, b: 30 };
  const all = series.flatMap(s => s.data.filter(v => v != null)); if (!all.length) return emptyBox('No data yet');
  const mn = Math.min(...all), mx = Math.max(...all), pad = (mx - mn || 1) * .15, lo = mn - pad, hi = mx + pad;
  const x = i => P.l + i / Math.max(labels.length - 1, 1) * (W - P.l - P.r), y = v => h - P.b - (v - lo) / (hi - lo) * (h - P.t - P.b);
  let g = '';
  for (let i = 0; i <= 4; i++) { const v = lo + (hi - lo) * i / 4, yy = y(v); g += `<line x1="${P.l}" x2="${W - P.r}" y1="${yy}" y2="${yy}" stroke="#eee7f7"/><text x="${P.l - 6}" y="${yy + 4}" text-anchor="end" font-size="11" fill="#8d8aa8">${v >= 100 ? Math.round(v) : v.toFixed(1)}</text>`; }
  labels.forEach((l, i) => g += `<text x="${x(i)}" y="${h - 8}" text-anchor="middle" font-size="11" fill="#8d8aa8">${esc(l)}</text>`);
  series.forEach(s => {
    const pts = s.data.map((v, i) => v == null ? null : [x(i), y(v)]).filter(Boolean); if (!pts.length) return;
    const d = pts.map((p, i) => (i ? 'L' : 'M') + p[0] + ' ' + p[1]).join(' ');
    g += `<path d="${d}" stroke="${s.color}" stroke-width="3.5" fill="none" stroke-linecap="round" stroke-linejoin="round" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"><animate attributeName="stroke-dashoffset" from="1" to="0" dur="1s" fill="freeze"/></path>`;
    s.data.forEach((v, i) => { if (v != null) g += `<circle cx="${x(i)}" cy="${y(v)}" r="${s.forecast && i === s.data.length - 1 ? 6 : 4.5}" fill="${s.forecast && i === s.data.length - 1 ? '#fff' : s.color}" stroke="${s.color}" stroke-width="3"><title>${esc(s.name)}: ${v}</title></circle>`; });
  });
  return `<svg viewBox="0 0 ${W} ${h}" style="width:100%;height:auto">${g}</svg><div class="chips" style="margin-top:6px">${series.map(s => `<span class="tag" style="background:${s.color}22;color:${s.color}">● ${esc(s.name)}</span>`).join('')}</div>`;
}
function donut(items, size = 170) {
  const tot = items.reduce((a, b) => a + b.amount, 0); if (!tot) return emptyBox('No expenses yet');
  const cols = ['#ff4f8b', '#7a4dff', '#00b8f0', '#ffb703', '#12cf9a', '#ff7a45', '#9b5cff', '#2bd97c']; let a0 = -Math.PI / 2, paths = '';
  const R = 60, r = 38, c = 80;
  items.slice(0, 8).forEach((it, i) => {
    const a1 = a0 + it.amount / tot * Math.PI * 2 - .001, big = a1 - a0 > Math.PI ? 1 : 0, P = (R_, a) => `${c + R_ * Math.cos(a)} ${c + R_ * Math.sin(a)}`;
    paths += `<path d="M${P(R, a0)} A${R} ${R} 0 ${big} 1 ${P(R, a1)} L${P(r, a1)} A${r} ${r} 0 ${big} 0 ${P(r, a0)}Z" fill="${cols[i % 8]}"><title>${esc(it.category)}: ${pkr(it.amount)}</title></path>`; a0 = a1 + .001;
  });
  return `<div style="display:flex;gap:16px;align-items:center;flex-wrap:wrap"><svg viewBox="0 0 160 160" width="${size}" height="${size}">${paths}<text x="80" y="78" text-anchor="middle" font-size="9" fill="#8d8aa8">Spent</text><text x="80" y="92" text-anchor="middle" font-size="11" font-weight="700" fill="#2a2347">${tot.toLocaleString()}</text></svg>
  <div style="flex:1;min-width:140px">${items.slice(0, 8).map((it, i) => `<div style="display:flex;gap:8px;align-items:center;font-size:.85rem;margin:4px 0"><i style="width:11px;height:11px;border-radius:4px;background:${cols[i % 8]}"></i><span style="flex:1">${esc(it.category)}</span><b>${it.amount.toLocaleString()}</b></div>`).join('')}</div></div>`;
}
function ring(score) {
  const c = 2 * Math.PI * 38, v = Math.max(0, Math.min(100, score || 0));
  return `<div class="score"><svg viewBox="0 0 92 92"><circle cx="46" cy="46" r="38" stroke="#eee7f7" stroke-width="9" fill="none"/><circle cx="46" cy="46" r="38" stroke="url(#sg)" stroke-width="9" fill="none" stroke-linecap="round" stroke-dasharray="${c}" stroke-dashoffset="${c}" transform="rotate(-90 46 46)"><animate attributeName="stroke-dashoffset" from="${c}" to="${c * (1 - v / 100)}" dur="1.2s" fill="freeze"/></circle><defs><linearGradient id="sg"><stop offset="0" stop-color="#ff4f8b"/><stop offset="1" stop-color="#7a4dff"/></linearGradient></defs></svg><b>${v}</b></div>`;
}

/* floating AI help assistant */
function initHelp() {
  document.body.insertAdjacentHTML('beforeend', `
  <div id="helpHint">👋 Koi masla hai? Main help kar sakta hoon!</div>
  <button id="helpFab" aria-label="Open help assistant">💬</button>
  <div id="helpPanel" role="dialog" aria-label="AI help assistant"><header><div><b>🤖 VentureMate Help</b><div style="font-size:.76rem;opacity:.9">Ask about any problem on the site</div></div><button class="btn sm ghost" id="helpX" style="padding:4px 10px">✕</button></header>
  <div class="chatbox" id="helpLog"></div>
  <div class="chips" style="padding:0 12px 10px">${['Gemini not working', 'How to add budget?', 'Forecast not showing', 'MongoDB error', 'Change password'].map(t => `<button class="chip" data-q="${t}">${t}</button>`).join('')}</div>
  <div class="foot"><input id="helpIn" placeholder="Type your problem…" maxlength="500"><button class="btn sm" id="helpGo">Send</button></div></div>`);
  const log = $('#helpLog'), panel = $('#helpPanel');
  const add = (t, c) => { const d = document.createElement('div'); d.className = 'msg ' + c; d.textContent = t; log.append(d); log.scrollTop = 1e9; return d; };
  add('Salam! Main VentureMate ka AI helper hoon. Website mein koi bhi masla ho, yahan likhein ya neeche se choose karein.', 'ai');
  const hint = $('#helpHint'); setTimeout(() => { if (!panel.classList.contains('open')) hint.style.display = 'block'; }, 6000); setTimeout(() => hint.style.display = 'none', 16000);
  $('#helpFab').onclick = () => { panel.classList.toggle('open'); hint.style.display = 'none'; if (panel.classList.contains('open')) $('#helpIn').focus(); };
  $('#helpX').onclick = () => panel.classList.remove('open');
  async function send(q) {
    q = (q || '').trim(); if (!q) return; add(q, 'me'); $('#helpIn').value = '';
    const t = add('', 'ai typing'); t.innerHTML = '<i></i><i></i><i></i>';
    try { const d = await api('/api/chat', { method: 'POST', body: { message: `[Page: ${location.pathname}${document.querySelector('section.on')?.id ? ' / ' + document.querySelector('section.on').id : ''}] ${q}`, mode: 'help' } }); t.className = 'msg ai'; t.textContent = d.reply; }
    catch (e) { t.className = 'msg ai'; t.textContent = '⚠️ ' + e.message + ' — Agar masla barqarar rahe to admin se rabta karein.'; }
    log.scrollTop = 1e9;
  }
  $('#helpGo').onclick = () => send($('#helpIn').value); $('#helpIn').onkeydown = e => { if (e.key === 'Enter') send(e.target.value); };
  $$('#helpPanel [data-q]').forEach(b => b.onclick = () => send(b.dataset.q));
}
async function logout() { await api('/api/auth/logout', { method: 'POST' }); location.href = '/login'; }
