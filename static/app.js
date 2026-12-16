let authToken = localStorage.getItem('wq_token') || '';
let allClubs = [];
let allCompetitions = [];

function toggleMobileMenu() {
  document.getElementById('main-nav').classList.toggle('open');
}

function showTab(tabName) {
  document.querySelectorAll('.section').forEach(sec => sec.classList.remove('active'));
  document.querySelectorAll('nav button').forEach(btn => btn.classList.remove('active'));
  const target = document.getElementById('tab-' + tabName);
  if (target) target.classList.add('active');
  const navBtn = document.getElementById('nav-' + tabName);
  if (navBtn) navBtn.classList.add('active');
  document.getElementById('main-nav').classList.remove('open');

  if (tabName === 'players') loadPublicPlayers();
  if (tabName === 'clubs') loadClubs();
  if (tabName === 'live') loadLiveMatches();
  if (tabName === 'competitions') loadCompetitions();
  if (tabName === 'fixtures') loadStandingsAndMatches();
  if (tabName === 'news') loadNews();
  if (tabName === 'archives') loadArchives();
  if (tabName === 'admin' && authToken) loadAdminDashboard();
}

function showAdminPanel(panelName) {
  document.querySelectorAll('.admin-panel').forEach(p => p.style.display = 'none');
  const target = document.getElementById('panel-' + panelName);
  if (target) target.style.display = 'block';
  if (panelName === 'manage-matches') loadAdminMatches();
  if (panelName === 'security-backups') loadAuditLogs();
}

async function loadInitialData() {
  try {
    const res = await fetch('/api/public/summary');
    if (res.ok) {
      const data = await res.json();
      document.getElementById('home-players').textContent = data.total_players ?? 0;
      document.getElementById('home-clubs').textContent = data.total_clubs ?? 0;
      document.getElementById('home-comps').textContent = data.total_competitions ?? 4;
      document.getElementById('home-live').textContent = data.live_matches ?? 0;
    }
  } catch (e) {}
  await loadClubs();
  await loadCompetitions();
  await loadNews();
}

async function loadClubs() {
  try {
    const res = await fetch('/api/public/clubs');
    if (!res.ok) return;
    allClubs = await res.json();

    const pubSelect = document.getElementById('pub-club');
    const admSelect = document.getElementById('p-club');
    const mHome = document.getElementById('m-home');
    const mAway = document.getElementById('m-away');
    pubSelect.innerHTML = '<option value="">All Clubs</option>';
    if (admSelect) admSelect.innerHTML = '';
    if (mHome) mHome.innerHTML = '';
    if (mAway) mAway.innerHTML = '';

    allClubs.forEach(c => {
      pubSelect.innerHTML += `<option value="${c.id}">${c.name}</option>`;
      if (admSelect) admSelect.innerHTML += `<option value="${c.id}">${c.name} (${c.code} - ${c.scope})</option>`;
      if (mHome) mHome.innerHTML += `<option value="${c.id}">${c.name}</option>`;
      if (mAway) mAway.innerHTML += `<option value="${c.id}">${c.name}</option>`;
    });

    renderClubs();
  } catch (e) {}
}

function renderClubs() {
  const grid = document.getElementById('clubs-cards-grid');
  const scopeFilter = (document.getElementById('club-scope-filter')?.value || '').toLowerCase();
  const q = (document.getElementById('club-search-input')?.value || '').trim().toLowerCase();

  const filtered = allClubs.filter(c => {
    const matchesScope = !scopeFilter || (c.scope || '').toLowerCase() === scopeFilter;
    const matchesQ = !q || c.name.toLowerCase().includes(q) || c.code.toLowerCase().includes(q);
    return matchesScope && matchesQ;
  });

  if (!filtered.length) {
    grid.innerHTML = '<p class="muted">No matching clubs found.</p>';
    return;
  }

  grid.innerHTML = filtered.map(c => {
    const total = (c.u17_count ?? 0) + (c.senior_count ?? 0);
    return `
      <div class="club-card">
        <div class="club-head">
          ${c.logo_url ? `<img src="${c.logo_url}" class="club-logo" alt="${c.name}" />` : ''}
          <div>
            <strong style="font-size:1.05rem;color:var(--navy);">${c.name}</strong>
            <div style="font-size:0.76rem;color:var(--muted);">Code: <strong>${c.code}</strong> &bull; Category: <strong>${c.scope}</strong> &bull; Founded: <strong>${c.founded_year || 'Unverified'}</strong></div>
          </div>
        </div>
        <p class="muted" style="margin-bottom:0.45rem;">${c.history ? c.history : 'Official historical profile pending verified documentation.'}</p>
        ${c.achievements ? `<p style="font-size:0.82rem;margin-bottom:0.45rem;"><strong>Achievements:</strong> ${c.achievements}</p>` : ''}
        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:0.5rem;padding-top:0.5rem;border-top:1px solid var(--border);font-size:0.8rem;">
          <span>Squad: <strong>${total}</strong> (Senior: ${c.senior_count ?? 0}, U17: ${c.u17_count ?? 0})</span>
          <button class="btn btn-sm btn-outline" onclick="filterClubPlayers(${c.id})">View Squad</button>
        </div>
      </div>
    `;
  }).join('');
}

function filterClubPlayers(clubId) {
  showTab('players');
  document.getElementById('pub-club').value = String(clubId);
  loadPublicPlayers();
}

async function loadPublicPlayers() {
  const search = document.getElementById('pub-search').value.trim();
  const clubId = document.getElementById('pub-club').value;
  const cat = document.getElementById('pub-cat').value;
  const params = new URLSearchParams();
  if (search) params.append('q', search);
  if (clubId) params.append('club_id', clubId);
  if (cat) params.append('category', cat);

  try {
    const res = await fetch('/api/public/players?' + params.toString());
    const tbody = document.getElementById('pub-players-body');
    if (!res.ok) return;
    const players = await res.json();
    if (!players.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="muted">No matching players found.</td></tr>';
      return;
    }
    tbody.innerHTML = players.map(p => `
      <tr>
        <td><strong>${p.reg_number}</strong></td>
        <td>${p.full_name}</td>
        <td>${p.club_name || '-'}</td>
        <td>${p.position}</td>
        <td>${p.category}</td>
        <td>${p.age} yrs</td>
        <td>${p.indigene_lga || 'Aliero'}</td>
        <td><span class="badge ${p.status === 'ACTIVE' ? 'badge-valid' : 'badge-suspended'}">${p.status}</span></td>
      </tr>
    `).join('');
  } catch (e) {}
}

async function loadCompetitions() {
  try {
    const res = await fetch('/api/public/competitions');
    if (!res.ok) return;
    allCompetitions = await res.json();

    const fSelect = document.getElementById('fixtures-comp-select');
    const mSelect = document.getElementById('m-comp');
    if (fSelect) fSelect.innerHTML = '';
    if (mSelect) mSelect.innerHTML = '';

    allCompetitions.forEach(c => {
      if (fSelect) fSelect.innerHTML += `<option value="${c.id}">${c.name} (${c.season})</option>`;
      if (mSelect) mSelect.innerHTML += `<option value="${c.id}">${c.name} (${c.season})</option>`;
    });

    const grid = document.getElementById('competitions-grid');
    grid.innerHTML = allCompetitions.map(c => `
      <div class="stat-box gold">
        <div class="lbl">${c.format_type} &bull; ${c.status}</div>
        <div class="num" style="font-size:1.1rem;margin:0.2rem 0;">${c.name} (${c.season})</div>
        <p class="muted">${c.description || ''}</p>
        ${c.champion ? `<p style="font-size:0.82rem;margin-top:0.35rem;"><strong>Champion:</strong> ${c.champion}</p>` : ''}
      </div>
    `).join('');
  } catch (e) {}
}

async function loadLiveMatches() {
  try {
    const res = await fetch('/api/public/matches?status=LIVE');
    const box = document.getElementById('live-matches-container');
    if (!res.ok) return;
    const matches = await res.json();
    if (!matches.length) {
      box.innerHTML = '<div class="alert alert-ok">No matches are currently live. Check Fixtures &amp; Results for upcoming kick-off times.</div>';
      return;
    }
    box.innerHTML = matches.map(m => `
      <div class="match-card" style="border-left:4px solid var(--danger);">
        <div style="font-size:0.76rem;font-weight:700;color:var(--danger);">${m.competition_name} &bull; ${m.stage} &bull; LIVE</div>
        <div style="font-size:1.15rem;font-weight:800;margin:0.35rem 0;">${m.home_club} ${m.home_score} - ${m.away_score} ${m.away_club}</div>
        ${m.goalscorers ? `<div class="muted">Goalscorers: ${m.goalscorers}</div>` : ''}
      </div>
    `).join('');
  } catch (e) {}
}

async function loadStandingsAndMatches() {
  const compId = document.getElementById('fixtures-comp-select').value;
  if (!compId) return;

  try {
    const sRes = await fetch('/api/public/standings/' + compId);
    const sBody = document.getElementById('standings-body');
    if (sRes.ok) {
      const rows = await sRes.json();
      if (!rows.length) {
        sBody.innerHTML = '<tr><td colspan="10" class="muted">No completed league/group matches yet for this competition.</td></tr>';
      } else {
        sBody.innerHTML = rows.map((r, i) => `
          <tr>
            <td><strong>${i + 1}</strong></td>
            <td><strong>${r.club_name}</strong></td>
            <td>${r.p}</td><td>${r.w}</td><td>${r.d}</td><td>${r.l}</td>
            <td>${r.gf}</td><td>${r.ga}</td><td>${r.gd}</td>
            <td><strong>${r.pts}</strong></td>
          </tr>
        `).join('');
      }
    }

    const mRes = await fetch('/api/public/matches?competition_id=' + compId);
    const mList = document.getElementById('matches-full-list');
    if (mRes.ok) {
      const matches = await mRes.json();
      if (!matches.length) {
        mList.innerHTML = '<p class="muted">No fixtures scheduled yet for this competition.</p>';
      } else {
        mList.innerHTML = matches.map(m => `
          <div class="match-card">
            <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:0.4rem;">
              <span style="font-size:0.78rem;font-weight:700;color:var(--navy);">${m.stage} &bull; ${m.match_date} (${m.kickoff_time}) &bull; ${m.venue}</span>
              <span class="badge ${m.status === 'LIVE' ? 'badge-live' : (m.status === 'COMPLETED' ? 'badge-valid' : 'badge-warn')}">${m.status}</span>
            </div>
            <div style="font-size:1.05rem;font-weight:800;margin:0.35rem 0;">
              ${m.home_club} ${m.status === 'SCHEDULED' ? 'vs' : m.home_score + ' - ' + m.away_score} ${m.away_club}
            </div>
            ${m.goalscorers ? `<div class="muted">Goalscorers: ${m.goalscorers}</div>` : ''}
            ${m.match_report ? `<div class="muted" style="margin-top:0.2rem;">Report: ${m.match_report}</div>` : ''}
          </div>
        `).join('');
      }
    }
  } catch (e) {}
}

async function loadNews() {
  try {
    const res = await fetch('/api/public/news');
    if (!res.ok) return;
    const posts = await res.json();
    const list = document.getElementById('news-list');
    const preview = document.getElementById('home-news-preview');
    if (!posts.length) {
      list.innerHTML = '<p class="muted">No news articles published yet.</p>';
      return;
    }
    if (preview) {
      preview.innerHTML = `<strong>${posts[0].title}</strong><p style="margin-top:0.25rem;">${posts[0].summary}</p>`;
    }
    list.innerHTML = posts.map(n => `
      <div class="stat-box" style="margin-bottom:0.8rem;">
        <div class="lbl">${n.category} &bull; ${n.published_at}</div>
        <div class="num" style="font-size:1.05rem;margin:0.2rem 0;">${n.title}</div>
        <p class="muted">${n.summary}</p>
      </div>
    `).join('');
  } catch (e) {}
}

async function loadArchives() {
  try {
    const res = await fetch('/api/public/archives');
    const list = document.getElementById('archives-list');
    if (!res.ok) return;
    const items = await res.json();
    if (!items.length) {
      list.innerHTML = '<p class="muted">No historical archive entries recorded yet.</p>';
      return;
    }
    list.innerHTML = items.map(a => `
      <div class="stat-box gold" style="margin-bottom:0.8rem;">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <span class="lbl">${a.year_or_era} &bull; ${a.category}</span>
          <span class="badge ${a.verification_status === 'Verified' ? 'badge-valid' : 'badge-warn'}">${a.verification_status}</span>
        </div>
        <div class="num" style="font-size:1.05rem;margin:0.2rem 0;">${a.title}</div>
        <p class="muted">${a.details}</p>
      </div>
    `).join('');
  } catch (e) {}
}

async function verifyPlayer(codeOverride) {
  const regNo = (codeOverride || document.getElementById('verify-input').value).trim().toUpperCase();
  const out = document.getElementById('verify-output');
  if (!regNo) {
    out.innerHTML = '<div class="alert alert-err" style="margin-top:0.75rem;">Please enter an AFA Registration Number.</div>';
    return;
  }
  out.innerHTML = '<p class="muted" style="margin-top:0.75rem;">Verifying with AFA registry...</p>';
  try {
    const res = await fetch('/api/public/verify/' + encodeURIComponent(regNo));
    if (!res.ok) {
      out.innerHTML = '<div class="alert alert-err" style="margin-top:0.75rem;">No official AFA record found for <strong>' + regNo + '</strong>.</div>';
      return;
    }
    const p = await res.json();
    const isValid = p.status === 'ACTIVE';
    out.innerHTML = `
      <div class="verify-box">
        <div class="verify-head">
          <img src="/static/afa_logo.png" onerror="this.style.display='none'" alt="AFA" />
          <div>
            <strong>ALIERO FOOTBALL ASSOCIATION (AFA)</strong>
            <div style="font-size:0.74rem;color:var(--gold);">OFFICIAL PLAYER ID VERIFICATION</div>
          </div>
        </div>
        <div class="verify-body">
          ${p.photo_url ? `<img src="${p.photo_url}" class="verify-photo" alt="Player Photo" />` : ''}
          <h3>${p.full_name}</h3>
          <p><strong>Reg. No.:</strong> ${p.reg_number}</p>
          <p><strong>Club:</strong> ${p.club_name}</p>
          <p><strong>Category:</strong> ${p.category} &bull; <strong>Position:</strong> ${p.position}</p>
          <p><strong>Valid Until:</strong> ${p.expiry_date}</p>
          <div style="margin-top:0.65rem;">
            <span class="badge ${isValid ? 'badge-valid' : 'badge-suspended'}">${isValid ? 'VERIFIED & ACTIVE' : p.status}</span>
          </div>
          <p class="muted" style="font-size:0.72rem;margin-top:0.75rem;">Issuing Authority: Aliero Football Association (AFA) &bull; Hosted on WorldclassQwallo</p>
        </div>
      </div>
    `;
  } catch (e) {
    out.innerHTML = '<div class="alert alert-err" style="margin-top:0.75rem;">Network error while verifying ID. Please retry.</div>';
  }
}

async function adminLogin() {
  const username = document.getElementById('login-user').value.trim();
  const password = document.getElementById('login-pass').value.trim();
  const msg = document.getElementById('login-msg');
  const btn = document.getElementById('login-btn');
  msg.innerHTML = '';
  btn.textContent = 'Connecting...';
  btn.disabled = true;

  const form = new URLSearchParams();
  form.append('username', username);
  form.append('password', password);

  try {
    const res = await fetch('/api/auth/login', { method: 'POST', body: form });
    const data = await res.json();
    if (!res.ok) {
      msg.innerHTML = `<div class="alert alert-err">${data.detail || 'Invalid username or password'}</div>`;
      return;
    }
    authToken = data.access_token;
    localStorage.setItem('wq_token', authToken);
    document.getElementById('admin-welcome').textContent = `Signed in as ${data.full_name} (${data.role})`;
    loadAdminDashboard();
  } catch (e) {
    msg.innerHTML = '<div class="alert alert-err">Slow network or server waking up. Wait 15 seconds and tap Sign In again.</div>';
  } finally {
    btn.textContent = 'Sign In to Dashboard';
    btn.disabled = false;
  }
}

function adminLogout() {
  authToken = '';
  localStorage.removeItem('wq_token');
  document.getElementById('admin-dashboard').style.display = 'none';
  document.getElementById('admin-login-box').style.display = 'block';
}

async function loadAdminDashboard() {
  document.getElementById('admin-login-box').style.display = 'none';
  document.getElementById('admin-dashboard').style.display = 'block';
  document.getElementById('panel-manage-players').style.display = 'block';
  try {
    const res = await fetch('/api/admin/players', {
      headers: { 'Authorization': 'Bearer ' + authToken }
    });
    if (res.status === 401) { adminLogout(); return; }
    const players = await res.json();
    const tbody = document.getElementById('admin-players-body');
    if (!players.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="muted">No players registered yet.</td></tr>';
      return;
    }
    tbody.innerHTML = players.map(p => `
      <tr>
        <td><strong>${p.reg_number}</strong></td>
        <td>${p.full_name}</td>
        <td>${p.club_name || '-'}</td>
        <td>${p.category}</td>
        <td>${p.age} yrs</td>
        <td>${p.indigene_lga || 'Aliero'}</td>
        <td>${p.expiry_date}</td>
        <td><a class="btn btn-sm btn-gold" href="/api/admin/players/${p.id}/card?token=${authToken}" target="_blank">Download PDF</a></td>
      </tr>
    `).join('');
  } catch (e) {}
}

async function registerClub() {
  const msg = document.getElementById('club-msg');
  const fd = new FormData();
  fd.append('name', document.getElementById('c-name').value.trim());
  fd.append('code', document.getElementById('c-code').value.trim().toUpperCase());
  fd.append('category_scope', document.getElementById('c-scope').value);
  fd.append('founded_year', document.getElementById('c-founded').value.trim() || 'Unverified');
  fd.append('history', document.getElementById('c-history').value.trim());
  fd.append('achievements', document.getElementById('c-trophies').value.trim());
  const logoFile = document.getElementById('c-logo').files[0];
  if (logoFile) fd.append('logo', logoFile);

  try {
    const res = await fetch('/api/admin/clubs', {
      method: 'POST',
      headers: { 'Authorization': 'Bearer ' + authToken },
      body: fd
    });
    const data = await res.json();
    if (!res.ok) {
      msg.innerHTML = `<div class="alert alert-err">${data.detail || 'Club registration failed'}</div>`;
      return;
    }
    msg.innerHTML = `<div class="alert alert-ok">Added club <strong>${data.name}</strong> (${data.code})!</div>`;
    document.getElementById('c-name').value = '';
    document.getElementById('c-code').value = '';
    document.getElementById('c-history').value = '';
    document.getElementById('c-trophies').value = '';
    await loadInitialData();
  } catch (e) {
    msg.innerHTML = '<div class="alert alert-err">Network error while saving club.</div>';
  }
}

async function registerPlayer() {
  const msg = document.getElementById('reg-msg');
  const fd = new FormData();
  fd.append('full_name', document.getElementById('p-name').value.trim());
  fd.append('dob', document.getElementById('p-dob').value);
  fd.append('category', document.getElementById('p-cat').value);
  fd.append('club_id', document.getElementById('p-club').value);
  fd.append('position', document.getElementById('p-pos').value);
  fd.append('indigene_lga', document.getElementById('p-lga').value.trim() || 'Aliero');
  const customReg = document.getElementById('p-custom-reg').value.trim();
  if (customReg) fd.append('custom_reg_number', customReg);
  const photoFile = document.getElementById('p-photo').files[0];
  if (photoFile) fd.append('photo', photoFile);

  try {
    const res = await fetch('/api/admin/players', {
      method: 'POST',
      headers: { 'Authorization': 'Bearer ' + authToken },
      body: fd
    });
    const data = await res.json();
    if (!res.ok) {
      msg.innerHTML = `<div class="alert alert-err">${data.detail || 'Registration failed'}</div>`;
      return;
    }
    msg.innerHTML = `<div class="alert alert-ok">Registered <strong>${data.full_name}</strong> (${data.reg_number}) &bull; Valid until ${data.expiry_date}!</div>`;
    document.getElementById('p-name').value = '';
    document.getElementById('p-custom-reg').value = '';
    loadAdminDashboard();
    loadInitialData();
  } catch (e) {
    msg.innerHTML = '<div class="alert alert-err">Error submitting player registration.</div>';
  }
}

async function createMatch() {
  const msg = document.getElementById('match-msg');
  const fd = new FormData();
  fd.append('competition_id', document.getElementById('m-comp').value);
  fd.append('stage', document.getElementById('m-stage').value);
  fd.append('home_club_id', document.getElementById('m-home').value);
  fd.append('away_club_id', document.getElementById('m-away').value);
  fd.append('match_date', document.getElementById('m-date').value);
  fd.append('kickoff_time', document.getElementById('m-time').value);
  fd.append('status', document.getElementById('m-status').value);
  fd.append('home_score', document.getElementById('m-hscore').value);
  fd.append('away_score', document.getElementById('m-ascore').value);
  fd.append('goalscorers', document.getElementById('m-scorers').value);
  fd.append('match_report', document.getElementById('m-report').value);

  try {
    const res = await fetch('/api/admin/matches', {
      method: 'POST',
      headers: { 'Authorization': 'Bearer ' + authToken },
      body: fd
    });
    const data = await res.json();
    if (!res.ok) {
      msg.innerHTML = `<div class="alert alert-err">${data.detail || 'Failed to save match'}</div>`;
      return;
    }
    msg.innerHTML = `<div class="alert alert-ok">Match #${data.id} saved (${data.status})!</div>`;
    loadAdminMatches();
    loadInitialData();
  } catch (e) {
    msg.innerHTML = '<div class="alert alert-err">Network error saving match.</div>';
  }
}

async function loadAdminMatches() {
  try {
    const res = await fetch('/api/public/matches');
    const box = document.getElementById('admin-matches-list');
    if (!res.ok) return;
    const matches = await res.json();
    if (!matches.length) {
      box.innerHTML = '<p class="muted">No fixtures recorded yet.</p>';
      return;
    }
    box.innerHTML = matches.map(m => `
      <div class="match-card">
        <strong>${m.competition_name} (${m.stage}) &mdash; ${m.match_date}</strong>
        <div style="margin:0.35rem 0;">${m.home_club} vs ${m.away_club}</div>
        <div class="form-grid">
          <div>
            <label>Status</label>
            <select id="upd-st-${m.id}">
              <option value="SCHEDULED" ${m.status === 'SCHEDULED' ? 'selected' : ''}>SCHEDULED</option>
              <option value="LIVE" ${m.status === 'LIVE' ? 'selected' : ''}>LIVE</option>
              <option value="COMPLETED" ${m.status === 'COMPLETED' ? 'selected' : ''}>COMPLETED</option>
            </select>
          </div>
          <div><label>Home</label><input type="number" id="upd-hs-${m.id}" value="${m.home_score}" /></div>
          <div><label>Away</label><input type="number" id="upd-as-${m.id}" value="${m.away_score}" /></div>
          <div><label>Goalscorers</label><input type="text" id="upd-gs-${m.id}" value="${m.goalscorers || ''}" /></div>
        </div>
        <button class="btn btn-sm btn-gold" style="margin-top:0.5rem;" onclick="updateMatchScore(${m.id})">Update Score</button>
      </div>
    `).join('');
  } catch (e) {}
}

async function updateMatchScore(matchId) {
  const fd = new FormData();
  fd.append('status', document.getElementById('upd-st-' + matchId).value);
  fd.append('home_score', document.getElementById('upd-hs-' + matchId).value);
  fd.append('away_score', document.getElementById('upd-as-' + matchId).value);
  fd.append('goalscorers', document.getElementById('upd-gs-' + matchId).value);

  const res = await fetch('/api/admin/matches/' + matchId, {
    method: 'PUT',
    headers: { 'Authorization': 'Bearer ' + authToken },
    body: fd
  });
  if (res.ok) {
    alert('Match score updated!');
    loadAdminMatches();
    loadInitialData();
  }
}

async function publishNews() {
  const msg = document.getElementById('news-msg');
  const fd = new FormData();
  fd.append('title', document.getElementById('n-title').value.trim());
  fd.append('category', document.getElementById('n-cat').value);
  fd.append('summary', document.getElementById('n-summary').value.trim());

  const res = await fetch('/api/admin/news', {
    method: 'POST',
    headers: { 'Authorization': 'Bearer ' + authToken },
    body: fd
  });
  const data = await res.json();
  if (!res.ok) {
    msg.innerHTML = `<div class="alert alert-err">${data.detail || 'Error publishing news'}</div>`;
    return;
  }
  msg.innerHTML = `<div class="alert alert-ok">Published: ${data.title}</div>`;
  document.getElementById('n-title').value = '';
  document.getElementById('n-summary').value = '';
  loadNews();
}

async function addArchive() {
  const msg = document.getElementById('arch-msg');
  const fd = new FormData();
  fd.append('title', document.getElementById('a-title').value.trim());
  fd.append('year_or_era', document.getElementById('a-year').value.trim());
  fd.append('verification_status', document.getElementById('a-verified').value);
  fd.append('details', document.getElementById('a-details').value.trim());

  const res = await fetch('/api/admin/archives', {
    method: 'POST',
    headers: { 'Authorization': 'Bearer ' + authToken },
    body: fd
  });
  const data = await res.json();
  if (!res.ok) {
    msg.innerHTML = `<div class="alert alert-err">${data.detail || 'Error saving archive'}</div>`;
    return;
  }
  msg.innerHTML = `<div class="alert alert-ok">Saved Archive: ${data.title}</div>`;
  document.getElementById('a-title').value = '';
  document.getElementById('a-details').value = '';
  loadArchives();
}

function downloadJsonBackup() {
  window.open('/api/admin/backup/json?token=' + encodeURIComponent(authToken), '_blank');
}

async function changeMyPassword() {
  const msg = document.getElementById('pw-msg');
  const fd = new FormData();
  fd.append('current_password', document.getElementById('pw-old').value);
  fd.append('new_password', document.getElementById('pw-new').value);

  const res = await fetch('/api/admin/change-password', {
    method: 'POST',
    headers: { 'Authorization': 'Bearer ' + authToken },
    body: fd
  });
  const data = await res.json();
  if (!res.ok) {
    msg.innerHTML = `<div class="alert alert-err">${data.detail || 'Password update failed'}</div>`;
    return;
  }
  msg.innerHTML = `<div class="alert alert-ok">${data.message}</div>`;
  document.getElementById('pw-old').value = '';
  document.getElementById('pw-new').value = '';
  loadAuditLogs();
}

async function createStaffUser() {
  const msg = document.getElementById('staff-msg');
  const fd = new FormData();
  fd.append('username', document.getElementById('u-user').value.trim());
  fd.append('full_name', document.getElementById('u-name').value.trim());
  fd.append('password', document.getElementById('u-pass').value);
  fd.append('role', document.getElementById('u-role').value);

  const res = await fetch('/api/admin/users', {
    method: 'POST',
    headers: { 'Authorization': 'Bearer ' + authToken },
    body: fd
  });
  const data = await res.json();
  if (!res.ok) {
    msg.innerHTML = `<div class="alert alert-err">${data.detail || 'Could not create administrator'}</div>`;
    return;
  }
  msg.innerHTML = `<div class="alert alert-ok">Created ${data.username} (${data.role})!</div>`;
  document.getElementById('u-user').value = '';
  document.getElementById('u-name').value = '';
  document.getElementById('u-pass').value = '';
  loadAuditLogs();
}

async function loadAuditLogs() {
  try {
    const res = await fetch('/api/admin/audit-logs', {
      headers: { 'Authorization': 'Bearer ' + authToken }
    });
    const tbody = document.getElementById('audit-logs-body');
    if (!res.ok) return;
    const logs = await res.json();
    if (!logs.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="muted">No activity logs yet.</td></tr>';
      return;
    }
    tbody.innerHTML = logs.map(l => `
      <tr>
        <td>${l.timestamp}</td>
        <td><strong>${l.actor}</strong></td>
        <td>${l.action}</td>
        <td>${l.target}</td>
        <td>${l.details}</td>
      </tr>
    `).join('');
  } catch (e) {}
}

window.addEventListener('DOMContentLoaded', () => {
  loadInitialData();
  loadPublicPlayers();
  const params = new URLSearchParams(window.location.search);
  const verifyCode = params.get('verify');
  if (verifyCode) {
    document.getElementById('verify-input').value = verifyCode;
    showTab('verify');
    verifyPlayer(verifyCode);
  }
});
document.addEventListener("DOMContentLoaded", function () {
  var bar = document.createElement("div");
  bar.className = "wq-bottom-nav";

  var leftTabs = [
    { id: "news", label: "News", ico: "ico-news" },
    { id: "players", label: "Players", ico: "ico-players" }
  ];
  var rightTabs = [
    { id: "clubs", label: "Clubs", ico: "ico-clubs" },
    { id: "fixtures", label: "Fixtures/Table", ico: "ico-fixtures" }
  ];

  function makeBtn(t) {
    var b = document.createElement("button");
    b.className = "wq-bnav-btn";
    b.setAttribute("data-bnav", t.id);
    var sp = document.createElement("span");
    sp.className = "wq-bnav-ico " + t.ico;
    var tx = document.createElement("span");
    tx.textContent = t.label;
    b.appendChild(sp);
    b.appendChild(tx);
    b.onclick = function () {
      if (typeof showTab === "function") showTab(t.id);
      document.querySelectorAll(".wq-bnav-btn").forEach(function (x) {
        x.classList.toggle("active", x.getAttribute("data-bnav") === t.id);
      });
    };
    return b;
  }

  leftTabs.forEach(function (t) { bar.appendChild(makeBtn(t)); });

  var centerBtn = document.createElement("button");
  centerBtn.className = "wq-bnav-center";
  centerBtn.setAttribute("aria-label", "Home");
  var logoImg = document.createElement("img");
  logoImg.src = "/static/wq_logo.png";
  logoImg.alt = "WorldclassQwallo";
  centerBtn.appendChild(logoImg);
  centerBtn.onclick = function () {
    if (typeof showTab === "function") showTab("home");
    document.querySelectorAll(".wq-bnav-btn").forEach(function (x) { x.classList.remove("active"); });
  };
  bar.appendChild(centerBtn);

  rightTabs.forEach(function (t) { bar.appendChild(makeBtn(t)); });
  document.body.appendChild(bar);
});
