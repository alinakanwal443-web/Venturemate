$('#dots').innerHTML = themeDots(); $('#heroArt').innerHTML = ART.chart; initHelp();
const ME = { id: null };
function go(p) { $$('section.page').forEach(s => s.classList.toggle('on', s.id === p)); $$('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.p === p)); ({ ov: loadOv, us: loadUsers, tr: loadTrends, mk: loadMarket })[p]?.(); }
$$('#tabs button').forEach(b => b.onclick = () => go(b.dataset.p));
async function loadOv() {
  const d = await api('/api/admin/stats'), s = d.stats;
  $('#stats').innerHTML = [['👥', 'Users', s.users, 'var(--grad)'], ['🆕', 'New this week', s.new_week, 'var(--grad2)'], ['💡', 'Saved ideas', s.ideas, 'var(--grad3)'], ['🧾', 'Finance entries', s.finance_entries, 'linear-gradient(135deg,#ffb703,#ff7a45)'], ['🗂️', 'Market observations', s.observations, 'var(--grad2)'], ['📣', 'Trend updates', s.updates, 'var(--grad)'], ['🛡️', 'Admins', s.admins, 'var(--grad3)'], ['🚫', 'Blocked', s.blocked, 'linear-gradient(135deg,#ff5470,#ff8a00)']]
    .map(k => `<div class="card kpi tilt"><div class="ic" style="background:${k[3]}">${k[0]}</div><div><small>${k[1]}</small><b>${k[2]}</b></div></div>`).join('');
  $('#signups').innerHTML = d.signups.length ? lineChart(d.signups.map(x => x.d.slice(5)), [{ name: 'Sign-ups', color: '#7a4dff', data: d.signups.map(x => x.n) }], 200) : emptyBox('No sign-ups yet');
  const mx = Math.max(1, ...d.categories.map(c => c.n));
  $('#cats').innerHTML = d.categories.length ? d.categories.map(c => `<div style="margin:10px 0"><div style="display:flex;justify-content:space-between;font-size:.88rem"><span>${esc(c.category)}</span><b>${c.n}</b></div><div class="bar-track"><i style="width:${c.n / mx * 100}%"></i></div></div>`).join('') : emptyBox('No ideas saved yet'); enhance();
}
async function loadUsers() {
  const d = await api('/api/admin/users');
  $('#uBody').innerHTML = d.users.map(u => `<tr><td><b>${esc(u.name)}</b></td><td>${esc(u.email)}</td><td><span class="tag ${u.role === 'admin' ? 'stable' : 'up'}">${esc(u.role)}</span></td><td><span class="tag ${u.status === 'active' ? 'up' : 'down'}">${esc(u.status)}</span></td><td>${u.ideas}</td><td>${esc((u.created_at || '').slice(0, 10))}</td><td>${esc((u.last_login || '—').slice(0, 16))}</td>
   <td><div class="chips">${u.status === 'active' ? `<button class="btn sm ghost" data-a="block" data-i="${u.id}">Block</button>` : `<button class="btn sm alt" data-a="unblock" data-i="${u.id}">Unblock</button>`}
   ${u.role === 'admin' ? `<button class="btn sm ghost" data-a="make_user" data-i="${u.id}">Demote</button>` : `<button class="btn sm ghost" data-a="make_admin" data-i="${u.id}">Make admin</button>`}<button class="btn sm danger" data-a="delete" data-i="${u.id}">Delete</button></div></td></tr>`).join('');
  $$('#uBody [data-a]').forEach(b => b.onclick = async () => {
    if (b.dataset.a === 'delete' && !confirm('Delete this user and all their data? This cannot be undone.')) return;
    try { await api('/api/admin/users/' + b.dataset.i, { method: 'POST', body: { action: b.dataset.a } }); toast('Done ✅', 'good'); loadUsers(); } catch (e) { toast(e.message, 'bad'); }
  });
}
async function loadTrends() {
  const d = await api('/api/admin/trends'); renderTrends(d.updates);
}
function renderTrends(list) {
  $('#tList').innerHTML = list.length ? list.map(u => `<div class="upd"><div class="em">${esc(u.emoji)}</div><div style="flex:1"><b>${esc(u.title)} <span class="tag ${u.direction}">${u.direction}</span></b><span class="sub">${esc(u.note || '')} ${u.segment ? '· ' + esc(u.segment) : ''} · ${esc(u.created_at.slice(0, 10))}</span></div><button class="btn sm danger" data-x="${u.id}">✕</button></div>`).join('') : emptyBox('Nothing published yet.');
  $$('#tList [data-x]').forEach(b => b.onclick = async () => { await api('/api/admin/trends/' + b.dataset.x, { method: 'DELETE' }); loadTrends(); });
}
$('#tGo').onclick = e => busy(e.target, async () => {
  const d = await api('/api/admin/trends', { method: 'POST', body: { title: $('#tTitle').value, segment: $('#tSeg').value, direction: $('#tDir').value, note: $('#tNote').value, emoji: $('#tEm').value } });
  $('#tTitle').value = $('#tSeg').value = $('#tNote').value = ''; toast('Published 📣', 'good'); renderTrends(d.updates);
});
async function loadMarket() {
  const d = await api('/api/market');
  $('#mBody').innerHTML = d.observations.length ? d.observations.map(o => `<tr><td>${esc(o.observed_on)}</td><td>${esc(o.segment)}</td><td>${o.observed_price != null ? pkr(o.observed_price) : '—'}</td><td>${o.demand_score}/5</td><td>${esc(o.observation)}</td><td>${esc(o.source)}</td><td><button class="btn sm danger" data-x="${esc(o.id)}">✕</button></td></tr>`).join('') : `<tr><td colspan="7">${emptyBox('No observations.')}</td></tr>`;
  $$('#mBody [data-x]').forEach(b => b.onclick = async () => { await api('/api/market/' + b.dataset.x, { method: 'DELETE' }); loadMarket(); });
}
loadOv();
