/* VentureMate user panel */
const today = new Date().toISOString().slice(0, 10), thisMonth = today.slice(0, 7);
let lastIdea = null, ideasCache = [];
$('#dots').innerHTML = themeDots(); $('#heroArt').innerHTML = ART.hero + '<div class="orbit"><span style="left:50%;top:0;margin:-12px 0 0 -42px">✦ Innovation</span><span style="left:100%;top:50%;margin:-12px 0 0 -48px">✦ Technology</span><span style="left:50%;top:100%;margin:-12px 0 0 -36px">✦ Strategy</span><span style="left:0;top:50%;margin:-12px 0 0 -30px">✦ Growth</span></div>'; initHelp();

/* navigation */
function go(p) {
  $$('section.page').forEach(s => s.classList.toggle('on', s.id === p));
  $$('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.p === p));
  scrollTo({ top: 0, behavior: 'smooth' });
  ({ dash: loadDash, launch: loadLaunch, ideas: loadIdeas, budget: loadBudget, market: loadMarket })[p]?.();
}
$$('#tabs button').forEach(b => b.onclick = () => go(b.dataset.p));
document.addEventListener('click', e => { const g = e.target.closest('[data-go]'); if (g) go(g.dataset.go); if (!e.target.closest('#menu,#av')) $('#menu').classList.remove('open'); });
$('#av').onclick = () => $('#menu').classList.toggle('open');
$('#mProfile').onclick = () => { $('#menu').classList.remove('open'); $('#profModal').classList.add('open'); };
$('#pClose').onclick = () => $('#profModal').classList.remove('open');
$('#pSave').onclick = e => busy(e.target, async () => {
  await api('/api/auth/profile', { method: 'POST', body: { name: $('#pName').value, old_password: $('#pOld').value, new_password: $('#pNew').value } });
  toast('Profile updated ✅', 'good'); setTimeout(() => location.reload(), 700);
});

/* ---------- dashboard ---------- */
const arrow = t => t === 'rising' ? ['up', '▲ Rising'] : t === 'falling' ? ['down', '▼ Cooling'] : t === 'new' ? ['new', '✦ New'] : ['stable', '● Stable'];
async function loadDash() {
  const d = await api('/api/dashboard').catch(e => (toast(e.message, 'bad'), null)); if (!d) return;
  const f = d.finance;
  $('#kpis').innerHTML = [
    ['💰', 'Income this month', pkr(f.income), 'var(--grad2)'], ['🧾', 'Expenses', pkr(f.expenses), 'var(--grad3)'],
    ['🎯', f.target ? 'Budget left' : 'Budget target', f.target ? pkr(f.remaining) : 'Not set', 'var(--grad)'],
    ['💡', 'Saved ideas', d.ideas + (d.best_idea ? ` · best ${d.best_idea.score}/100` : ''), 'linear-gradient(135deg,#ffb703,#ff7a45)']
  ].map(k => `<div class="card kpi tilt"><div class="ic" style="background:${k[3]}">${k[0]}</div><div><small>${k[1]}</small><b>${esc(k[2])}</b></div></div>`).join('');
  const pct = f.target ? Math.min(100, Math.round((f.expenses + f.planned) / f.target * 100)) : 0;
  $('#bLbl').textContent = f.target ? `${pct}% of ${pkr(f.target)} budget used (expenses + planned)` : 'Set a monthly target in Budget to see progress.';
  $('#bBar').style.width = pct + '%'; $('#dDonut').innerHTML = donut(f.categories);
  // ticker
  const items = [...d.updates.map(u => `${esc(u.emoji || '📈')} <b>${esc(u.title)}</b> <span class="tag ${u.direction}">${u.direction === 'up' ? '▲' : u.direction === 'down' ? '▼' : '●'} ${esc(u.segment || '')}</span>`),
  ...d.movers.slice(0, 6).map(m => `📊 <b>${esc(m.segment)}</b> demand ${m.demand}/5 <span class="tag ${arrow(m.trend)[0]}">${arrow(m.trend)[1]}</span>`)];
  $('#ticker').hidden = !items.length; $('#tickerIn').innerHTML = [...items, ...items].map(i => `<span>${i}</span>`).join('');
  // movers
  $('#movers').innerHTML = d.movers.length ? d.movers.slice(0, 9).map(m => {
    const [cls, lbl] = arrow(m.trend), col = cls === 'up' ? '#12cf9a' : cls === 'down' ? '#ff4f6d' : '#ffb703';
    return `<div class="card mover tilt"><div class="top"><div><h4>${esc(m.segment.replace(' (fictional)', ''))}${m.fictional ? '<span class="fiction">fictional demo</span>' : ''}</h4><div class="sub">Demand ${m.demand}/5${m.demand_change != null ? ` (${m.demand_change > 0 ? '+' : ''}${m.demand_change})` : ''}</div></div><span class="tag ${cls}">${lbl}</span></div>
    <div class="big">${m.price ? pkr(m.price) : '—'} ${m.price_change_pct != null ? `<small class="tag ${m.price_change_pct >= 0 ? 'up' : 'down'}">${m.price_change_pct > 0 ? '+' : ''}${m.price_change_pct}%</small>` : ''}</div>
    ${spark(m.demand_series, col)}<div class="sub" style="font-size:.78rem">${m.forecast_demand != null ? `🔮 Next month forecast: demand ${m.forecast_demand}/5${m.forecast_price ? ', ' + pkr(Math.round(m.forecast_price)) : ''}` : `Based on ${m.months} month(s) — need 3+ for a forecast`}</div></div>`;
  }).join('') : `<div class="card" style="grid-column:1/-1">${emptyBox('No market data yet — add observations or load the fictional demo in Market & ML.')}</div>`;
  $('#updates').innerHTML = d.updates.length ? d.updates.slice(0, 5).map(u => `<div class="upd"><div class="em">${esc(u.emoji || '📈')}</div><div><b>${esc(u.title)} <span class="tag ${u.direction}">${u.direction}</span></b><span class="sub">${esc(u.note || '')} ${u.segment ? '· ' + esc(u.segment) : ''}</span></div></div>`).join('') : emptyBox('No team updates yet.');
  $('#feat').innerHTML = [['bulb', 'Generate a plan', 'AI plan with costs, risks & a 4-week action plan.', 'plan'], ['wallet', 'Track your budget', 'Know where every rupee goes.', 'budget'], ['chat', 'Ask the advisor', 'Friendly Roman Urdu business advice.', 'advisor']]
    .map(c => `<div class="card tilt" style="cursor:pointer;text-align:center" data-go="${c[3]}"><div style="width:110px;margin:0 auto">${ART[c[0]]}</div><h3 style="margin:8px 0 4px">${c[1]}</h3><div class="sub">${c[2]}</div></div>`).join('');
  enhance();
}

/* ---------- plan generator ---------- */
function ideaHTML(i, saved) {
  const costs = (i.cost_estimate || []).map(c => `<tr><td>${esc(c.item)}</td><td style="text-align:right">${pkr(c.amount)}</td></tr>`).join('');
  return `<div class="card"><div style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">${ring(i.score)}<div style="flex:1;min-width:220px"><span class="tag up">${esc(i.category)}</span><h2 style="margin:6px 0">${esc(i.name)}</h2><div class="sub">${esc(i.score_explanation)}</div></div>
  <div style="display:flex;gap:8px;flex-wrap:wrap">${saved ? '' : '<button class="btn" id="saveIdea">💾 Save idea</button>'}<button class="btn alt" id="impCost">⬇️ Import costs to budget</button></div></div></div>
  <div class="grid g2" style="margin-top:18px"><div class="card"><h3>🎯 Problem &amp; audience</h3><p>${esc(i.problem)}</p><p style="margin-top:8px"><b>Audience:</b> ${esc(i.audience)}</p><h3 style="margin-top:14px">✅ Solution</h3><p>${esc(i.solution)}</p></div>
  <div class="card"><h3>💸 Startup costs <span class="tag stable">${esc(i.cost_total)}</span></h3><table><tbody>${costs}</tbody></table></div>
  <div class="card"><h3>⚠️ Risks</h3><ul class="clean">${(i.risks || []).map(r => `<li>${esc(r)}</li>`).join('')}</ul></div>
  <div class="card"><h3>🗓️ 4-week action plan</h3><ul class="clean">${(i.action_plan || []).map(r => `<li>${esc(r)}</li>`).join('')}</ul></div></div>
  <div class="card" style="margin-top:18px"><h3>📘 Full plan</h3><div class="pre">${esc(i.detailed_desc)}</div></div>`;
}
function bindIdea(i, saved) {
  if ($('#saveIdea')) $('#saveIdea').onclick = e => busy(e.target, async () => { await api('/api/ideas', { method: 'POST', body: i }); toast('Idea saved 🎉', 'good'); e.target.remove(); });
  $('#impCost').onclick = e => busy(e.target, async () => {
    for (const c of (i.cost_estimate || [])) if (c.amount > 0) await api('/api/finance', { method: 'POST', body: { entry_type: 'planned', category: String(c.item).slice(0, 60), amount: c.amount, entry_date: today, note: 'Imported from plan: ' + i.name } });
    toast('Costs added as planned entries ✅', 'good');
  });
}
$('#gGo').onclick = e => busy(e.target, async () => {
  $('#planOut').innerHTML = `<div class="card"><div class="empty"><div style="width:90px;margin:auto">${ART.bulb}</div>Gemini is crafting your plan… (up to a minute)</div></div>`;
  try {
    const d = await api('/api/generate', { method: 'POST', body: { budget: $('#gBudget').value, city: $('#gCity').value, timeAvailable: $('#gTime').value, skills: $('#gSkills').value, interests: $('#gInt').value, target_market: $('#gMarket').value, resources: $('#gRes').value } });
    lastIdea = d.idea; $('#planOut').innerHTML = ideaHTML(lastIdea, false); bindIdea(lastIdea, false); $('#planOut').scrollIntoView({ behavior: 'smooth' });
  } catch (err) { $('#planOut').innerHTML = ''; throw err; }
});

/* ---------- ideas ---------- */
async function loadIdeas() {
  const d = await api('/api/ideas').catch(e => (toast(e.message, 'bad'), null)); if (!d) return; ideasCache = d.ideas; $('#ideaView').innerHTML = '';
  $('#ideaList').innerHTML = d.ideas.length ? d.ideas.map((i, n) => `<div class="card tilt"><div style="display:flex;gap:14px;align-items:center">${ring(i.score)}<div style="flex:1"><span class="tag up">${esc(i.category)}</span><h3 style="margin:4px 0">${esc(i.name)}</h3><div class="sub">${esc(i.budget)} · ${esc(i.cost_total)}</div></div></div>
   <div class="chips" style="margin-top:12px"><button class="btn sm" data-v="${n}">View plan</button><button class="btn sm danger" data-d="${i.id}">Delete</button></div></div>`).join('') : `<div class="card" style="grid-column:1/-1">${emptyBox('No saved ideas yet. Generate one in the Plan tab!')}</div>`;
  $$('#ideaList [data-v]').forEach(b => b.onclick = () => { const i = ideasCache[b.dataset.v]; $('#ideaView').innerHTML = ideaHTML(i, true); bindIdea(i, true); $('#ideaView').scrollIntoView({ behavior: 'smooth' }); });
  $$('#ideaList [data-d]').forEach(b => b.onclick = async () => { if (confirm('Delete this idea?')) { await api('/api/ideas/' + b.dataset.d, { method: 'DELETE' }); loadIdeas(); } });
  enhance();
}

/* ---------- budget ---------- */
$('#bMonth').value = thisMonth; $('#eDate').value = today; $('#oDate').value = today;
$('#bMonth').onchange = loadBudget;
async function loadBudget() { try { renderBudget(await api('/api/finance?month=' + $('#bMonth').value)); } catch (e) { toast(e.message, 'bad'); } }
function renderBudget(f) {
  $('#bKpis').innerHTML = [['💰', 'Income', pkr(f.income), 'var(--grad2)'], ['🧾', 'Expenses', pkr(f.expenses), 'var(--grad3)'], ['🗓️', 'Planned costs', pkr(f.planned), 'var(--grad)'], ['⚖️', 'Cash difference', pkr(f.balance), 'linear-gradient(135deg,#ffb703,#ff7a45)']]
    .map(k => `<div class="card kpi tilt"><div class="ic" style="background:${k[3]}">${k[0]}</div><div><small>${k[1]}</small><b>${esc(k[2])}</b></div></div>`).join('');
  $('#tAmt').value = f.target || ''; $('#bDonut').innerHTML = donut(f.categories);
  $('#eBody').innerHTML = f.entries.length ? f.entries.map(e => `<tr><td>${esc(e.entry_date)}</td><td><span class="tag ${e.entry_type === 'income' ? 'up' : e.entry_type === 'expense' ? 'down' : 'stable'}">${esc(e.entry_type)}</span></td><td>${esc(e.category)}</td><td><b>${pkr(e.amount)}</b></td><td>${esc(e.note)}</td><td><button class="btn sm danger" data-x="${esc(e.id)}">✕</button></td></tr>`).join('') : `<tr><td colspan="6">${emptyBox('No entries this month.')}</td></tr>`;
  $$('#eBody [data-x]').forEach(b => b.onclick = async () => { await api('/api/finance/' + b.dataset.x, { method: 'DELETE' }); loadBudget(); });
  enhance();
}
$('#eGo').onclick = e => busy(e.target, async () => {
  const d = await api('/api/finance', { method: 'POST', body: { entry_type: $('#eType').value, category: $('#eCat').value, amount: $('#eAmt').value, entry_date: $('#eDate').value, note: $('#eNote').value } });
  $('#eAmt').value = $('#eNote').value = ''; toast('Entry added ✅', 'good'); if ($('#eDate').value.slice(0, 7) !== $('#bMonth').value) $('#bMonth').value = $('#eDate').value.slice(0, 7); loadBudget();
});
$('#tGo').onclick = e => busy(e.target, async () => { renderBudget(await api('/api/finance/target', { method: 'POST', body: { month: $('#bMonth').value, amount: $('#tAmt').value || 0 } })); toast('Target saved 🎯', 'good'); });
$('#bAi').onclick = e => busy(e.target, async () => { const d = await api('/api/finance/insights', { method: 'POST', body: { month: $('#bMonth').value } }); const o = $('#bInsight'); o.style.display = 'block'; o.textContent = d.insight; });

/* ---------- market ---------- */
async function loadMarket(keep) {
  const d = await api('/api/market').catch(e => (toast(e.message, 'bad'), null)); if (!d) return;
  const cur = keep || $('#mSeg').value;
  $('#mSeg').innerHTML = d.segments.length ? d.segments.map(s => `<option>${esc(s)}</option>`).join('') : '<option value="">— no segments yet —</option>';
  $('#segList').innerHTML = d.segments.map(s => `<option value="${esc(s)}">`).join(''); if (cur && d.segments.includes(cur)) $('#mSeg').value = cur;
  $('#oBody').innerHTML = d.observations.length ? d.observations.slice(0, 60).map(o => `<tr><td>${esc(o.observed_on)}</td><td>${esc(o.segment)}</td><td>${o.observed_price != null ? pkr(o.observed_price) : '—'}</td><td>${'★'.repeat(o.demand_score)}</td><td>${esc(o.source)}</td><td><button class="btn sm danger" data-x="${esc(o.id)}">✕</button></td></tr>`).join('') : `<tr><td colspan="6">${emptyBox('No observations yet.')}</td></tr>`;
  $$('#oBody [data-x]').forEach(b => b.onclick = async () => { try { await api('/api/market/' + b.dataset.x, { method: 'DELETE' }); loadMarket(); } catch (e) { toast(e.message, 'bad'); } });
  if ($('#mSeg').value) analyze(); else { $('#mChart').innerHTML = emptyBox('Add an observation or load the demo data to see trends.'); $('#mFore').innerHTML = $('#mTable').innerHTML = ''; }
}
async function analyze() {
  const seg = $('#mSeg').value; if (!seg) return; const a = await api('/api/market/analysis?segment=' + encodeURIComponent(seg)); const m = a.monthly, fc = a.forecast;
  const labels = m.map(x => x.month.slice(2)), ser = [{ name: 'Avg demand (1–5)', color: '#7a4dff', data: m.map(x => x.average_demand) }];
  let pl = m.map(x => x.average_price); if (pl.some(v => v != null)) ser.push({ name: 'Avg price (PKR)', color: '#ff4f8b', data: pl, axis: 'p' });
  // draw price and demand separately (different scales)
  const dl = [...labels], dd = [...m.map(x => x.average_demand)], pp = [...pl];
  if (fc.demand_score.value != null) { dl.push(fc.demand_score.forecast_month.slice(2) + '*'); dd.push(fc.demand_score.value); pp.push(fc.average_price.value); }
  $('#mChart').innerHTML = `<div class="grid g2"><div>${lineChart(dl, [{ name: 'Demand (1–5)', color: '#7a4dff', data: dd, forecast: fc.demand_score.value != null }], 220)}</div><div>${lineChart(dl, [{ name: 'Price (PKR)', color: '#ff4f8b', data: pp, forecast: fc.average_price.value != null }], 220)}</div></div><div class="sub">* open circle = linear-regression forecast for next month.</div>`;
  const card = (t, f, fmt) => { const [c, l] = arrow(f.trend === 'not enough data' ? 'new' : f.trend); return `<div class="card tilt" style="padding:14px;background:var(--bg)"><small class="sub">${t}</small><div style="font-size:1.35rem;font-weight:800">${f.value != null ? fmt(f.value) : '—'}</div><span class="tag ${c}">${f.value != null ? l : 'Need 3+ months'}</span></div>`; };
  $('#mFore').innerHTML = card('Next-month price', fc.average_price, v => pkr(Math.round(v))) + card('Next-month demand', fc.demand_score, v => v + ' / 5');
  $('#mTable').innerHTML = `<table><thead><tr><th>Month</th><th>Obs.</th><th>Avg price</th><th>Avg demand</th></tr></thead><tbody>${m.map(x => `<tr><td>${esc(x.month)}</td><td>${x.observations}</td><td>${x.average_price ? pkr(x.average_price) : '—'}</td><td>${x.average_demand}</td></tr>`).join('')}</tbody></table>`; enhance();
}
$('#mSeg').onchange = analyze;
$('#oGo').onclick = e => busy(e.target, async () => {
  const seg = $('#oSeg').value.trim(); await api('/api/market', { method: 'POST', body: { segment: seg, observation: $('#oObs').value, observed_price: $('#oPrice').value, demand_score: $('#oDem').value, source: $('#oSrc').value, observed_on: $('#oDate').value } });
  $('#oObs').value = $('#oPrice').value = ''; toast('Observation saved ✅', 'good'); loadMarket(seg);
});
$('#mDemo').onclick = e => busy(e.target, async () => { const d = await api('/api/market/demo', { method: 'POST' }); toast(d.already_loaded ? 'Demo already loaded' : 'Fictional demo loaded 🎈', 'good'); loadMarket(d.segment); });
$('#mAi').onclick = e => busy(e.target, async () => { const d = await api('/api/market/insights', { method: 'POST', body: { segment: $('#mSeg').value } }); $('#mAiOut').textContent = d.insight; $('#mSrcs').innerHTML = ''; });
$('#mLive').onclick = e => busy(e.target, async () => {
  const d = await api('/api/market/live-search', { method: 'POST', body: { segment: $('#mSeg').value || $('#oSeg').value, city: $('#mCity').value } });
  $('#mAiOut').textContent = `🌐 Live scan · ${d.searched_on}\n\n` + d.report;
  $('#mSrcs').innerHTML = d.sources.length ? `<h3 style="margin:12px 0 6px">Sources</h3><ul class="clean">${d.sources.map(s => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title)}</a></li>`).join('')}</ul>` : '';
});

/* ---------- advisor chat ---------- */
async function ask() {
  const q = $('#chIn').value.trim(); if (!q) return; const log = $('#chat');
  const add = (t, c) => { const d = document.createElement('div'); d.className = 'msg ' + c; d.textContent = t; log.append(d); log.scrollTop = 1e9; return d; };
  add(q, 'me'); $('#chIn').value = ''; const t = add('', 'ai typing'); t.innerHTML = '<i></i><i></i><i></i>';
  try { const d = await api('/api/chat', { method: 'POST', body: { message: q } }); t.className = 'msg ai'; t.textContent = d.reply; } catch (e) { t.className = 'msg ai'; t.textContent = '⚠️ ' + e.message; }
  log.scrollTop = 1e9;
}
$('#chGo').onclick = ask; $('#chIn').onkeydown = e => { if (e.key === 'Enter') ask(); };
/* ---------- launch kit ---------- */
async function loadLaunch() {
  try { ideasCache = (await api('/api/ideas')).ideas; } catch { }
  const o = []; if (lastIdea) o.push(`<option value="L">Latest generated: ${esc(lastIdea.name)}</option>`);
  ideasCache.forEach((i, n) => o.push(`<option value="${n}">${esc(i.name)}</option>`));
  $('#lkSel').innerHTML = o.join('') || '<option value="">No idea yet — generate a plan first</option>';
}
$('#lkGo').onclick = e => busy(e.target, async () => {
  const v = $('#lkSel').value, i = v === 'L' ? lastIdea : ideasCache[+v];
  if (!i) throw new Error('Pehle plan generate ya save karein.');
  const d = await api('/api/launch-kit', { method: 'POST', body: { name: i.name, category: i.category, problem: i.problem, audience: i.audience, solution: i.solution, city: $('#gCity').value } });
  $('#lkOut').innerHTML = [['📱 Instagram bio & post', d.instagram], ['✉️ WhatsApp announcement', d.whatsapp], ['❓ Customer questions', d.questions]].map(([t, x], n) =>
    `<div class="card tilt"><h3>${t}</h3><div class="pre">${esc(x || 'Not generated — try again.')}</div><button class="btn sm ghost" style="margin-top:10px" data-c="${n}">Copy</button></div>`).join('');
  const txt = [d.instagram, d.whatsapp, d.questions];
  $$('#lkOut [data-c]').forEach(b => b.onclick = () => navigator.clipboard.writeText(txt[b.dataset.c] || '').then(() => toast('Copied 📋', 'good')));
  enhance();
});

/* Gemini / storage status pill */
fetch('/api/status').then(r => r.json()).then(s => {
  const g = $('#gstat'); g.className = 'tag ' + (s.gemini_configured ? 'up' : 'down');
  g.textContent = s.gemini_configured ? '● Gemini connected' : '● Gemini key missing'; g.title = 'Storage: ' + s.finance_storage;
}).catch(() => { $('#gstat').textContent = 'Status unavailable'; });
loadDash();
