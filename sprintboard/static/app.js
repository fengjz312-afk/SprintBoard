/* SprintBoard 前端：原生 JavaScript 单页应用，无第三方依赖。 */
'use strict';

const STATUS = { todo: '待办', doing: '进行中', testing: '测试中', done: '已上线' };
const SPRINT_STATUS = { planning: '规划中', active: '进行中', closed: '已关闭' };
const PRIORITY = { High: '高', Medium: '中', Low: '低' };
const POINTS = [0, 1, 2, 3, 5, 8, 13, 21];

const defaultFilters = { q: '', status: '', priority: '', sprint_id: '' };
const state = {
  user: null, projects: [], project: null, sprints: [], stories: [],
  tab: 'board', boardSprint: null, selectedSprint: null,
  filters: { ...defaultFilters },
};

/* ---------- 工具函数 ---------- */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function toast(msg, isError = false) {
  const t = $('#toast');
  t.textContent = msg;
  t.className = 'toast' + (isError ? ' error' : '');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.add('hidden'), 2600);
}
function initials(name) { return esc((name || '?').slice(0, 1).toUpperCase()); }
function avatars(list) {
  return `<div class="avatars">${list.map(a => `<span class="avatar" title="${esc(a.nickname)}">${initials(a.nickname)}</span>`).join('')}</div>`;
}

async function api(method, path, body) {
  const headers = {};
  const token = localStorage.getItem('sb_token');
  if (token) headers.Authorization = 'Bearer ' + token;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  const json = await res.json().catch(() => ({ success: false, message: '服务器响应异常' }));
  if (res.status === 401 && path !== '/api/auth/login') { logoutLocal(); }
  if (!json.success) throw new Error(json.message || '请求失败');
  return json.data;
}

/* ---------- 登录与注册 ---------- */
function showAuth() {
  $('#auth-view').classList.remove('hidden');
  $('#app-view').classList.add('hidden');
}
function logoutLocal() {
  localStorage.removeItem('sb_token');
  state.user = null;
  showAuth();
}
$$('[data-auth]').forEach(btn => btn.addEventListener('click', () => {
  $$('[data-auth]').forEach(b => b.classList.toggle('active', b === btn));
  $('#login-form').classList.toggle('hidden', btn.dataset.auth !== 'login');
  $('#register-form').classList.toggle('hidden', btn.dataset.auth !== 'register');
}));
$('#login-form').addEventListener('submit', async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    const data = await api('POST', '/api/auth/login', { account: f.get('account'), password: f.get('password') });
    localStorage.setItem('sb_token', data.token);
    await enterApp();
  } catch (err) { toast(err.message, true); }
});
$('#register-form').addEventListener('submit', async e => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target));
  try {
    await api('POST', '/api/auth/register', body);
    toast('注册成功，请登录');
    $('[data-auth="login"]').click();
    $('#login-form [name=account]').value = body.username;
  } catch (err) { toast(err.message, true); }
});
$('#logout-btn').addEventListener('click', async () => {
  try { await api('POST', '/api/auth/logout'); } catch (_) { /* 忽略 */ }
  logoutLocal();
});

/* ---------- 主界面 ---------- */
async function enterApp() {
  state.user = await api('GET', '/api/auth/me');
  $('#auth-view').classList.add('hidden');
  $('#app-view').classList.remove('hidden');
  $('#me').textContent = `${state.user.nickname}（${state.user.username}）`;
  await loadProjects();
}

async function loadProjects(selectId) {
  state.projects = await api('GET', '/api/projects');
  const saved = selectId || Number(localStorage.getItem('sb_project'));
  const target = state.projects.find(p => p.id === saved) || state.projects[0];
  renderProjectList(target && target.id);
  if (target) await openProject(target.id);
  else {
    state.project = null;
    $('#project-title').textContent = '';
    $('#content').innerHTML = '<div class="empty">还没有项目，点击左侧“＋”创建第一个项目吧。</div>';
  }
}

function renderProjectList(activeId) {
  $('#project-list').innerHTML = state.projects.map(p => `
    <li data-id="${p.id}" class="${p.id === activeId ? 'active' : ''}">
      <span>${esc(p.name)}</span><span class="code">${esc(p.code)}</span>
    </li>`).join('');
  $$('#project-list li').forEach(li => li.addEventListener('click', () => openProject(Number(li.dataset.id))));
}

async function openProject(id) {
  if (state.project?.id !== id) state.filters = { ...defaultFilters };
  localStorage.setItem('sb_project', id);
  state.project = await api('GET', `/api/projects/${id}`);
  renderProjectList(id);
  $('#project-title').textContent = `/ ${state.project.name}`;
  await refreshData();
  const active = state.sprints.find(s => s.status === 'active');
  state.boardSprint = active ? String(active.id) : '';
  state.selectedSprint = (active || state.sprints[state.sprints.length - 1] || {}).id || null;
  render();
}

async function refreshData() {
  const pid = state.project.id;
  [state.sprints, state.stories] = await Promise.all([
    api('GET', `/api/projects/${pid}/sprints`),
    api('GET', `/api/projects/${pid}/stories`),
  ]);
}

$$('#main-tabs .tab').forEach(btn => btn.addEventListener('click', () => {
  state.tab = btn.dataset.tab;
  $$('#main-tabs .tab').forEach(b => b.classList.toggle('active', b === btn));
  render();
}));

function render() {
  if (!state.project) return;
  const views = { board: renderBoard, backlog: renderBacklog, sprints: renderSprints, stats: renderStats, members: renderMembers };
  views[state.tab]();
}

function sprintOptions(selected, { all = false, backlog = false, onlyOpen = false } = {}) {
  let html = all ? `<option value="">全部故事</option>` : '';
  if (backlog) html += `<option value="backlog" ${selected === 'backlog' ? 'selected' : ''}>产品待办列表</option>`;
  for (const s of state.sprints) {
    if (onlyOpen && s.status === 'closed' && String(s.id) !== String(selected)) continue;
    html += `<option value="${s.id}" ${String(s.id) === String(selected) ? 'selected' : ''}>${esc(s.name)}（${SPRINT_STATUS[s.status]}）</option>`;
  }
  return html;
}

/* ---------- 看板 ---------- */
function renderBoard() {
  const sid = state.boardSprint;
  const stories = state.stories.filter(s => !sid || String(s.sprint_id) === sid);
  const cols = Object.keys(STATUS).map(st => {
    const items = stories.filter(s => s.status === st);
    const pts = items.reduce((a, s) => a + (s.points || 0), 0);
    return `<div class="column" data-status="${st}">
      <div class="column-head"><span><span class="status ${st}">${STATUS[st]}</span> ${items.length}</span><span class="sum">${pts} 点</span></div>
      ${items.map(cardHtml).join('')}
    </div>`;
  }).join('');
  $('#content').innerHTML = `
    <div class="toolbar">
      <label>迭代：</label><select id="board-sprint">${sprintOptions(sid, { all: true })}</select>
      <span class="muted">拖动卡片即可更新状态；标记“已上线”需满足完成的定义（已估算、有验收条件）</span>
      <span class="spacer"></span>
      <button class="btn primary" id="board-new">＋ 新建用户故事</button>
    </div>
    <div class="board">${cols}</div>`;
  $('#board-sprint').addEventListener('change', e => { state.boardSprint = e.target.value; renderBoard(); });
  $('#board-new').addEventListener('click', () => openStoryForm(null, { sprint_id: sid ? Number(sid) : null }));
  bindCards();
  $$('.column').forEach(col => {
    col.addEventListener('dragover', e => { e.preventDefault(); col.classList.add('drag-over'); });
    col.addEventListener('dragleave', () => col.classList.remove('drag-over'));
    col.addEventListener('drop', async e => {
      e.preventDefault();
      col.classList.remove('drag-over');
      const id = Number(e.dataTransfer.getData('text/plain'));
      const story = state.stories.find(s => s.id === id);
      if (!story || story.status === col.dataset.status) return;
      try {
        await api('PATCH', `/api/stories/${id}/status`, { status: col.dataset.status });
        toast(`${story.key} → ${STATUS[col.dataset.status]}`);
        await refreshData();
        renderBoard();
      } catch (err) { toast(err.message, true); }
    });
  });
}

function cardHtml(s) {
  return `<div class="card ${s.priority}" draggable="true" data-id="${s.id}">
    <div class="key">${esc(s.key)}${s.category ? ' · ' + esc(s.category) : ''}</div>
    <div class="title">${esc(s.title)}</div>
    <div class="meta">
      <span><span class="prio ${s.priority}">${PRIORITY[s.priority]}</span>
        <span class="chip points">${s.points ?? '?'} 点</span></span>
      ${avatars(s.assignees)}
    </div></div>`;
}

function bindCards() {
  $$('.card').forEach(card => {
    card.addEventListener('dragstart', e => e.dataTransfer.setData('text/plain', card.dataset.id));
    card.addEventListener('click', () => openStoryView(Number(card.dataset.id)));
  });
}

/* ---------- 产品待办列表 ---------- */
function renderBacklog() {
  const f = state.filters;
  const q = f.q.trim().toLowerCase();
  const rows = state.stories.filter(s =>
    (!q || s.title.toLowerCase().includes(q) || s.key.toLowerCase().includes(q)) &&
    (!f.status || s.status === f.status) &&
    (!f.priority || s.priority === f.priority) &&
    (!f.sprint_id || (f.sprint_id === 'backlog' ? s.sprint_id === null : String(s.sprint_id) === f.sprint_id)));
  $('#content').innerHTML = `
    <div class="toolbar">
      <input id="f-q" placeholder="搜索标题或编号" value="${esc(f.q)}">
      <select id="f-status"><option value="">全部状态</option>${Object.entries(STATUS).map(([k, v]) => `<option value="${k}" ${f.status === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
      <select id="f-priority"><option value="">全部优先级</option>${Object.entries(PRIORITY).map(([k, v]) => `<option value="${k}" ${f.priority === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
      <select id="f-sprint">${sprintOptions(f.sprint_id, { all: true, backlog: true })}</select>
      <span class="spacer"></span>
      <button class="btn" id="export-btn">导出用户故事文档（Word）</button>
      <button class="btn primary" id="backlog-new">＋ 新建用户故事</button>
    </div>
    ${rows.length ? `<table class="list"><thead><tr>
      <th>编号</th><th>标题</th><th>优先级</th><th>故事点</th><th>状态</th><th>迭代</th><th>处理人</th></tr></thead>
      <tbody>${rows.map(s => `<tr class="clickable" data-id="${s.id}">
        <td class="muted">${esc(s.key)}</td><td>${esc(s.title)}</td>
        <td><span class="prio ${s.priority}">${PRIORITY[s.priority]}</span></td>
        <td>${s.points ?? '<span class="muted">未估算</span>'}</td>
        <td><span class="status ${s.status}">${STATUS[s.status]}</span></td>
        <td>${s.sprint_name ? esc(s.sprint_name) : '<span class="muted">待办列表</span>'}</td>
        <td>${s.assignees.map(a => esc(a.nickname)).join('、') || '<span class="muted">-</span>'}</td></tr>`).join('')}
      </tbody></table>` : '<div class="empty">没有符合条件的用户故事</div>'}`;
  const bind = (id, key) => $(id).addEventListener(id === '#f-q' ? 'input' : 'change', e => {
    f[key] = e.target.value;
    renderBacklog();
    if (id === '#f-q') { const el = $('#f-q'); el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
  });
  bind('#f-q', 'q'); bind('#f-status', 'status'); bind('#f-priority', 'priority'); bind('#f-sprint', 'sprint_id');
  $('#backlog-new').addEventListener('click', () => openStoryForm(null));
  $('#export-btn').addEventListener('click', exportDocx);
  $$('tr.clickable').forEach(tr => tr.addEventListener('click', () => openStoryView(Number(tr.dataset.id))));
}

async function exportDocx() {
  try {
    const res = await fetch(`/api/projects/${state.project.id}/export/stories.docx`, {
      headers: { Authorization: 'Bearer ' + localStorage.getItem('sb_token') },
    });
    if (!res.ok) throw new Error('导出失败');
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement('a');
    a.href = url;
    a.download = `${state.project.name}-用户故事文档.docx`;
    a.click();
    URL.revokeObjectURL(url);
    toast('已导出用户故事文档');
  } catch (err) { toast(err.message, true); }
}

/* ---------- 弹窗 ---------- */
function openModal(html, onMount) {
  const root = $('#modal-root');
  root.innerHTML = `<div class="modal-mask"><div class="modal">${html}</div></div>`;
  $('.modal-mask', root).addEventListener('mousedown', e => { if (e.target.classList.contains('modal-mask')) closeModal(); });
  $$('[data-close]', root).forEach(b => b.addEventListener('click', closeModal));
  if (onMount) onMount(root);
}
function closeModal() { $('#modal-root').innerHTML = ''; }

async function openStoryView(id) {
  const s = state.stories.find(x => x.id === id);
  if (!s) return;
  const events = await api('GET', `/api/stories/${id}/events`);
  const acc = s.acceptance.split('\n').filter(x => x.trim());
  openModal(`
    <div class="story-view">
      <h2>【${esc(s.key)}】${esc(s.title)}</h2>
      <dl>
        <dt>优先级</dt><dd><span class="prio ${s.priority}">${PRIORITY[s.priority]}（${s.priority}）</span></dd>
        <dt>迭代</dt><dd>${esc(s.sprint_name || '产品待办列表')}</dd>
        <dt>状态</dt><dd><span class="status ${s.status}">${STATUS[s.status]}</span></dd>
        <dt>处理人</dt><dd>${s.assignees.map(a => esc(a.nickname)).join(';') || '未分配'}</dd>
        <dt>故事点</dt><dd>${s.points ?? '未估算'}</dd>
        <dt>需求分类</dt><dd>${esc(s.category || '-')}</dd>
        <dt>预计开始</dt><dd>${esc(s.planned_start || '-')}</dd>
        <dt>预计结束</dt><dd>${esc(s.planned_end || '-')}</dd>
      </dl>
      <div class="sentence"><b>作为</b>：${esc(s.role_as)}<br><b>我希望</b>：${esc(s.want)}<br><b>以便</b>：${esc(s.so_that)}</div>
      <h4>验收条件</h4>
      ${acc.length ? `<ol>${acc.map(a => `<li>${esc(a)}</li>`).join('')}</ol>` : '<p class="muted">（暂无验收条件）</p>'}
      <h4>变更历史</h4>
      <ul class="timeline">${events.map(e => `<li>${esc(e.created_at)} · ${esc(e.nickname)}：${e.from_status ? STATUS[e.from_status] + ' → ' : '创建为 '}${STATUS[e.to_status]}</li>`).join('')}</ul>
    </div>
    <div class="footer">
      <button class="btn danger left" id="story-del">删除</button>
      <button class="btn" data-close>关闭</button>
      <button class="btn primary" id="story-edit">编辑</button>
    </div>`, root => {
    $('#story-edit', root).addEventListener('click', () => openStoryForm(s));
    $('#story-del', root).addEventListener('click', async () => {
      if (!confirm(`确定删除 ${s.key} 吗？`)) return;
      try { await api('DELETE', `/api/stories/${s.id}`); closeModal(); toast('已删除'); await refreshData(); render(); }
      catch (err) { toast(err.message, true); }
    });
  });
}

function openStoryForm(story, defaults = {}) {
  const s = story || { title: '', role_as: '', want: '', so_that: '', acceptance: '', priority: 'Medium', points: null,
    category: '', sprint_id: defaults.sprint_id ?? null, planned_start: '', planned_end: '', assignees: [] };
  const assigned = new Set(s.assignees.map(a => a.id));
  openModal(`
    <h2>${story ? '编辑用户故事 ' + esc(story.key) : '新建用户故事'}</h2>
    <form id="story-form" class="form">
      <label>标题<input name="title" value="${esc(s.title)}" maxlength="100" required></label>
      <label>作为（用户角色）<input name="role_as" value="${esc(s.role_as)}" placeholder="例如：项目组长"></label>
      <label>我希望（目标）<textarea name="want" rows="2">${esc(s.want)}</textarea></label>
      <label>以便（价值）<textarea name="so_that" rows="2">${esc(s.so_that)}</textarea></label>
      <label>验收条件（每行一条）<textarea name="acceptance" rows="4">${esc(s.acceptance)}</textarea></label>
      <div class="grid2">
        <label>优先级<select name="priority">${Object.entries(PRIORITY).map(([k, v]) => `<option value="${k}" ${s.priority === k ? 'selected' : ''}>${v}（${k}）</option>`).join('')}</select></label>
        <label>故事点<select name="points"><option value="">未估算</option>${POINTS.map(p => `<option value="${p}" ${s.points === p ? 'selected' : ''}>${p}</option>`).join('')}</select></label>
        <label>迭代<select name="sprint_id"><option value="">产品待办列表</option>${sprintOptions(s.sprint_id, { onlyOpen: true })}</select></label>
        <label>需求分类<input name="category" value="${esc(s.category)}" placeholder="例如：账号管理"></label>
        <label>预计开始<input type="date" name="planned_start" value="${esc(s.planned_start || '')}"></label>
        <label>预计结束<input type="date" name="planned_end" value="${esc(s.planned_end || '')}"></label>
      </div>
      <label>处理人<div class="checks">${state.project.members.map(m => `<label><input type="checkbox" name="assignee" value="${m.id}" ${assigned.has(m.id) ? 'checked' : ''}>${esc(m.nickname)}</label>`).join('')}</div></label>
      <div class="footer"><button type="button" class="btn" data-close>取消</button><button class="btn primary" type="submit">保存</button></div>
    </form>`, root => {
    $('#story-form', root).addEventListener('submit', async e => {
      e.preventDefault();
      const f = new FormData(e.target);
      const body = {
        title: f.get('title'), role_as: f.get('role_as'), want: f.get('want'), so_that: f.get('so_that'),
        acceptance: f.get('acceptance'), priority: f.get('priority'), category: f.get('category'),
        points: f.get('points') === '' ? null : Number(f.get('points')),
        sprint_id: f.get('sprint_id') ? Number(f.get('sprint_id')) : null,
        planned_start: f.get('planned_start') || null, planned_end: f.get('planned_end') || null,
        assignee_ids: f.getAll('assignee').map(Number),
      };
      try {
        if (story) await api('PUT', `/api/stories/${story.id}`, body);
        else await api('POST', `/api/projects/${state.project.id}/stories`, body);
        closeModal();
        toast(story ? '用户故事已更新' : '用户故事已创建');
        await refreshData();
        render();
      } catch (err) { toast(err.message, true); }
    });
  });
}

/* ---------- 迭代与燃尽图 ---------- */
function renderSprints() {
  const isOwner = state.project.role === 'owner';
  $('#content').innerHTML = `
    <div class="sprint-layout">
      <div class="panel">
        <div class="toolbar" style="margin-bottom:10px"><h3 style="margin:0">迭代列表</h3><span class="spacer"></span>
          <button class="btn primary small" id="sprint-new">＋ 新建迭代</button></div>
        ${state.sprints.length ? state.sprints.map(s => {
          const pct = s.total_points ? Math.round(100 * s.done_points / s.total_points) : 0;
          return `<div class="sprint-card ${s.id === state.selectedSprint ? 'selected' : ''}" data-id="${s.id}">
            <div class="row"><b>${esc(s.name)}</b><span class="status ${s.status}">${SPRINT_STATUS[s.status]}</span></div>
            <div class="goal">${esc(s.goal || '（未填写迭代目标）')}</div>
            <div class="muted">${esc(s.start_date)} ~ ${esc(s.end_date)} · ${s.story_count} 个故事</div>
            <div class="progress"><div style="width:${pct}%"></div></div>
            <div class="row"><span class="muted">${s.done_points}/${s.total_points} 点（${pct}%）</span>
              <span class="actions">
                ${isOwner && s.status === 'planning' ? `<button class="btn small" data-act="start" data-id="${s.id}">开始</button>` : ''}
                ${isOwner && s.status === 'active' ? `<button class="btn small" data-act="close" data-id="${s.id}">关闭</button>` : ''}
                ${s.status !== 'closed' ? `<button class="btn small" data-act="edit" data-id="${s.id}">编辑</button>` : ''}
                ${isOwner && s.status === 'planning' ? `<button class="btn small danger" data-act="delete" data-id="${s.id}">删除</button>` : ''}
              </span></div>
          </div>`;
        }).join('') : '<div class="empty">暂无迭代</div>'}
      </div>
      <div class="panel chart" id="burndown-panel"><div class="empty">选择左侧迭代查看燃尽图</div></div>
    </div>`;
  $('#sprint-new').addEventListener('click', () => openSprintForm(null));
  $$('.sprint-card').forEach(c => c.addEventListener('click', () => { state.selectedSprint = Number(c.dataset.id); renderSprints(); }));
  $$('[data-act]').forEach(b => b.addEventListener('click', e => { e.stopPropagation(); sprintAction(b.dataset.act, Number(b.dataset.id)); }));
  if (state.selectedSprint) loadBurndown(state.selectedSprint);
}

async function sprintAction(act, id) {
  const sprint = state.sprints.find(s => s.id === id);
  try {
    if (act === 'edit') return openSprintForm(sprint);
    if (act === 'close' && !confirm('关闭迭代后，未完成的故事会退回产品待办列表。确定关闭吗？')) return;
    if (act === 'delete' && !confirm('确定删除该迭代吗？')) return;
    if (act === 'delete') { await api('DELETE', `/api/sprints/${id}`); toast('迭代已删除'); }
    else {
      const data = await api('POST', `/api/sprints/${id}/${act}`);
      toast(act === 'start' ? '迭代已开始' : `迭代已关闭，${data.returned_to_backlog} 个故事退回待办列表`);
      if (act === 'start') state.boardSprint = String(id);
    }
    await refreshData();
    renderSprints();
  } catch (err) { toast(err.message, true); }
}

function openSprintForm(sprint) {
  const s = sprint || { name: `迭代${state.sprints.length + 1}`, goal: '', start_date: '', end_date: '' };
  openModal(`
    <h2>${sprint ? '编辑迭代' : '新建迭代'}</h2>
    <form id="sprint-form" class="form">
      <label>名称<input name="name" value="${esc(s.name)}" maxlength="30" required></label>
      <label>迭代目标<textarea name="goal" rows="2">${esc(s.goal)}</textarea></label>
      <div class="grid2">
        <label>开始日期<input type="date" name="start_date" value="${esc(s.start_date)}" required></label>
        <label>结束日期<input type="date" name="end_date" value="${esc(s.end_date)}" required></label>
      </div>
      <div class="footer"><button type="button" class="btn" data-close>取消</button><button class="btn primary" type="submit">保存</button></div>
    </form>`, root => {
    $('#sprint-form', root).addEventListener('submit', async e => {
      e.preventDefault();
      const body = Object.fromEntries(new FormData(e.target));
      try {
        if (sprint) await api('PUT', `/api/sprints/${sprint.id}`, body);
        else state.selectedSprint = (await api('POST', `/api/projects/${state.project.id}/sprints`, body)).id;
        closeModal();
        toast('迭代已保存');
        await refreshData();
        renderSprints();
      } catch (err) { toast(err.message, true); }
    });
  });
}

async function loadBurndown(id) {
  try {
    const data = await api('GET', `/api/sprints/${id}/burndown`);
    const panel = $('#burndown-panel');
    if (!panel) return;
    panel.innerHTML = `<h3>燃尽图 · ${esc(data.sprint.name)}（总计 ${data.total} 点）</h3>
      ${burndownSvg(data)}
      <div class="legend"><span><i style="background:#9ca3af"></i>理想剩余</span><span><i style="background:#4f46e5"></i>实际剩余</span></div>`;
  } catch (err) { toast(err.message, true); }
}

function burndownSvg(d) {
  const W = 680, H = 340, L = 46, R = 16, T = 16, B = 46;
  const n = d.dates.length;
  const maxY = Math.max(d.total, 1);
  const x = i => L + (n === 1 ? (W - L - R) / 2 : i * (W - L - R) / (n - 1));
  const y = v => T + (1 - v / maxY) * (H - T - B);
  const step = Math.max(1, Math.ceil(n / 10));
  let g = '';
  for (let k = 0; k <= 4; k++) {
    const v = Math.round(maxY * k / 4);
    g += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#eef0f4"/>
          <text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="#6b7280">${v}</text>`;
  }
  d.dates.forEach((dt, i) => {
    if (i % step === 0 || i === n - 1) g += `<text x="${x(i)}" y="${H - B + 18}" text-anchor="middle" font-size="11" fill="#6b7280">${dt.slice(5)}</text>`;
  });
  const ideal = d.ideal.map((v, i) => `${x(i)},${y(v)}`).join(' ');
  const pts = d.actual.map((v, i) => (v === null ? null : [x(i), y(v)])).filter(Boolean);
  const actual = pts.map(p => p.join(',')).join(' ');
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="燃尽图">
    ${g}
    <line x1="${L}" x2="${L}" y1="${T}" y2="${H - B}" stroke="#d1d5db"/>
    <line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" stroke="#d1d5db"/>
    <text x="${(W + L) / 2}" y="${H - 6}" text-anchor="middle" font-size="12" fill="#6b7280">日期</text>
    <text x="14" y="${(H - B) / 2}" font-size="12" fill="#6b7280" transform="rotate(-90 14 ${(H - B) / 2})" text-anchor="middle">剩余故事点</text>
    <polyline points="${ideal}" fill="none" stroke="#9ca3af" stroke-width="2" stroke-dasharray="6 5"/>
    <polyline points="${actual}" fill="none" stroke="#4f46e5" stroke-width="2.5"/>
    ${pts.map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="3.5" fill="#4f46e5"/>`).join('')}
  </svg>`;
}

/* ---------- 统计 ---------- */
async function renderStats() {
  const data = await api('GET', `/api/projects/${state.project.id}/stats`);
  const total = Object.values(data.by_status).reduce((a, s) => a + s.points, 0);
  const v = data.velocity;
  const maxV = Math.max(1, ...v.map(x => x.completed_points || 0));
  const W = 680, H = 260, L = 40, B = 40, bw = Math.min(70, (W - L - 20) / Math.max(1, v.length) * 0.6);
  const bars = v.map((s, i) => {
    const slot = (W - L - 20) / v.length;
    const cx = L + slot * i + slot / 2;
    const h = (s.completed_points || 0) / maxV * (H - B - 30);
    return `<rect x="${cx - bw / 2}" y="${H - B - h}" width="${bw}" height="${h}" rx="4" fill="#6366f1"/>
      <text x="${cx}" y="${H - B - h - 6}" text-anchor="middle" font-size="12">${s.completed_points}</text>
      <text x="${cx}" y="${H - B + 18}" text-anchor="middle" font-size="12" fill="#6b7280">${esc(s.name)}</text>`;
  }).join('');
  $('#content').innerHTML = `
    <div class="tiles">${Object.entries(STATUS).map(([k, label]) => `
      <div class="tile"><span class="status ${k}">${label}</span>
        <div class="num">${data.by_status[k].count}</div>
        <div class="sub">${data.by_status[k].points} 点 · 占 ${total ? Math.round(100 * data.by_status[k].points / total) : 0}%</div></div>`).join('')}
    </div>
    <div class="panel"><h3>团队速率（每个已关闭迭代完成的故事点） · 平均 ${data.average_velocity} 点/迭代</h3>
      ${v.length ? `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:${W}px">
        <line x1="${L}" x2="${W - 10}" y1="${H - B}" y2="${H - B}" stroke="#d1d5db"/>${bars}</svg>`
        : '<div class="empty">关闭第一个迭代后即可看到团队速率</div>'}
    </div>`;
}

/* ---------- 成员 ---------- */
function renderMembers() {
  const isOwner = state.project.role === 'owner';
  $('#content').innerHTML = `
    ${isOwner ? `<div class="toolbar"><input id="member-account" placeholder="输入用户名或邮箱"><button class="btn primary" id="member-add">添加成员</button></div>` : ''}
    <table class="list"><thead><tr><th>称呼</th><th>用户名</th><th>邮箱</th><th>角色</th><th>加入时间</th>${isOwner ? '<th></th>' : ''}</tr></thead>
    <tbody>${state.project.members.map(m => `<tr>
      <td>${esc(m.nickname)}</td><td>${esc(m.username)}</td><td>${esc(m.email)}</td>
      <td>${m.role === 'owner' ? '项目负责人' : '成员'}</td><td class="muted">${esc(m.joined_at)}</td>
      ${isOwner ? `<td>${m.role === 'owner' ? '' : `<button class="btn small danger" data-remove="${m.id}">移除</button>`}</td>` : ''}</tr>`).join('')}
    </tbody></table>`;
  if (!isOwner) return;
  $('#member-add').addEventListener('click', async () => {
    try {
      state.project.members = await api('POST', `/api/projects/${state.project.id}/members`, { username: $('#member-account').value.trim() });
      toast('成员已添加');
      renderMembers();
    } catch (err) { toast(err.message, true); }
  });
  $$('[data-remove]').forEach(b => b.addEventListener('click', async () => {
    if (!confirm('确定移除该成员吗？')) return;
    try {
      state.project.members = await api('DELETE', `/api/projects/${state.project.id}/members/${b.dataset.remove}`);
      toast('成员已移除');
      await refreshData();
      renderMembers();
    } catch (err) { toast(err.message, true); }
  }));
}

/* ---------- 新建项目 ---------- */
$('#new-project-btn').addEventListener('click', () => openModal(`
  <h2>新建项目</h2>
  <form id="project-form" class="form">
    <label>项目名称<input name="name" maxlength="50" required></label>
    <label>项目代号（用户故事编号前缀，2~6 位大写字母）<input name="code" placeholder="例如 SB" required></label>
    <label>项目简介<textarea name="description" rows="3"></textarea></label>
    <div class="footer"><button type="button" class="btn" data-close>取消</button><button class="btn primary" type="submit">创建</button></div>
  </form>`, root => {
  $('#project-form', root).addEventListener('submit', async e => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target));
    body.code = body.code.trim().toUpperCase();
    try {
      const p = await api('POST', '/api/projects', body);
      closeModal();
      toast('项目已创建');
      await loadProjects(p.id);
    } catch (err) { toast(err.message, true); }
  });
}));

/* ---------- 启动 ---------- */
(async function boot() {
  if (!localStorage.getItem('sb_token')) return showAuth();
  try { await enterApp(); } catch (_) { logoutLocal(); }
})();
