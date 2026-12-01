/* ==========================================================================
   LifeOS dashboard — front end
   Vanilla ES2020, no build step, no CDN. Everything is fetched from the local
   API on 127.0.0.1, so the whole thing works with the network cable pulled out.

   Structure:
     api()          one fetch wrapper with error toasts
     fmt.*          formatting helpers (bytes, relative time, dates)
     render.*       one function per panel
     panels{}       lazy registry, so switching tabs only fetches when needed
     boot()         wiring, clock, scan poller, keyboard shortcuts
   ========================================================================== */
'use strict';

// ---------------------------------------------------------------- api layer
const TOKEN_STORAGE_KEY = 'lifeos_api_token';

function capturePairingTokenFromUrl() {
  try {
    const params = new URLSearchParams(location.search);
    const tok = (params.get('token') || '').trim();
    if (tok) {
      localStorage.setItem(TOKEN_STORAGE_KEY, tok);
      params.delete('token');
      const next = location.pathname + (params.toString() ? `?${params}` : '') + location.hash;
      history.replaceState(null, '', next);
    }
  } catch { /* ignore storage/history errors */ }
}

function getApiToken() {
  try { return (localStorage.getItem(TOKEN_STORAGE_KEY) || '').trim(); } catch { return ''; }
}

async function api(path, options = {}) {
  const token = getApiToken();
  const baseHeaders = { 'Content-Type': 'application/json' };
  if (token) baseHeaders.Authorization = `Bearer ${token}`;
  const opts = { ...options, headers: { ...baseHeaders, ...(options.headers || {}) } };
  if (opts.body && typeof opts.body !== 'string') opts.body = JSON.stringify(opts.body);
  let res;
  try {
    res = await fetch(path, opts);
  } catch (err) {
    throw new Error('Tidak bisa menghubungi LifeOS daemon: ' + err.message);
  }
  const text = await res.text();
  let data;
  try { data = text ? JSON.parse(text) : {}; } catch { data = { error: text.slice(0, 200) }; }
  if (res.status === 401 && data.auth_required) {
    const entered = window.prompt('Masukkan token pairing LAN (dari perintah: lifeos mobile pair):');
    if (entered && entered.trim()) {
      try { localStorage.setItem(TOKEN_STORAGE_KEY, entered.trim()); } catch {}
      return api(path, options);
    }
  }
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

const post = (path, body) => api(path, { method: 'POST', body: body || {} });

// ------------------------------------------------------------------ helpers
const $  = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

const fmt = {
  bytes(n) {
    if (!n && n !== 0) return '—';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let i = 0, v = Number(n);
    while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
    return `${i === 0 ? v : v.toFixed(1)} ${units[i]}`;
  },
  when(epoch) {
    if (!epoch) return '—';
    const diff = (Date.now() / 1000) - Number(epoch);
    if (diff < 60) return 'baru saja';
    if (diff < 3600) return `${Math.floor(diff / 60)} mnt lalu`;
    if (diff < 86400) return `${Math.floor(diff / 3600)} jam lalu`;
    if (diff < 604800) return `${Math.floor(diff / 86400)} hr lalu`;
    return fmt.date(epoch);
  },
  date(epoch) {
    if (!epoch) return '—';
    return new Date(Number(epoch) * 1000).toLocaleString('id-ID', {
      day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit',
    });
  },
  pct(n) { return `${Math.round(n)}%`; },
  path(p, max = 46) {
    if (!p) return '—';
    const s = String(p);
    return s.length > max ? '…' + s.slice(-(max - 1)) : s;
  },
  num(n) { return new Intl.NumberFormat('id-ID').format(n ?? 0); },
};

function toast(message, kind = '') {
  const box = $('#toasts');
  const el = document.createElement('div');
  el.className = 'toast ' + kind;
  el.innerHTML = esc(message);
  box.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity .25s';
    setTimeout(() => el.remove(), 260);
  }, kind === 'error' ? 6500 : 3400);
}

function setPill(text, kind) {
  const pill = $('#scan-pill');
  $('#scan-text').textContent = text;
  pill.className = 'pill ' + (kind || '');
}

function statCard(value, label, delta, kind) {
  return `<div class="card"><div class="stat">
    <div class="value ${kind || ''}">${value}</div>
    <div class="label">${esc(label)}</div>
    ${delta ? `<div class="delta">${esc(delta)}</div>` : ''}
  </div></div>`;
}

function table(el, columns, rows, emptyText) {
  if (!rows || !rows.length) {
    el.innerHTML = `<tbody><tr><td colspan="${columns.length}"><div class="empty">${esc(emptyText)}</div></td></tr></tbody>`;
    return;
  }
  const head = `<thead><tr>${columns.map((c) => `<th>${esc(c.title)}</th>`).join('')}</tr></thead>`;
  const body = `<tbody>${rows.map((row) => `<tr>${columns.map((c) =>
    `<td class="${c.cls || ''}">${c.render(row)}</td>`).join('')}</tr>`).join('')}</tbody>`;
  el.innerHTML = head + body;
}

const HEALTH = { ok: ['ok', 'siap'], degraded: ['warn', 'sebagian'], missing: ['', 'tidak ada'], error: ['danger', 'error'] };

// ------------------------------------------------------------------- panels
const panels = {};

panels.today = async () => {
  const s = await api('/api/status');
  $('#version').textContent = `v${(s.app || {}).version || '?'} · ${s.now.slice(0, 10)}`;
  $('#c-agents').textContent = s.agents.installed;
  $('#c-repos').textContent = s.repos.total;
  $('#c-tasks').textContent = s.tasks.open;
  $('#c-insights').textContent = s.insights.today;

  const disks = (s.drives || []).filter((d) => d.drive === 'C:\\' || d.drive === 'D:\\');
  const cDrive = disks.find((d) => d.drive === 'C:\\');
  const driveStat = cDrive
    ? `<div class="card"><div class="stat">
         <div class="value ${cDrive.used_pct > 90 ? 'danger' : cDrive.used_pct > 75 ? 'warn' : 'ok'}">
           ${fmt.bytes(cDrive.free)}</div>
         <div class="label">Sisa ruang C:</div>
         <div class="delta">${cDrive.used_pct}% terpakai</div>
       </div></div>`
    : '';

  $('#today-stats').innerHTML = [
    statCard(s.agents.installed, 'Agent AI terpasang', `${s.sessions.today} sesi hari ini`),
    statCard(s.repos.total, 'Repository git', `${s.repos.dirty} belum di-commit`),
    statCard(s.tasks.open, 'Tugas aktif',
      s.tasks.overdue ? `${s.tasks.overdue} lewat` : `${s.tasks.done_today} selesai hari ini`,
      s.tasks.overdue ? 'warn' : ''),
    driveStat || statCard('—', 'Sisa ruang C:'),
  ].join('');

  const activity = await api('/api/activity?days=14&limit=12');
  const days = activity.days || [];
  const peak = Math.max(1, ...days.map((d) => d.sessions + d.commits + d.insights + d.tasks));
  $('#chart').innerHTML = days.map((d) => {
    const h = (n) => Math.round((n / peak) * 74) + 'px';
    return `<div class="col" title="${d.date}: ${d.sessions} sesi, ${d.commits} commit, ${d.insights} insight, ${d.tasks} tugas">
      <div class="seg tasks"    style="height:${h(d.tasks)}"></div>
      <div class="seg insights" style="height:${h(d.insights)}"></div>
      <div class="seg commits"  style="height:${h(d.commits)}"></div>
      <div class="seg sessions" style="height:${h(d.sessions)}"></div>
    </div>`;
  }).join('');
  $('#chart-labels').innerHTML = days.map((d) =>
    `<span>${d.date.slice(8)}</span>`).join('');
  $('#digest').textContent = activity.digest || '—';

  const recent = await api('/api/sessions?limit=12');
  table($('#tbl-sessions-recent'), [
    { title: 'Agent', render: (r) => `<span class="pill info">${esc(r.agent_id)}</span>` },
    { title: 'Judul', render: (r) => `<div class="trunc" title="${esc(r.title)}">${esc(r.title)}</div>` },
    { title: 'Direktori', cls: 'mono', render: (r) => fmt.path(r.cwd, 40) },
    { title: 'Waktu', cls: 'nowrap small', render: (r) => fmt.when(r.updated_at) },
  ], recent.sessions, 'Belum ada sesi tercatat. Tekan "Pindai ulang".');
};

panels.agents = async () => {
  const data = await api('/api/agents?include=1');
  const list = data.agents || [];
  const installed = list.filter((a) => a.installed);
  const totalSessions = list.reduce((n, a) => n + (a.sessions > 0 ? a.sessions : 0), 0);
  const unknown = installed.filter((a) => a.auto).length;

  $('#agent-cards').innerHTML = [
    statCard(installed.length, 'Agent terpasang', `${list.length - installed.length} tidak terdeteksi`),
    statCard(fmt.num(totalSessions), 'Sesi tercatat', 'dari semua agent'),
    statCard(unknown, 'Ditemukan otomatis', 'tidak ada di katalog'),
  ].join('');

  table($('#tbl-agents'), [
    { title: '', cls: '', render: (a) => `<span class="agent-dot" style="background:${esc(a.accent || '#94a3b8')}"></span>` },
    { title: 'Nama', render: (a) => `<div class="agent-cell">
        <div><div class="agent-name">${esc(a.name)}${a.version ? ` <span class="faint mono">v${esc(a.version)}</span>` : ''}</div>
        <div class="agent-sub">${esc(a.blurb || a.family)}</div></div></div>` },
    { title: 'Jenis', render: (a) => `<span class="pill">${esc(a.kind || '?')}</span>` },
    { title: 'Status', render: (a) => {
        if (!a.installed) return '<span class="pill">tidak terpasang</span>';
        const [kind, label] = HEALTH[a.health] || ['', a.health];
        return `<span class="pill ${kind}"><span class="dot"></span>${esc(label)}</span>`; } },
    { title: 'Sesi', cls: 'num', render: (a) => a.sessions < 0 ? '<span class="faint">?</span>' : fmt.num(a.sessions) },
    { title: 'Terakhir aktif', cls: 'nowrap small', render: (a) => fmt.when(a.last_active) },
    { title: 'Lokasi', cls: 'mono small', render: (a) => `<span title="${esc(a.config_dir || a.data_dir)}">${esc(fmt.path(a.config_dir || a.data_dir, 34))}</span>` },
  ], list, 'Tidak ada agent. Klik "Pindai ulang".');
};

panels.sessions = async () => {
  const data = await api('/api/sessions?limit=300');
  const rows = data.sessions || [];
  const filter = ($('#session-filter').value || '').toLowerCase();
  const filtered = filter
    ? rows.filter((r) => `${r.title} ${r.cwd} ${r.agent_id}`.toLowerCase().includes(filter))
    : rows;

  table($('#tbl-sessions'), [
    { title: 'Agent', render: (r) => `<span class="pill info">${esc(r.agent_id)}</span>` },
    { title: 'Judul', render: (r) => `<div class="trunc" title="${esc(r.title)}">${esc(r.title)}</div>` },
    { title: 'Model', cls: 'mono small', render: (r) => esc(fmt.path(r.model, 26)) },
    { title: 'Direktori', cls: 'mono small', render: (r) => `<span title="${esc(r.cwd)}">${esc(fmt.path(r.cwd, 36))}</span>` },
    { title: 'Waktu', cls: 'nowrap small', render: (r) => fmt.when(r.updated_at) },
  ], filtered, 'Belum ada sesi. Jalankan "Pindai ulang".');
  $('#c-sessions').textContent = rows.length;
};

panels.repos = async () => {
  const data = await api('/api/repos?limit=300');
  const rows = data.repos || [];
  const s = data.summary || {};
  $('#repo-stats').innerHTML = [
    statCard(s.total || 0, 'Total repository'),
    statCard(s.dirty || 0, 'Belum di-commit', '', s.dirty ? 'warn' : ''),
    statCard(Object.keys(s.branches || {}).length, 'Cabang aktif'),
  ].join('');

  const filter = ($('#repo-filter').value || '').toLowerCase();
  const filtered = filter ? rows.filter((r) => r.name.toLowerCase().includes(filter)) : rows;

  table($('#tbl-repos'), [
    { title: 'Repo', render: (r) => `<div class="trunc" title="${esc(r.path)}">
        <b>${esc(r.name)}</b><div class="agent-sub">${esc(r.group_name || '')}</div></div>` },
    { title: 'Cabang', render: (r) => `<span class="pill">${esc(r.branch || '?')}</span>` },
    { title: 'Commit terakhir', render: (r) => `<div class="trunc small" title="${esc((r.meta || {}).subject || '')}">${esc((r.meta || {}).subject || '—')}</div>` },
    { title: 'Perubahan', cls: 'num', render: (r) => r.dirty_files ? `<span class="pill warn">${r.dirty_files}</span>` : '<span class="faint">0</span>' },
    { title: 'Waktu', cls: 'nowrap small', render: (r) => fmt.when(r.last_commit_at) },
  ], filtered, 'Belum ada repo terdeteksi.');
};

panels.logbook = async () => {
  const data = await api('/api/logbook');
  const lb = data.status;
  const pct = lb.progress_pct;
  const kind = pct >= 80 ? 'ok' : pct >= 40 ? '' : 'warn';

  $('#logbook-status').innerHTML = `
    <h3>${esc(lb.bulan)}</h3>
    <div class="row" style="margin-bottom:12px">
      <span class="pill ${lb.phase === 'lewat' ? 'danger' : lb.phase === 'cetak' ? 'warn' : 'info'}">
        <span class="dot"></span>${esc(lb.phase_label)}</span>
      <span class="small faint">sisa ${lb.days_left} hari · batas ${esc(lb.deadline)}</span>
    </div>
    <div class="stat" style="margin-bottom:6px">
      <div class="value ${kind}">${pct}%</div>
      <div class="label">${lb.filled_days} dari ${lb.total_workdays} hari kerja terisi</div>
    </div>
    <div class="bar ${kind}"><i style="width:${pct}%"></i></div>
    <p class="small faint" style="margin-top:10px">
      ${lb.exists
        ? `Note: <span class="mono">${esc(fmt.path(lb.note_path, 50))}</span>`
        : 'Belum ada note logbook bulan ini. LifeOS bisa membuat PDF kosong untuk dicetak.'}
    </p>`;

  table($('#tbl-logbook-tasks'), [
    { title: 'Pengingat', render: (r) => `<div class="trunc">${esc(r.title)}</div>` },
    { title: 'Jatuh tempo', cls: 'nowrap small', render: (r) => fmt.date(r.due_at) },
    { title: 'Berulang', render: (r) => r.rrule ? '<span class="pill info">ya</span>' : '<span class="faint">sekali</span>' },
    { title: '', render: (r) => `<button class="btn sm" data-done="${esc(r.task_uid)}">Selesai</button>` },
  ], data.tasks || [], 'Belum ada pengingat logbook. Klik "Pasang seluruh jadwal".');

  // WhatsApp template buttons
  const waKinds = ['minta_ttd', 'kirim_file', 'minta_diskusi', 'followup', 'terima_kasih'];
  const labels = { minta_ttd: 'Minta TTD', kirim_file: 'Kirim file', minta_diskusi: 'Minta diskusi',
    followup: 'Follow-up', terima_kasih: 'Ucapan terima kasih' };
  if (!$('#wa-buttons').dataset.ready) {
    $('#wa-buttons').innerHTML = waKinds.map((k) =>
      `<button class="btn sm" data-wa="${k}">${esc(labels[k])}</button>`).join('');
    $('#wa-buttons').dataset.ready = '1';
  }
  const chosen = document.querySelector('[data-wa]');
  if (chosen) loadWa(chosen.dataset.wa);
};

function loadWa(kind) {
  const q = new URLSearchParams({
    kind,
    nama: $('#wa-nama').value,
    nim: $('#wa-nim').value,
    pembimbing: $('#wa-pembimbing').value,
  });
  api('/api/logbook/wa?' + q).then((r) => { $('#wa-text').textContent = r.message; })
    .catch((e) => toast(e.message, 'error'));
}

panels.tasks = async () => {
  const data = await api('/api/tasks?status=all&limit=200');
  const overdue = new Set(data.overdue || []);
  const rows = (data.tasks || []).filter((t) => t.status !== 'done');
  const done = (data.tasks || []).filter((t) => t.status === 'done').slice(0, 20);

  const cols = [
    { title: 'Judul', render: (r) => `<div class="trunc">${esc(r.title)}
        ${r.rrule ? '<span class="pill info" style="margin-left:6px">berulang</span>' : ''}</div>` },
    { title: 'Jatuh tempo', cls: 'nowrap small', render: (r) => {
        const late = overdue.has(r.task_uid);
        return `<span class="${late ? 'pill danger' : ''}">${esc(fmt.date(r.due_at))}</span>`; } },
    { title: 'Prioritas', render: (r) => `<span class="pill ${r.priority === 1 ? 'warn' : ''}">P${r.priority}</span>` },
    { title: 'Sumber', cls: 'small faint', render: (r) => esc(r.source) },
    { title: '', render: (r) => `<button class="btn sm" data-done="${esc(r.task_uid)}">✓</button>` },
  ];
  table($('#tbl-tasks'), cols, rows.concat(done), 'Belum ada tugas.');

  $('#c-tasks').textContent = rows.length;
};

panels.insights = async () => {
  const data = await api('/api/insights');
  const st = data.streak || {};
  $('#insight-stats').innerHTML = [
    statCard(st.current || 0, 'Hari beruntun', `terbaik ${st.best || 0} hari`),
    statCard(st.total_days || 0, 'Total hari aktif'),
    statCard((data.insights || []).length, 'Insight tampil', '50 terbaru'),
  ].join('');
  $('#c-insights').textContent = st.today ? '•' : (st.current || 0);

  const bars = (rows, key, label) => {
    const peak = Math.max(1, ...rows.map((r) => r.count));
    return rows.length ? rows.map((r) => `
      <div class="hbar">
        <div class="name" title="${esc(r[key])}">${esc(r[key])}</div>
        <div class="track"><div class="fill" style="width:${(r.count / peak) * 100}%"></div></div>
        <div class="val">${r.count}</div>
      </div>`).join('') : '<div class="empty">Belum ada data.</div>';
  };
  $('#tag-bars').innerHTML = bars(data.tags || [], 'tag');
  $('#platform-bars').innerHTML = bars(data.platforms || [], 'platform');

  table($('#tbl-insights'), [
    { title: 'Judul', render: (r) => `<div class="trunc" title="${esc(r.title)}">${esc(r.title)}</div>` },
    { title: 'Tag', render: (r) => (r.tags || []).slice(0, 4).map((t) => `<span class="pill">#${esc(t)}</span>`).join(' ') },
    { title: 'Sumber', cls: 'small faint', render: (r) => esc(r.source) },
    { title: 'Waktu', cls: 'nowrap small', render: (r) => fmt.when(r.mtime) },
  ], data.insights || [], 'Belum ada insight. Tekan tombol "Catat".');
};

const fmtDur = (sec) => {
  sec = Math.max(0, Math.round(Number(sec) || 0));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  if (h) return `${h}j ${String(m).padStart(2, '0')}m`;
  if (m) return `${m}m ${String(s).padStart(2, '0')}s`;
  return `${s}s`;
};

panels.activity = async () => {
  const f = await api('/api/focus?days=1&limit=60');
  const st = f.stats || {};
  const td = st.today || {};
  const cur = st.now;
  $('#c-focus').textContent = st.running ? '•' : 'mati';
  $('#focus-stats').innerHTML = [
    statCard(fmtDur(td.seconds), 'Total fokus hari ini',
      st.running ? `disampel tiap ${st.interval_sec} dtk` : 'pencatat nonaktif'),
    statCard(td.apps ?? 0, 'Aplikasi dipakai'),
    statCard(td.segments ?? 0, 'Segmen jendela', 'ganti jendela = segmen baru'),
    statCard(cur ? esc(cur.proc) : '—', 'Sedang aktif',
      cur ? fmtDur(Date.now() / 1000 - cur.since) + ' di sini' : 'tidak ada'),
  ].join('');

  const apps = f.by_app || [];
  const total = apps.reduce((a, r) => a + (Number(r.sec) || 0), 0);
  table($('#tbl-focus-app'), [
    { title: 'Aplikasi', render: (r) => esc(r.proc) },
    { title: 'Waktu', cls: 'nowrap', render: (r) => fmtDur(r.sec) },
    { title: '%', cls: 'nowrap small faint',
      render: (r) => (total ? Math.round(100 * r.sec / total) + '%' : '—') },
  ], apps, 'Belum ada data hari ini. Daemon (lifeos serve) mencatat otomatis.');

  table($('#tbl-focus-task'), [
    { title: 'Task (judul jendela)', render: (r) =>
        `<div class="trunc" title="${esc(r.title)}">${esc(r.title)}</div>` },
    { title: 'App', cls: 'small faint', render: (r) => esc(r.proc) },
    { title: 'Waktu', cls: 'nowrap', render: (r) => fmtDur(r.sec) },
  ], f.by_task || [], 'Belum ada task tercatat hari ini.');

  table($('#tbl-focus-log'), [
    { title: 'Mulai', cls: 'nowrap small', render: (r) => fmt.date(r.start_at) },
    { title: 'Durasi', cls: 'nowrap', render: (r) => fmtDur((r.end_at || 0) - (r.start_at || 0)) },
    { title: 'Aplikasi', cls: 'nowrap', render: (r) => esc(r.proc) },
    { title: 'Judul jendela', render: (r) =>
        `<div class="trunc" title="${esc(r.title)}">${esc(r.title)}</div>` },
  ], f.recent || [], 'Belum ada log.');

  try {
    const chats = await api('/api/activity?limit=20&kind=chat');
    table($('#tbl-chat'), [
      { title: 'Waktu', cls: 'nowrap small', render: (r) => fmt.when(r.ts) },
      { title: 'Dari', cls: 'nowrap small faint', render: (r) => esc(r.source) },
      { title: 'Isi', render: (r) => `<div class="trunc" title="${esc(r.detail || r.title)}">${esc(r.title)}</div>` },
    ], chats.recent || [], 'Belum ada obrolan. Chat dari Telegram / asisten muncul di sini.');
  } catch (e) { /* activity lama tanpa kind chat — panel fokus tetap jalan */ }

  const chatSend = async () => {
    const input = $('#chat-text');
    const text = input.value.trim();
    if (!text) { input.focus(); return; }
    const btn = $('#btn-chat');
    btn.disabled = true;
    try {
      const r = await post('/api/chat', { text });
      input.value = '';
      toast('Terkirim — jawaban: ' + String(r.answer).slice(0, 120), 'ok');
      panels.activity();
    } catch (err) { toast(err.message, 'error'); }
    finally { btn.disabled = false; }
  };
  const chatBtn = $('#btn-chat');
  if (chatBtn && !chatBtn.dataset.ready) {
    chatBtn.dataset.ready = '1';
    chatBtn.addEventListener('click', chatSend);
    $('#chat-text').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') chatSend();
    });
  }
};

panels.riwayat = async () => {
  const d = await api('/api/days');
  const list = $('#days-list');
  $('#c-days').textContent = (d.days || []).length || '\u2013';
  list.innerHTML = (d.days || []).map((x) =>
    `<button class="days-item" data-date="${esc(x.date)}">${esc(x.date)}
       <span class="faint small">${Math.max(1, Math.round(x.size / 1024))} KB</span></button>`
  ).join('') || '<div class="empty">Belum ada catatan harian.</div>';
  $$('.days-item').forEach((b) => b.addEventListener('click', () => loadDay(b.dataset.date)));
  if (d.today) {
    const t = $('#days-today');
    if (t) t.textContent = 'Hari ini: ' + d.today;
  }
  await loadDay((d.days || [])[0]?.date);
};

async function loadDay(date) {
  if (!date) return;
  const r = await api('/api/days?date=' + encodeURIComponent(date));
  $('#days-title').textContent = date + (r.exists ? '' : ' (belum ada)');
  $('#days-body').textContent = r.exists ? r.body : 'Belum ada catatan untuk tanggal ini.';
  $$('.days-item').forEach((b) => b.classList.toggle('active', b.dataset.date === date));
}

panels.capture = async () => {
  const s = await api('/api/status');
  $('#vault-path').textContent = s.vault.root;
  const counts = s.vault.counts || {};
  const labels = {
    '00_Inbox': 'Inbox log', '10_Daily': 'Daily note', '20_Projects': 'Project',
    '30_Agents': 'Catatan agent', '40_Logbook': 'Logbook', '50_Insights': 'Insight',
    '60_Tasks': 'Tugas', '90_Assets': 'Aset',
  };
  $('#vault-folders').innerHTML = Object.entries(counts).map(([folder, n]) =>
    `<div class="card" style="padding:10px 12px">
       <div class="value" style="font-size:20px">${n}</div>
       <div class="label">${esc(labels[folder] || folder)}</div>
     </div>`).join('') || '<div class="empty">Vault kosong atau belum ditemukan.</div>';
};

panels.system = async () => {
  const s = await api('/api/status');
  $('#drive-list').innerHTML = (s.drives || []).map((d) => {
    const kind = d.used_pct > 92 ? 'danger' : d.used_pct > 75 ? 'warn' : 'ok';
    return `<div style="margin-bottom:14px">
      <div class="row"><b>${esc(d.drive)}</b>
        <div class="spacer grow"></div>
        <span class="small ${kind === 'danger' ? 'pill danger' : 'faint'}">${d.used_pct}% terpakai</span></div>
      <div class="bar ${kind}"><i style="width:${Math.min(100, d.used_pct)}%"></i></div>
      <div class="small faint" style="margin-top:4px">
        sisa ${esc(fmt.bytes(d.free))} dari ${esc(fmt.bytes(d.total))}</div>
    </div>`;
  }).join('');

  const t = s.telegram || {};
  $('#telegram-box').innerHTML = t.configured
    ? `<p style="margin-top:0">Sudah dikonfigurasi.</p>
       <dl class="kv"><dt>Chat ID</dt><dd>${esc(t.chat_id)}</dd>
       <dt>Token</dt><dd>tersimpan (disembunyikan)</dd></dl>
       <button class="btn" id="btn-tg-test">Kirim pesan tes</button>`
    : `<p style="margin-top:0">Belum dikonfigurasi. Untuk mengaktifkannya:</p>
       <pre class="digest" style="font-size:11.5px">${esc(t.instructions || '')}</pre>
       <button class="btn" id="btn-tg-test">Kirim pesan tes</button>`;

  const cfg = await api('/api/config');
  $('#config-box').textContent = JSON.stringify(cfg.config, null, 2);
};

panels.linkedin = async () => {
  const data = await api('/api/linkedin');
  const st = data.status || {};
  const counts = st.posts || {};

  const card = (label, n, kind) =>
    `<div class="card"><div class="stat">
       <div class="value ${kind || ''}">${n}</div>
       <div class="label">${esc(label)}</div></div></div>`;
  $('#li-stats').innerHTML = [
    card('Draft', counts.draft || 0),
    card('Menunggu persetujuan', counts.proposed || 0,
         (counts.proposed || 0) > 0 ? 'warn' : ''),
    card('Terjadwal / disetujui',
         (counts.scheduled || 0) + (counts.approved || 0)),
    card('Terbit', counts.published || 0, 'ok'),
  ].join('');
  $('#li-mode').textContent = st.mode || '';
  $('#c-linkedin').textContent =
    (counts.draft || 0) + (counts.proposed || 0) + (counts.scheduled || 0);

  const statusPill = (s) => {
    const kind = { draft: '', proposed: 'warn', approved: 'info',
                   scheduled: 'info', published: 'ok', rejected: 'danger' }[s] || '';
    return `<span class="pill ${kind}">${esc(s)}</span>`;
  };
  const when = (t) => t ? fmt.date(t) : '—';
  table($('#tbl-li-posts'), [
    { title: 'ID', cls: 'nowrap small', render: (r) => `#${r.id}` },
    { title: 'Judul', render: (r) => `<div class="trunc" title="${esc(r.body || '')}">${esc(r.title)}</div>` },
    { title: 'Pilar', cls: 'small', render: (r) => esc(r.pillar || '—') },
    { title: 'Status', render: (r) => statusPill(r.status) },
    { title: 'Jadwal', cls: 'nowrap small', render: (r) => when(r.scheduled_at) },
    { title: 'Metrik', cls: 'small faint', render: (r) =>
        (r.impressions === 'DATA NOT PUBLICLY AVAILABLE' || r.impressions == null)
          ? 'n/a' : `${r.impressions} imp · ${r.reactions} r` },
    { title: '', cls: 'nowrap', render: (r) => {
        const btns = [];
        if (['proposed', 'draft', 'rejected'].includes(r.status))
          btns.push(`<button class="btn sm" data-li-ok="${r.id}">✓</button>`);
        if (['proposed', 'draft'].includes(r.status))
          btns.push(`<button class="btn sm" data-li-no="${r.id}">✕</button>`);
        if (['approved', 'scheduled'].includes(r.status))
          btns.push(`<button class="btn sm primary" data-li-pub="${r.id}">Terbitkan</button>`);
        if (r.status === 'published' && !r.post_url)
          btns.push(`<button class="btn sm" data-li-url="${r.id}">Catat URL</button>`);
        return btns.join(' '); } },
  ], data.posts || [], 'Antrean kosong — jalankan `lifeos linkedin seed` untuk impor 10 post final.');

  const ideas = data.ideas || [];
  $('#li-idea-count').textContent = `(${st.ideas ? st.ideas.new : ideas.length} baru)`;
  $('#li-ideas').innerHTML = ideas.length ? ideas.map((i) =>
    `<div style="padding:7px 0;border-bottom:1px solid var(--line)">
       <b>#${i.id}</b> ${esc(i.title)}
       <div class="small faint">${esc(i.pillar || '')}
         ${i.evidence ? '· bukti: ' + esc(i.evidence) : ''}</div>
     </div>`).join('')
    : '<div class="empty">Belum ada ide. Tambah via `lifeos linkedin idea "..."`.</div>';

  const patterns = data.patterns || [];
  $('#li-pattern-count').textContent = `(${st.patterns ?? patterns.length})`;
  $('#li-patterns').innerHTML = patterns.length ? patterns.map((p) => {
    const s = p.structure || {};
    return `<div style="padding:6px 0;border-bottom:1px solid var(--line)">
       <span class="pill info">${esc(s.hook_type || '?')}</span>
       ${s.paragraphs ?? '?'} paragraf · CTA=${s.cta_question ? 'tanya' : '-'}
       <div class="small faint trunc">${esc(p.hook || '')}</div>
     </div>`;
  }).join('') : '<div class="empty">Belum ada pola.</div>';
};

// --------------------------------------------------------------------- tabs
let currentPanel = null;

function showPanel(name) {
  if (!panels[name]) name = 'today';
  $$('.nav button').forEach((b) => b.classList.toggle('active', b.dataset.panel === name));
  $$('.panel').forEach((p) => p.classList.toggle('active', p.id === 'panel-' + name));
  if (location.hash.slice(1) !== name) history.replaceState(null, '', '#' + name);
  currentPanel = name;
  const fn = panels[name];
  if (fn) fn().catch((e) => toast(e.message, 'error'));
}

// Without this, changing the hash directly -- a bookmark, the browser's
// back/forward buttons, or any external link -- would not switch panels.
window.addEventListener('hashchange', () => {
  const name = location.hash.slice(1) || 'today';
  if (name !== currentPanel) showPanel(name);
});

// --------------------------------------------------------------------- scan
let scanTimer = null;

async function pollScan() {
  try {
    const s = await api('/api/scan');
    if (s.running) {
      setPill(`${s.stage} ${Math.round(s.progress * 100)}%`, 'info');
      $('#btn-scan').disabled = true;
      clearTimeout(scanTimer);
      scanTimer = setTimeout(pollScan, 700);
    } else {
      $('#btn-scan').disabled = false;
      setPill(s.error ? 'scan gagal' : 'siap', s.error ? 'danger' : '');
      if (s.last_result && s.last_result.elapsed_sec) {
        const r = s.last_result;
        toast(`Pindai selesai: ${r.agents || 0} agent, ${r.sessions || 0} sesi, ${r.repos || 0} repo (${r.elapsed_sec}s)`, 'ok');
        const active = $$('.panel.active').map((p) => p.id.replace('panel-', ''))[0];
        if (panels[active]) panels[active]();
      }
    }
  } catch (e) {
    setPill('terputus', 'danger');
  }
}

async function runScan() {
  try {
    await post('/api/scan', { stages: ['agents', 'repos', 'vault'] });
    toast('Pindai dimulai…');
    pollScan();
  } catch (e) { toast(e.message, 'error'); }
}

// --------------------------------------------------------------------- boot
function wire() {
  $('#nav').addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-panel]');
    if (btn) showPanel(btn.dataset.panel);
  });
  $('#btn-scan').addEventListener('click', runScan);

  // Delegated actions: done buttons, WA template buttons, Telegram test.
  document.addEventListener('click', async (e) => {
    const done = e.target.closest('[data-done]');
    if (done) {
      done.disabled = true;
      try {
        await post(`/api/task/${encodeURIComponent(done.dataset.done)}/done`);
        toast('Tugas ditandai selesai', 'ok');
        panels.tasks();
      } catch (err) { toast(err.message, 'error'); done.disabled = false; }
      return;
    }
    const wa = e.target.closest('[data-wa]');
    if (wa) { loadWa(wa.dataset.wa); return; }

    // --- LinkedIn: approve / reject / publish / catat URL --- //
    const liOk = e.target.closest('[data-li-ok]');
    if (liOk) {
      liOk.disabled = true;
      try {
        await post(`/api/linkedin/${liOk.dataset.liOk}/approve`);
        toast('Post disetujui', 'ok');
        panels.linkedin();
      } catch (err) { toast(err.message, 'error'); liOk.disabled = false; }
      return;
    }
    const liNo = e.target.closest('[data-li-no]');
    if (liNo) {
      liNo.disabled = true;
      try {
        await post(`/api/linkedin/${liNo.dataset.liNo}/reject`);
        toast('Post ditolak', 'warn');
        panels.linkedin();
      } catch (err) { toast(err.message, 'error'); liNo.disabled = false; }
      return;
    }
    const liPub = e.target.closest('[data-li-pub]');
    if (liPub) {
      liPub.disabled = true;
      try {
        const r = await post(`/api/linkedin/${liPub.dataset.liPub}/publish`,
                             { browser: true });
        toast(r.copied
          ? 'Teks disalin ke clipboard + composer LinkedIn dibuka. Tempel, lalu tekan publish.'
          : 'Clipboard gagal diisi — salin manual dari detail post.', r.copied ? 'ok' : 'warn');
        panels.linkedin();
      } catch (err) { toast(err.message, 'error'); liPub.disabled = false; }
      return;
    }
    const liUrl = e.target.closest('[data-li-url]');
    if (liUrl) {
      const url = prompt('URL post yang sudah tayang:');
      if (url === null) return;
      try {
        await post(`/api/linkedin/${liUrl.dataset.liUrl}/published`, { url });
        toast('URL tercatat', 'ok');
        panels.linkedin();
      } catch (err) { toast(err.message, 'error'); }
      return;
    }

    if (e.target.id === 'btn-tg-test') {
      try {
        const r = await post('/api/telegram/test');
        toast(r.ok ? 'Pesan tes terkirim' : (r.instructions || 'Belum terkonfigurasi'), r.ok ? 'ok' : 'warn');
      } catch (err) { toast(err.message, 'error'); }
    }
  });

  $('#btn-add-task').addEventListener('click', async () => {
    const input = $('#task-title');
    const title = input.value.trim();
    if (!title) { input.focus(); return; }
    try {
      await post('/api/task', { title });
      input.value = '';
      toast('Tugas dibuat', 'ok');
      panels.tasks();
    } catch (e) { toast(e.message, 'error'); }
  });
  $('#task-title').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('#btn-add-task').click(); });

  // --- LinkedIn panel --- //
  $('#btn-li-propose').addEventListener('click', async () => {
    const btn = $('#btn-li-propose');
    btn.disabled = true;
    try {
      const r = await post('/api/linkedin/propose', { count: 2, notify: true });
      const ids = (r.posts || []).map((p) => '#' + p.id).join(', ');
      toast(`Diusulkan: ${ids || 'tidak ada'} — cek Telegram untuk tombol approve`, 'ok');
      panels.linkedin();
    } catch (e) { toast(e.message, 'error'); }
    finally { btn.disabled = false; }
  });

  $('#btn-li-analyze').addEventListener('click', async () => {
    const box = $('#li-analyze-text');
    const text = box.value.trim();
    if (!text) { box.focus(); return; }
    const btn = $('#btn-li-analyze');
    btn.disabled = true;
    try {
      const r = await post('/api/linkedin/analyze', { text, source: 'dashboard' });
      const s = r.pattern || {};
      toast(`Pola disimpan: hook=${s.hook_type}, ${s.paragraphs} paragraf`, 'ok');
      box.value = '';
      panels.linkedin();
    } catch (e) { toast(e.message, 'error'); }
    finally { btn.disabled = false; }
  });

  $('#btn-li-schedule').addEventListener('click', async () => {
    const id = Number($('#li-sched-id').value);
    const when = $('#li-sched-when').value.trim();
    if (!id || !when) { toast('Isi id post dan waktunya', 'warn'); return; }
    try {
      const r = await post(`/api/linkedin/${id}/schedule`, { when });
      const t = r.post && r.post.scheduled_at;
      toast(`#${id} dijadwalkan ${t ? fmt.date(t) : ''}`, 'ok');
      panels.linkedin();
    } catch (e) { toast(e.message, 'error'); }
  });

  $('#btn-li-metrics').addEventListener('click', async () => {
    const id = Number($('#li-metric-id').value);
    if (!id) { $('#li-metric-id').focus(); return; }
    const body = {
      impressions: $('#li-metric-imp').value || null,
      reactions: $('#li-metric-react').value || null,
      comments: $('#li-metric-comm').value || null,
    };
    for (const k of Object.keys(body)) if (body[k] == null) delete body[k];
    if (!Object.keys(body).length) { toast('Isi minimal satu angka metrik', 'warn'); return; }
    try {
      await post(`/api/linkedin/${id}/metrics`, body);
      toast(`Metrik #${id} tercatat (kolom kosong tetap DATA NOT PUBLICLY AVAILABLE)`, 'ok');
      panels.linkedin();
    } catch (e) { toast(e.message, 'error'); }
  });

  $('#btn-capture').addEventListener('click', async () => {
    const text = $('#cap-text').value.trim();
    if (!text && !pendingFiles.length) { $('#cap-text').focus(); return; }
    const btn = $('#btn-capture');
    btn.disabled = true;
    try {
      // Berkas (paste/drag) diunggah dulu, embed-nya digabung ke satu note.
      const embeds = [];
      for (const f of pendingFiles.splice(0)) {
        const asset = await uploadFile(f, '');
        embeds.push(`![[${asset}]]`);
        renderChips();
      }
      const full = [text, ...embeds].filter(Boolean).join('\n\n');
      const r = await post('/api/insight', {
        text: full,
        title: $('#cap-title').value.trim(),
        tags: $('#cap-tags').value.split(',').map((t) => t.trim()).filter(Boolean),
        source: 'dashboard',
      });
      $('#cap-text').value = ''; $('#cap-title').value = ''; $('#cap-tags').value = '';
      renderChips();
      toast(`Tersimpan: ${r.name}`, 'ok');
      panels.insights();
    } catch (e) { toast(e.message, 'error'); }
    finally { btn.disabled = false; }
  });
  $('#cap-text').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) $('#btn-capture').click();
  });

  // -- Gambar: Ctrl+V / drag-drop ke panel Catat -> 90_Assets + embed --
  const pendingFiles = [];
  const MAX_FILE = 8 * 1024 * 1024;

  function renderChips() {
    const box = $('#cap-files');
    if (!box) return;
    box.innerHTML = '';
    pendingFiles.forEach((f, i) => {
      const chip = document.createElement('span');
      chip.className = 'chip';
      const label = document.createElement('span');
      label.textContent = '📎 ' + f.name;
      const x = document.createElement('button');
      x.textContent = '✕';
      x.title = 'hapus';
      x.onclick = () => { pendingFiles.splice(i, 1); renderChips(); };
      chip.appendChild(label);
      if (f.type.startsWith('image/')) {
        const img = document.createElement('img');
        img.src = URL.createObjectURL(f);
        chip.appendChild(img);
      }
      chip.appendChild(x);
      box.appendChild(chip);
    });
  }

  function addFiles(files) {
    let added = 0;
    for (const f of files) {
      if (pendingFiles.length >= 5) { toast('Maks 5 berkas per catatan', 'error'); break; }
      if (f.size > MAX_FILE) { toast(`${f.name}: melebihi 8 MB`, 'error'); continue; }
      pendingFiles.push(f);
      added++;
    }
    if (added) { renderChips(); toast(`${added} berkas siap dikirim`, 'ok'); }
  }

  function readAsBase64(file) {
    return new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(String(r.result).split(',', 2)[1] || '');
      r.onerror = () => reject(new Error('gagal membaca ' + file.name));
      r.readAsDataURL(file);
    });
  }

  async function uploadFile(file, text) {
    const data = await readAsBase64(file);
    const r = await post('/api/upload', { filename: file.name, data, text });
    return r.asset;
  }

  const capText = $('#cap-text');
  if (capText) {
    capText.addEventListener('paste', (e) => {
      const files = e.clipboardData ? Array.from(e.clipboardData.files || []) : [];
      if (files.length) { e.preventDefault(); addFiles(files); }
    });
  }
  const drop = $('#cap-drop');
  if (drop) {
    drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('over'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('over'));
    drop.addEventListener('drop', (e) => {
      e.preventDefault();
      drop.classList.remove('over');
      addFiles(e.dataTransfer ? Array.from(e.dataTransfer.files || []) : []);
    });
  }

  let searchTimer;
  $('#search-box').addEventListener('input', (e) => {    clearTimeout(searchTimer);
    const term = e.target.value.trim();
    if (term.length < 2) { $('#search-results').innerHTML = ''; return; }
    searchTimer = setTimeout(async () => {
      try {
        const r = await api('/api/search?q=' + encodeURIComponent(term) + '&limit=20');
        $('#search-results').innerHTML = r.results.length
          ? r.results.map((x) => `
              <div style="padding:7px 0;border-bottom:1px solid var(--line-soft)">
                <div class="trunc"><b>${esc(x.title)}</b></div>
                <div class="small faint trunc">${esc(x.excerpt)}</div>
                <div class="mono small faint">${esc(x.path)}</div>
              </div>`).join('')
          : '<div class="empty">Tidak ada hasil.</div>';
      } catch (err) { $('#search-results').innerHTML = `<div class="empty">${esc(err.message)}</div>`; }
    }, 260);
  });

  $('#btn-pdf').addEventListener('click', async () => {
    const btn = $('#btn-pdf');
    btn.disabled = true;
    $('#pdf-status').innerHTML = '<span class="spinner"></span> membuat…';
    try {
      const r = await post('/api/logbook/pdf', {
        nama: $('#lb-nama').value, nim: $('#lb-nim').value, pembimbing: $('#lb-pembimbing').value,
      });
      if (r.ok) {
        $('#pdf-status').textContent = `${r.size_kb} KB · ${r.browser}`;
        $('#btn-open-pdf').disabled = false;
        $('#btn-open-pdf').onclick = () => window.open('file:///' + r.pdf.replace(/\\/g, '/'), '_blank');
        toast('PDF siap', 'ok');
      } else {
        $('#pdf-status').textContent = r.reason || 'gagal';
        toast('PDF gagal: ' + (r.reason || ''), 'error');
      }
    } catch (e) { toast(e.message, 'error'); }
    finally { btn.disabled = false; }
  });

  $('#btn-plan').addEventListener('click', async () => {
    const btn = $('#btn-plan');
    btn.disabled = true;
    try {
      const r = await post('/api/logbook/plan', {});
      toast(`${r.created} pengingat logbook dibuat`, 'ok');
      panels.logbook();
    } catch (e) { toast(e.message, 'error'); }
    finally { btn.disabled = false; }
  });

  $('#btn-copy-wa').addEventListener('click', async () => {
    const text = $('#wa-text').textContent;
    try {
      await navigator.clipboard.writeText(text);
      toast('Tersalin ke clipboard', 'ok');
    } catch {
      // Clipboard API needs a secure context; fall back to a selection copy.
      const range = document.createRange();
      range.selectNodeContents($('#wa-text'));
      const sel = window.getSelection();
      sel.removeAllRanges(); sel.addRange(range);
      toast('Diseleksi — tekan Ctrl+C', 'warn');
    }
  });

  ['#session-filter', '#repo-filter'].forEach((sel) => {
    $(sel).addEventListener('input', () => {
      const active = $$('.panel.active').map((p) => p.id.replace('panel-', ''))[0];
      if (panels[active]) panels[active]();
    });
  });

  ['#wa-nama', '#wa-nim', '#wa-pembimbing'].forEach((sel) => {
    $(sel).addEventListener('change', () => {
      const activeBtn = $('[data-wa]');
      if (activeBtn) loadWa(activeBtn.dataset.wa);
    });
  });
}

function tickClock() {
  const now = new Date();
  $('#clock').textContent = now.toLocaleString('id-ID', {
    weekday: 'short', day: '2-digit', month: 'short',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
  });
}

function boot() {
  capturePairingTokenFromUrl();
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  }
  wire();
  tickClock();
  setInterval(tickClock, 1000);
  showPanel(location.hash.slice(1) || 'today');
  pollScan();
  setInterval(() => { if ($$('.panel.active')[0]?.id !== 'panel-today') return; }, 60000);
  // Refresh the Today panel every 90s so counts stay honest without manual reload.
  setInterval(() => {
    const active = $$('.panel.active').map((p) => p.id.replace('panel-', ''))[0];
    if (active === 'today') panels.today().catch(() => {});
    if (active === 'activity') panels.activity().catch(() => {});
  }, 90000);
}

document.addEventListener('DOMContentLoaded', boot);
