/* ==========================================================================
   知校 · Campus Agent — 工作台交互
   纯原生 JavaScript，无构建步骤、无第三方依赖
   ========================================================================== */
(() => {
  'use strict';

  const boot = window.__BOOTSTRAP__ || {};
  const user = boot.user;
  const profile = boot.profile || {};
  if (!user) {
    window.location.href = '/login';
    return;
  }

  const role = user.role;
  const appEl = document.getElementById('app');
  const viewEl = document.getElementById('view');
  const navEl = document.getElementById('nav');
  const sidebarScrim = document.getElementById('sidebarScrim');

  const state = {
    role,
    user,
    profile,
    semester: boot.semester || '',
    view: null,
    viewToken: 0,
    health: null,
    healthError: null,
    badges: {},
    pendingPrompt: null,
    chatSessionId: null,
    chatSessions: [],
    chatSending: false,
    teacherCourses: [],
    knowledgeCategories: [],
    knowledgeDocs: [],
  };

  /* ------------------------------------------------------------------------
     Icons
     ------------------------------------------------------------------------ */
  const ICON_PATHS = {
    grid: '<rect x="3" y="3" width="7" height="9" rx="1.6"/><rect x="14" y="3" width="7" height="5" rx="1.6"/><rect x="14" y="12" width="7" height="9" rx="1.6"/><rect x="3" y="16" width="7" height="5" rx="1.6"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M8 3v4M16 3v4M3 10h18"/>',
    calendarCheck: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M8 3v4M16 3v4M3 10h18"/><path d="m9 15.5 2 2 4-4"/>',
    clipboard: '<rect x="5" y="4" width="14" height="17" rx="2.5"/><path d="M9 4.5h6v3H9z"/><path d="M9 12h6M9 16h4"/>',
    sparkles: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z"/><path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z"/>',
    bookOpen: '<path d="M12 6.5C10.6 5.2 8.7 4.5 6.5 4.5H4v14h2.5c2.2 0 4.1.7 5.5 2 1.4-1.3 3.3-2 5.5-2H20v-14h-2.5c-2.2 0-4.1.7-5.5 2Z"/><path d="M12 6.5v14"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15.5H6.5A2.5 2.5 0 0 0 4 21V5.5Z"/><path d="M8 7h8M8 11h6"/>',
    filePlus: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z"/><path d="M14 3v5h5M12 12v5M9.5 14.5h5"/>',
    fileText: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.2-3.2"/>',
    upload: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M20 16v3a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-3"/>',
    logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="M16 17l5-5-5-5M21 12H9"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    send: '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4 20-7Z"/>',
    trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 15a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    bot: '<rect x="4" y="8" width="16" height="12" rx="4"/><path d="M12 8V4M9 4h6"/><circle cx="9.2" cy="14" r="1"/><circle cx="14.8" cy="14" r="1"/><path d="M9.5 17h5"/>',
    tool: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.8 2.8-2.6-2.6 2.4-3.2Z"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    pin: '<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="2.6"/>',
    arrowRight: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    chevronDown: '<path d="m6 9 6 6 6-6"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    alert: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.8 2.7 17a2 2 0 0 0 1.7 3h15.2a2 2 0 0 0 1.7-3L13.7 3.8a2 2 0 0 0-3.4 0Z"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    cap: '<path d="m2 9 10-5 10 5-10 5L2 9Z"/><path d="M6 11.5V17c3 2 9 2 12 0v-5.5"/><path d="M22 9v6"/>',
    layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
    award: '<circle cx="12" cy="9" r="5"/><path d="m8.5 13.5-1 7.5L12 19l4.5 2-1-7.5"/>',
    folder: '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/>',
  };

  function icon(name, extraClass = '') {
    const className = `icon${extraClass ? ' ' + extraClass : ''}`;
    return `<svg class="${className}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON_PATHS[name] || ''}</svg>`;
  }

  /* ------------------------------------------------------------------------
     Constants & utilities
     ------------------------------------------------------------------------ */
  const WEEKDAYS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
  const TONES = ['teal', 'blue', 'amber', 'violet', 'rose', 'green'];
  const PERIOD_TIMES = {
    1: ['08:00', '08:45'], 2: ['08:55', '09:40'], 3: ['10:00', '10:45'], 4: ['10:55', '11:40'],
    5: ['14:00', '14:45'], 6: ['14:55', '15:40'], 7: ['16:00', '16:45'], 8: ['16:55', '17:40'],
    9: ['19:00', '19:45'], 10: ['19:55', '20:40'], 11: ['20:50', '21:35'],
  };
  const DEFAULT_CATEGORIES = ['学籍考试', '选课重修', '教务教学', '图书资源', '奖助勤贷', '校园生活', '就业升学', '其他'];
  const TOOL_LABELS = {
    get_my_timetable: '查询我的课表',
    get_my_exams: '查询我的考试',
    get_my_assignments: '查询我的作业',
    get_my_profile: '查询我的信息',
    search_school_knowledge: '检索校园知识库',
    list_my_courses: '查询授课课程',
    list_my_students: '查询我的学生',
    get_my_course_students: '查询课程名单',
    get_student_academic_info: '查询学生教务信息',
    publish_assignment: '发布作业',
    publish_exam: '发布考试',
  };

  const NAV_CONFIG = {
    student: [
      { id: 'overview', label: '学习概览', icon: 'grid', title: '学习概览', subtitle: '你的课程、考试与作业动态' },
      { id: 'timetable', label: '我的课表', icon: 'calendar', title: '我的课表', subtitle: '按周查看上课时间与教室' },
      { id: 'exams', label: '考试安排', icon: 'calendarCheck', title: '考试安排', subtitle: '考试时间、考场与座位号' },
      { id: 'assignments', label: '我的作业', icon: 'clipboard', title: '我的作业', subtitle: '待交作业与截止时间' },
      { id: 'chat', label: 'AI 学习助手', icon: 'sparkles', title: 'AI 学习助手', subtitle: '基于个人数据与校园知识库的问答' },
      { id: 'knowledge', label: '校园知识库', icon: 'bookOpen', title: '校园知识库', subtitle: '检索校规校纪与办事指南' },
    ],
    teacher: [
      { id: 'overview', label: '教学工作台', icon: 'grid', title: '教学工作台', subtitle: '课程、学生与教学通知' },
      { id: 'publish-assignment', label: '发布作业', icon: 'filePlus', title: '发布作业', subtitle: '发布后将同步到选课学生' },
      { id: 'publish-exam', label: '发布考试', icon: 'clipboard', title: '发布考试', subtitle: '自动为选课学生分配座位' },
      { id: 'students', label: '学生查询', icon: 'users', title: '学生查询', subtitle: '查看选课学生的课表与考试' },
      { id: 'chat', label: 'AI 教学助手', icon: 'sparkles', title: 'AI 教学助手', subtitle: '查询教务数据、发布通知与知识检索' },
      { id: 'knowledge', label: '知识库管理', icon: 'bookOpen', title: '知识库管理', subtitle: '管理 RAG 资料，上传文件自动入库' },
    ],
  };

  function navItems() {
    return NAV_CONFIG[role] || NAV_CONFIG.student;
  }

  function getNavItem(id) {
    return navItems().find((item) => item.id === id) || navItems()[0];
  }

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  }

  function pad2(value) {
    return String(value).padStart(2, '0');
  }

  function parseLocalDateTime(value) {
    if (!value) return null;
    if (value instanceof Date) return value;
    const raw = String(value).trim();
    const parsed = new Date(raw.includes('T') ? raw : raw.replace(' ', 'T'));
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }

  function parseDateOnly(value) {
    if (!value) return null;
    if (value instanceof Date) return new Date(value.getFullYear(), value.getMonth(), value.getDate());
    const parts = String(value).slice(0, 10).split('-').map(Number);
    if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
    return new Date(parts[0], parts[1] - 1, parts[2]);
  }

  function dateOnlyISO(date) {
    return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
  }

  function dateTimeInputValue(date) {
    return `${dateOnlyISO(date)}T${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
  }

  function nowDateTimeInputValue() {
    return dateTimeInputValue(new Date());
  }

  function defaultDueValue() {
    const date = new Date();
    date.setDate(date.getDate() + 7);
    date.setHours(23, 59, 0, 0);
    return dateTimeInputValue(date);
  }

  function defaultExamDateValue() {
    const date = new Date();
    date.setDate(date.getDate() + 14);
    return dateOnlyISO(date);
  }

  function formatDateCN(value) {
    const date = parseDateOnly(value);
    if (!date) return '日期待定';
    return `${date.getMonth() + 1}月${date.getDate()}日 ${WEEKDAYS[(date.getDay() + 6) % 7]}`;
  }

  function formatDateShortCN(value) {
    const date = parseDateOnly(value);
    if (!date) return '日期待定';
    return `${date.getMonth() + 1}月${date.getDate()}日`;
  }

  function formatDateTimeCN(value) {
    const date = parseLocalDateTime(value);
    if (!date) return '时间待定';
    return `${date.getMonth() + 1}月${date.getDate()}日 ${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
  }

  function formatClock(value) {
    const date = parseLocalDateTime(value);
    if (!date) return '';
    return `${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
  }

  function formatSessionTime(value) {
    const date = parseLocalDateTime(value);
    if (!date) return '';
    const now = new Date();
    const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const startOfThat = new Date(date.getFullYear(), date.getMonth(), date.getDate());
    const diffDays = Math.round((startOfToday - startOfThat) / 86400000);
    if (diffDays === 0) return `今天 ${formatClock(value)}`;
    if (diffDays === 1) return `昨天 ${formatClock(value)}`;
    return `${date.getMonth() + 1}月${date.getDate()}日`;
  }

  function formatLatency(ms) {
    if (ms == null) return '';
    if (ms < 1000) return `${ms}ms`;
    return `${(ms / 1000).toFixed(1)}s`;
  }

  function currentWeekdayNumber() {
    const day = new Date().getDay();
    return day === 0 ? 7 : day;
  }

  function weekMonday() {
    const now = new Date();
    const date = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const offset = (date.getDay() + 6) % 7;
    date.setDate(date.getDate() - offset);
    return date;
  }

  function greetingText() {
    const hour = new Date().getHours();
    if (hour < 6) return '夜深了';
    if (hour < 11) return '上午好';
    if (hour < 13) return '中午好';
    if (hour < 18) return '下午好';
    return '晚上好';
  }

  function todayLabel() {
    const now = new Date();
    return `${now.getMonth() + 1}月${now.getDate()}日 · ${WEEKDAYS[(now.getDay() + 6) % 7]}`;
  }

  function hashString(text) {
    let hash = 0;
    for (const ch of String(text || '')) {
      hash = (hash * 31 + (ch.codePointAt(0) || 0)) >>> 0;
    }
    return hash;
  }

  function courseTone(code) {
    return TONES[hashString(code) % TONES.length];
  }

  function initialOf(name) {
    return Array.from(String(name || '知'))[0] || '知';
  }

  function countdownText(item) {
    if (item.is_ongoing) return '正在进行';
    if (!item.is_upcoming) return '已结束';
    const days = Number(item.days_until || 0);
    if (days <= 0) return '今天考试';
    return `还有 ${days} 天`;
  }

  function deadlineText(item) {
    if (!item.is_open) return '已截止';
    const days = Number(item.days_until || 0);
    if (days < 0) return '已截止';
    if (days === 0) return '今天截止';
    return `还剩 ${days} 天`;
  }

  function badgeHTML(text, variant = 'gray') {
    return `<span class="badge badge-${variant}">${esc(text)}</span>`;
  }

  function examTypeBadge(type) {
    const variant = type === '期末考试' ? 'amber'
      : type === '期中考试' ? 'blue'
        : type === '随堂测验' ? 'violet'
          : type === '补考' ? 'red' : 'gray';
    return badgeHTML(type || '考试', variant);
  }

  function btnLoading(button, loading, loadingText = '处理中…') {
    if (!button) return;
    button.disabled = loading;
    button.classList.toggle('is-loading', loading);
    const label = button.querySelector('.btn-label');
    if (!label) return;
    if (loading) {
      if (button._originalLabelHTML === undefined) button._originalLabelHTML = label.innerHTML;
      label.textContent = loadingText;
    } else if (button._originalLabelHTML !== undefined) {
      label.innerHTML = button._originalLabelHTML;
      button._originalLabelHTML = undefined;
    }
  }

  function escapeErrorMessage(error) {
    let message = '操作失败，请稍后重试';
    if (error && error.message) message = error.message;
    if (Array.isArray(message)) message = message.map((item) => item.msg || item).join('；');
    return String(message);
  }

  /* ------------------------------------------------------------------------
     API helper
     ------------------------------------------------------------------------ */
  async function api(path, options = {}) {
    const opts = { credentials: 'same-origin', ...options };
    if (opts.body && !(opts.body instanceof FormData)) {
      const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
      opts.headers = headers;
      if (typeof opts.body !== 'string') opts.body = JSON.stringify(opts.body);
    }
    let response;
    try {
      response = await fetch(path, opts);
    } catch (networkError) {
      throw new Error('无法连接到服务器，请确认服务已启动');
    }
    let data = null;
    try { data = await response.json(); } catch (parseError) { data = null; }
    if (!response.ok) {
      if (response.status === 401) {
        window.location.href = '/login';
      }
      let detail = data && data.detail;
      if (Array.isArray(detail)) detail = detail.map((item) => item.msg || '').filter(Boolean).join('；');
      const error = new Error(detail || `请求失败（${response.status}）`);
      error.status = response.status;
      error.code = data && data.code;
      throw error;
    }
    return data;
  }

  /* ------------------------------------------------------------------------
     Toast / confirm / safe markdown
     ------------------------------------------------------------------------ */
  function toast(message, type = 'info') {
    const root = document.getElementById('toastRoot');
    if (!root) return;
    const el = document.createElement('div');
    el.className = `toast is-${type}`;
    const iconName = type === 'error' ? 'alert' : type === 'success' ? 'check' : 'info';
    el.innerHTML = `<span class="toast-icon">${icon(iconName)}</span><span>${esc(message)}</span>`;
    root.appendChild(el);
    window.setTimeout(() => {
      el.classList.add('is-leaving');
      window.setTimeout(() => el.remove(), 220);
    }, 3600);
  }

  function confirmDialog(title, text, confirmLabel = '确认删除') {
    return new Promise((resolve) => {
      const dialog = document.getElementById('confirmDialog');
      if (!dialog || typeof dialog.showModal !== 'function') {
        resolve(window.confirm(`${title}\n${text}`));
        return;
      }
      if (dialog.open) {
        resolve(false);
        return;
      }
      document.getElementById('confirmTitle').textContent = title;
      document.getElementById('confirmText').textContent = text;
      document.getElementById('confirmOk').textContent = confirmLabel;
      dialog.returnValue = 'cancel';
      const onClose = () => {
        dialog.removeEventListener('close', onClose);
        resolve(dialog.returnValue === 'confirm');
      };
      dialog.addEventListener('close', onClose);
      dialog.showModal();
    });
  }

  function inlineMarkdown(text) {
    const codes = [];
    let result = text.replace(/`([^`]+)`/g, (match, code) => {
      const token = `\uE100${codes.length}\uE101`;
      codes.push(code);
      return token;
    });
    result = result.replace(/\*\*([\s\S]+?)\*\*/g, '<strong>$1</strong>');
    result = result.replace(/\uE100(\d+)\uE101/g, (match, index) => `<code>${codes[Number(index)]}</code>`);
    return result;
  }

  function renderMarkdown(raw) {
    const blocks = [];
    let text = String(raw || '').replace(/\r\n/g, '\n');
    text = text.replace(/```[^\n]*\n?([\s\S]*?)```/g, (match, code) => {
      const token = `\uE000${blocks.length}\uE001`;
      blocks.push(esc(code.replace(/\n$/, '')));
      return `\n${token}\n`;
    });
    const safe = esc(text);
    const lines = safe.split('\n');
    let html = '';
    let listType = null;
    let paragraph = [];

    const flushParagraph = () => {
      if (paragraph.length) {
        html += `<p>${paragraph.map(inlineMarkdown).join('<br>')}</p>`;
        paragraph = [];
      }
    };
    const closeList = () => {
      if (listType) {
        html += `</${listType}>`;
        listType = null;
      }
    };

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) {
        flushParagraph();
        closeList();
        continue;
      }
      const codeMatch = trimmed.match(/^\uE000(\d+)\uE001$/);
      if (codeMatch) {
        flushParagraph();
        closeList();
        html += `<pre><code>${blocks[Number(codeMatch[1])]}</code></pre>`;
        continue;
      }
      if (/^#{1,3}\s+/.test(trimmed)) {
        flushParagraph();
        closeList();
        html += `<h3>${inlineMarkdown(trimmed.replace(/^#{1,3}\s+/, ''))}</h3>`;
        continue;
      }
      if (/^[-*•]\s+/.test(trimmed)) {
        flushParagraph();
        if (listType !== 'ul') {
          closeList();
          html += '<ul>';
          listType = 'ul';
        }
        html += `<li>${inlineMarkdown(trimmed.replace(/^[-*•]\s+/, ''))}</li>`;
        continue;
      }
      if (/^\d+[.、)]\s*/.test(trimmed)) {
        flushParagraph();
        if (listType !== 'ol') {
          closeList();
          html += '<ol>';
          listType = 'ol';
        }
        html += `<li>${inlineMarkdown(trimmed.replace(/^\d+[.、)]\s*/, ''))}</li>`;
        continue;
      }
      closeList();
      paragraph.push(trimmed);
    }
    flushParagraph();
    closeList();
    html = html.replace(/\uE000(\d+)\uE001/g, (match, index) => `<pre><code>${blocks[Number(index)]}</code></pre>`);
    return html;
  }

  /* ------------------------------------------------------------------------
     Shell: sidebar, health, routing
     ------------------------------------------------------------------------ */
  function renderNav() {
    if (!navEl) return;
    navEl.innerHTML = navItems().map((item) => {
      const active = item.id === state.view;
      const count = state.badges[item.id];
      const countHtml = count ? `<span class="nav-badge">${esc(count)}</span>` : '';
      return `<button type="button" class="nav-item${active ? ' is-active' : ''}" data-nav="${item.id}" ${active ? 'aria-current="page"' : ''}>
        <span class="nav-icon">${icon(item.icon)}</span>
        <span>${esc(item.label)}</span>${countHtml}
      </button>`;
    }).join('');
  }

  function renderSidebarIdentity() {
    const roleEl = document.getElementById('sidebarRole');
    const userEl = document.getElementById('sidebarUser');
    if (roleEl) {
      roleEl.classList.toggle('is-teacher', role === 'teacher');
      const extra = role === 'student' ? (profile.class_name || profile.major || '') : (profile.department || '');
      roleEl.innerHTML = `<span class="role-dot"></span><span><strong>${role === 'teacher' ? '教师端' : '学生端'}</strong> · ${esc(extra)}</span>`;
    }
    if (userEl) {
      userEl.innerHTML = `<span class="user-avatar">${esc(initialOf(profile.name || user.display_name))}</span>
        <span class="user-mini-info"><strong>${esc(profile.name || user.display_name)}</strong><small>${role === 'teacher' ? '教师' : '学生'} · ${esc(user.username)}</small></span>`;
    }
    const tipTitle = document.querySelector('.sidebar-tip strong');
    const tipText = document.querySelector('.sidebar-tip p');
    if (tipTitle && tipText && role === 'teacher') {
      tipTitle.textContent = 'AI 教学助手';
      tipText.textContent = '查学生、发布通知、检索校内资料。';
    }
    const dateEl = document.getElementById('todayLabel');
    if (dateEl) dateEl.textContent = todayLabel();
  }

  function closeSidebar() {
    appEl.classList.remove('sidebar-open');
  }

  function showLoading() {
    viewEl.innerHTML = `<div class="view-loading" aria-label="加载中">
      <div class="skeleton skeleton-title"></div>
      <div class="skeleton-grid">
        <div class="skeleton skeleton-card"></div>
        <div class="skeleton skeleton-card"></div>
        <div class="skeleton skeleton-card"></div>
      </div>
    </div>`;
  }

  function renderViewError(error) {
    if (error && error.status === 401) return;
    const message = escapeErrorMessage(error);
    viewEl.innerHTML = `<section class="panel"><div class="empty-state">
      <div class="empty-icon">${icon('alert')}</div>
      <div class="empty-title">页面加载失败</div>
      <div class="empty-desc">${esc(message)}</div>
      <button type="button" class="btn btn-primary btn-sm" data-action="retry">${icon('tool')}重新加载</button>
    </div></section>`;
  }

  function updateTopbar(item) {
    const titleEl = document.getElementById('pageTitle');
    const subEl = document.getElementById('pageSubtitle');
    if (titleEl) titleEl.textContent = item.title;
    if (subEl) subEl.textContent = item.subtitle;
    document.title = `${item.title} · 知校`;
  }

  async function switchView(id) {
    const item = getNavItem(id);
    if (!item) return;
    state.view = item.id;
    state.viewToken += 1;
    closeSidebar();
    renderNav();
    updateTopbar(item);
    viewEl.classList.toggle('view-chat', item.id === 'chat');
    window.scrollTo({ top: 0, behavior: 'auto' });
    showLoading();
    const token = state.viewToken;
    try {
      const renderer = {
        overview: role === 'student' ? renderStudentOverview : renderTeacherOverview,
        timetable: renderStudentTimetable,
        exams: renderStudentExams,
        assignments: renderStudentAssignments,
        'publish-assignment': renderPublishAssignment,
        'publish-exam': renderPublishExam,
        students: renderStudentLookup,
        knowledge: renderKnowledge,
        chat: renderChat,
      }[item.id];
      if (!renderer) throw new Error('页面不存在');
      await renderer(token);
    } catch (error) {
      if (token === state.viewToken) renderViewError(error);
    }
    if (token === state.viewToken && item.id !== 'chat') viewEl.focus({ preventScroll: true });
  }

  function modeInfo() {
    if (state.health) {
      if (state.health.llm_enabled) {
        return { cls: 'is-llm', label: '大模型已接入', welcome: `已接入大模型 ${state.health.llm_model || ''}，可自然对话并调用工具。` };
      }
      return { cls: 'is-fallback', label: '本地规则模式', welcome: '当前使用本地规则引擎，常见问句与工具仍可正常使用。' };
    }
    if (state.healthError) {
      return { cls: 'is-error', label: '服务状态未知', welcome: '暂时无法获取智能助手运行模式。' };
    }
    return { cls: '', label: '正在检测…', welcome: '正在检测智能助手运行模式…' };
  }

  function applyHealthUI() {
    const info = modeInfo();
    const chip = document.getElementById('agentMode');
    if (chip) {
      chip.classList.remove('is-llm', 'is-fallback', 'is-error');
      if (info.cls) chip.classList.add(info.cls);
      chip.querySelector('.status-text').textContent = info.label;
      chip.title = state.health && state.health.llm_enabled
        ? `由 ${state.health.llm_model} 驱动，工具调用已启用`
        : '未配置大模型或调用失败时，由本地规则引擎兜底';
    }
    const pill = document.getElementById('chatModePill');
    if (pill) {
      pill.className = `mode-pill ${info.cls}`;
      pill.innerHTML = `${icon('sparkles')}${esc(info.label)}`;
    }
    const welcomeMode = document.getElementById('chatWelcomeMode');
    if (welcomeMode) welcomeMode.innerHTML = `${icon('info')}${esc(info.welcome)}`;
  }

  async function loadHealth() {
    try {
      state.health = await api('/api/health');
      state.healthError = null;
    } catch (error) {
      state.health = null;
      state.healthError = escapeErrorMessage(error);
    }
    applyHealthUI();
  }

  function bindShell() {
    const menuBtn = document.getElementById('menuBtn');
    const logoutBtn = document.getElementById('logoutBtn');
    const sidebarScrimEl = document.getElementById('sidebarScrim');
    if (menuBtn) menuBtn.addEventListener('click', () => appEl.classList.toggle('sidebar-open'));
    if (sidebarScrimEl) sidebarScrimEl.addEventListener('click', closeSidebar);
    if (logoutBtn) {
      logoutBtn.addEventListener('click', async () => {
        try { await api('/api/auth/logout', { method: 'POST' }); } catch (error) { /* 忽略退出错误 */ }
        window.location.href = '/login';
      });
    }

    appEl.addEventListener('click', (event) => {
      const navTarget = event.target.closest('[data-nav]');
      if (navTarget) {
        event.preventDefault();
        closeSidebar();
        const dest = navTarget.dataset.nav;
        const prompt = navTarget.dataset.prompt;
        if (prompt) {
          state.pendingPrompt = prompt;
          if (dest === 'chat' && state.view !== 'chat') state.chatSessionId = null;
        }
        switchView(dest);
        return;
      }
      const retry = event.target.closest('[data-action="retry"]');
      if (retry) {
        switchView(state.view);
      }
    });

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') closeSidebar();
    });
  }

  /* ------------------------------------------------------------------------
     Shared UI pieces
     ------------------------------------------------------------------------ */
  function emptyState(iconName, title, desc, actionHtml = '', compact = false) {
    return `<div class="empty-state${compact ? ' compact' : ''}">
      <div class="empty-icon">${icon(iconName)}</div>
      <div class="empty-title">${esc(title)}</div>
      <div class="empty-desc">${esc(desc)}</div>
      ${actionHtml || ''}
    </div>`;
  }

  function alertBox(type, html) {
    const iconName = type === 'success' ? 'check' : type === 'error' ? 'alert' : type === 'warning' ? 'alert' : 'info';
    return `<div class="alert alert-${type}">${icon(iconName)}<div>${html}</div></div>`;
  }

  function panelLink(label, view) {
    return `<button type="button" class="panel-link" data-nav="${view}">${esc(label)}${icon('arrowRight')}</button>`;
  }

  function examCard(item) {
    const date = parseDateOnly(item.exam_date);
    const month = date ? date.getMonth() + 1 : '';
    const day = date ? pad2(date.getDate()) : '--';
    const weekday = item.weekday_label || (date ? WEEKDAYS[(date.getDay() + 6) % 7] : '');
    const upcoming = Boolean(item.is_upcoming);
    const countdown = countdownText(item);
    const urgency = upcoming && !item.is_ongoing && Number(item.days_until) <= 3 ? ' is-soon' : '';
    return `<article class="exam-card${upcoming ? '' : ' is-past'}">
      <div class="exam-date">
        <span class="exam-date-month">${month}月</span>
        <span class="exam-date-day">${day}</span>
        <span class="exam-date-weekday">${esc(weekday)}</span>
      </div>
      <div class="exam-main">
        <div class="exam-title-row">
          <h3 class="exam-title">${esc(item.course_name)} · ${esc(item.title)}</h3>
          ${examTypeBadge(item.exam_type)}
        </div>
        <div class="exam-meta">
          <span class="exam-meta-item">${icon('clock')}${esc(item.start_time)}–${esc(item.end_time)}</span>
          <span class="exam-meta-item">${icon('pin')}${esc(item.location)}</span>
          <span class="exam-meta-item">${icon('user')}${esc(item.teacher_name)}</span>
        </div>
      </div>
      <div class="exam-side">
        <span class="countdown${urgency}${upcoming ? '' : ' is-past'}">${esc(countdown)}</span>
        <div class="exam-seat">${esc(item.seat_no || '待定')}<small>座位号</small></div>
      </div>
    </article>`;
  }

  function assignmentCard(item) {
    const open = Boolean(item.is_open);
    const days = Number(item.days_until || 0);
    const tone = courseTone(item.course_code);
    const urgency = open && days <= 1 ? ' is-soon' : '';
    return `<article class="assignment-card${open ? '' : ' is-closed'}">
      <div class="assignment-icon tone-${tone}">${icon('clipboard')}</div>
      <div class="assignment-main">
        <div class="assignment-title-row">
          <h3 class="assignment-title">${esc(item.course_name)} · ${esc(item.title)}</h3>
        </div>
        <p class="assignment-desc">${esc(item.description || '暂无补充说明')}</p>
        <div class="assignment-meta">
          <span>${icon('calendar')}截止 ${formatDateTimeCN(item.due_date)}</span>
          <span>${icon('award')}满分 ${esc(item.max_score)} 分</span>
          <span>${icon('user')}${esc(item.teacher_name)}</span>
        </div>
      </div>
      <div class="assignment-side">
        <span class="deadline-chip${open ? '' : ' is-closed'}${urgency}">${deadlineText(item)}</span>
        <span class="badge ${open ? 'badge-teal' : 'badge-gray'}">${open ? '进行中' : '已截止'}</span>
      </div>
    </article>`;
  }

  function timetableGridHTML(items) {
    if (!items || !items.length) {
      return emptyState('calendar', '暂无课程安排', '当前没有查询到课程，请稍后再试或联系教务老师。');
    }
    const slots = Array.from(new Set([1, 3, 5, 7, 9, ...items.map((item) => Number(item.start_period))])).sort((a, b) => a - b);
    const today = currentWeekdayNumber();
    const monday = weekMonday();
    let html = '<div class="timetable-scroll"><div class="timetable-grid">';
    html += '<div class="tt-corner">节次</div>';
    WEEKDAYS.forEach((label, index) => {
      const date = new Date(monday);
      date.setDate(monday.getDate() + index);
      const isToday = index + 1 === today;
      html += `<div class="tt-day-head${isToday ? ' is-today' : ''}">${label}<small>${date.getMonth() + 1}/${date.getDate()}</small></div>`;
    });
    for (const slot of slots) {
      const slotItems = items.filter((item) => Number(item.start_period) === slot);
      const first = slotItems[0];
      const startTime = first ? first.start_time : (PERIOD_TIMES[slot] || ['', ''])[0];
      const endPeriod = first ? Number(first.end_period) : slot + 1;
      const endTime = first ? first.end_time : (PERIOD_TIMES[endPeriod] || ['', ''])[1];
      html += `<div class="tt-time"><strong>第 ${slot}-${endPeriod} 节</strong><span>${startTime}<br>${endTime}</span></div>`;
      WEEKDAYS.forEach((label, index) => {
        const weekday = index + 1;
        const cellItems = slotItems.filter((item) => Number(item.weekday) === weekday);
        const isToday = weekday === today;
        html += `<div class="tt-cell${isToday ? ' is-today' : ''}">`;
        for (const item of cellItems) {
          html += `<div class="tt-course tone-${courseTone(item.course_code)}">
            <div class="tt-course-title">${esc(item.course_name)}</div>
            <div class="tt-course-meta">
              <span>${icon('pin')}${esc(item.location)}</span>
              <span>${esc(item.period_text)} · ${esc(item.week_range)}</span>
              <span>${esc(item.teacher_name)}</span>
            </div>
          </div>`;
        }
        html += '</div>';
      });
    }
    html += '</div></div>';
    return html;
  }

  function timetablePanelHTML(items, title, subtitle) {
    const seen = new Set();
    const legend = [];
    for (const item of (items || [])) {
      if (!seen.has(item.course_code)) {
        seen.add(item.course_code);
        legend.push(`<span class="tt-legend-item tone-${courseTone(item.course_code)}"><span class="tt-legend-dot"></span>${esc(item.course_name)}</span>`);
      }
    }
    return `<section class="panel timetable-card">
      <div class="timetable-toolbar">
        <div><h3>${esc(title)}</h3><p>${esc(subtitle)}</p></div>
      </div>
      ${legend.length ? `<div class="tt-legend">${legend.join('')}</div>` : ''}
      ${timetableGridHTML(items || [])}
    </section>`;
  }

  function miniAssignment(item) {
    const due = parseLocalDateTime(item.due_date);
    const tone = courseTone(item.course_code);
    const day = due ? pad2(due.getDate()) : '--';
    const month = due ? `${due.getMonth() + 1}月` : '';
    const urgency = item.is_open && Number(item.days_until) <= 1 ? ' is-soon' : '';
    return `<div class="mini-item">
      <div class="mini-date tone-${tone}"><strong>${day}</strong><small>${month}</small></div>
      <div class="mini-body">
        <div class="mini-title">${esc(item.course_name)} · ${esc(item.title)}</div>
        <div class="mini-meta"><span>${icon('clock')}${formatDateTimeCN(item.due_date)}</span><span>满分 ${esc(item.max_score)} 分</span></div>
      </div>
      <div class="mini-side">
        <span class="deadline-chip${item.is_open ? '' : ' is-closed'}${urgency}">${deadlineText(item)}</span>
      </div>
    </div>`;
  }

  function miniExam(item) {
    const date = parseDateOnly(item.exam_date);
    const day = date ? pad2(date.getDate()) : '--';
    const month = date ? `${date.getMonth() + 1}月` : '';
    return `<div class="mini-item">
      <div class="mini-date tone-amber"><strong>${day}</strong><small>${month}</small></div>
      <div class="mini-body">
        <div class="mini-title">${esc(item.course_name)} · ${esc(item.title)}</div>
        <div class="mini-meta"><span>${formatDateCN(item.exam_date)} ${esc(item.start_time)}</span><span>${esc(item.location)}</span><span>座位 ${esc(item.seat_no)}</span></div>
      </div>
      <div class="mini-side">
        <span class="countdown">${esc(countdownText(item))}</span>
      </div>
    </div>`;
  }

  /* ------------------------------------------------------------------------
     Student views
     ------------------------------------------------------------------------ */
  async function renderStudentOverview() {
    const data = await api('/api/student/overview');
    if (state.view !== 'overview') return;
    const stats = data.stats || {};
    state.badges.assignments = stats.pending_assignment_count || 0;
    renderNav();
    const next = data.next_class;
    const nextHTML = next
      ? `<div class="hero-focus-label">${icon('clock')} 下一节课</div>
         <strong>${esc(next.course_name)}</strong>
         <p>${esc(next.location)} · ${esc(next.period_text)} · ${esc(next.teacher_name)}</p>
         <div class="hero-focus-time">${esc(next.starts_label)}</div>`
      : `<div class="hero-focus-label">${icon('clock')} 下一节课</div>
         <strong>暂无课程安排</strong>
         <p class="hero-focus-empty">当前没有查到待上的课程。可以到「我的课表」查看完整安排。</p>`;

    const assignments = data.upcoming_assignments || [];
    const exams = data.upcoming_exams || [];

    viewEl.innerHTML = `<div class="page-stack">
      <section class="hero-card">
        <div class="hero-copy">
          <span class="hero-eyebrow">${icon('calendar')} ${esc(data.semester || state.semester)} · ${esc(todayLabel())}</span>
          <h2 class="hero-title">${esc(greetingText())}，<span>${esc(data.profile.name)}</span></h2>
          <p class="hero-text">今天有 ${esc(stats.today_class_count ?? 0)} 节课，${esc(stats.pending_assignment_count ?? 0)} 项作业待完成，${esc(stats.upcoming_exam_count ?? 0)} 场考试即将到来。需要帮助时，可以直接问 AI 助手。</p>
          <div class="hero-actions">
            <button type="button" class="btn btn-white" data-nav="chat" data-prompt="我明天有什么课？">${icon('sparkles')}问问 AI 助手</button>
            <button type="button" class="btn btn-glass" data-nav="timetable">${icon('calendar')}查看完整课表</button>
          </div>
        </div>
        <div class="hero-focus">${nextHTML}</div>
      </section>

      <div class="stat-grid">
        <div class="stat-card">
          <span class="stat-icon tone-blue">${icon('layers')}</span>
          <div class="stat-data"><span class="stat-value">${esc(stats.course_count ?? 0)}</span><span class="stat-label">本学期课程</span><span class="stat-meta">每周 ${esc(stats.week_class_count ?? 0)} 节</span></div>
        </div>
        <div class="stat-card">
          <span class="stat-icon tone-amber">${icon('clipboard')}</span>
          <div class="stat-data"><span class="stat-value">${esc(stats.pending_assignment_count ?? 0)}</span><span class="stat-label">待交作业</span><span class="stat-meta">按截止时间排序</span></div>
        </div>
        <div class="stat-card">
          <span class="stat-icon tone-rose">${icon('calendarCheck')}</span>
          <div class="stat-data"><span class="stat-value">${esc(stats.upcoming_exam_count ?? 0)}</span><span class="stat-label">即将考试</span><span class="stat-meta">含随堂测验</span></div>
        </div>
        <div class="stat-card">
          <span class="stat-icon tone-teal">${icon('clock')}</span>
          <div class="stat-data"><span class="stat-value">${esc(stats.today_class_count ?? 0)}</span><span class="stat-label">今日课程</span><span class="stat-meta">${esc(todayLabel())}</span></div>
        </div>
      </div>

      <div class="content-grid">
        <section class="panel">
          <div class="panel-head">
            <div><div class="panel-title"><span class="title-icon">${icon('clipboard')}</span>待办作业</div><p class="panel-sub">按截止时间排列，别错过提交。</p></div>
            ${panelLink('全部作业', 'assignments')}
          </div>
          <div class="panel-body">
            ${assignments.length ? `<div class="mini-list">${assignments.map(miniAssignment).join('')}</div>` : emptyState('clipboard', '没有待交作业', '目前所有作业都已截止或已完成。', '', true)}
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div><div class="panel-title"><span class="title-icon">${icon('calendarCheck')}</span>即将举行的考试</div><p class="panel-sub">时间、地点和座位号都在这里。</p></div>
            ${panelLink('全部考试', 'exams')}
          </div>
          <div class="panel-body">
            ${exams.length ? `<div class="mini-list">${exams.map(miniExam).join('')}</div>` : emptyState('calendarCheck', '暂无考试安排', '近期没有即将举行的考试。', '', true)}
          </div>
        </section>
      </div>
    </div>`;
  }

  async function renderStudentTimetable() {
    const data = await api('/api/student/timetable');
    if (state.view !== 'timetable') return;
    const items = data.items || [];
    const semester = (items[0] && items[0].semester) || state.semester;
    viewEl.innerHTML = `<div class="page-stack">
      ${timetablePanelHTML(items, '我的课表', `${semester} · 共 ${items.length} 节`)}
      <div class="alert alert-info">${icon('info')}<div>课表按当前学期展示。调停课或临时教室变更，请以教务系统和任课教师通知为准。</div></div>
    </div>`;
  }

  async function renderStudentExams() {
    const data = await api('/api/student/exams');
    if (state.view !== 'exams') return;
    const items = data.items || [];
    const counts = {
      all: items.length,
      upcoming: items.filter((item) => item.is_upcoming).length,
      past: items.filter((item) => !item.is_upcoming).length,
    };
    let filter = counts.upcoming > 0 ? 'upcoming' : 'all';
    const labels = { all: '全部', upcoming: '即将开始', past: '已结束' };

    viewEl.innerHTML = `<div class="page-stack">
      <div class="toolbar">
        <div><h2 style="font-size:17px;font-weight:700">共 ${items.length} 场考试</h2><p style="margin-top:3px;color:var(--muted);font-size:12px">请提前确认考场与座位号。</p></div>
        <div class="segmented" id="examFilter" role="tablist" aria-label="考试筛选">
          ${['all', 'upcoming', 'past'].map((key) => `<button type="button" class="segment${key === filter ? ' is-active' : ''}" data-exam-filter="${key}" role="tab" aria-selected="${key === filter}">${labels[key]} ${counts[key]}</button>`).join('')}
        </div>
      </div>
      <div class="exam-list" id="examList"></div>
      <div class="alert alert-info">${icon('info')}<div>参加考试须携带学生证和身份证，提前 15 分钟入场。<button type="button" class="link-btn" data-nav="chat" data-prompt="考试需要带什么证件？" style="margin-left:4px">查看考试规定${icon('arrowRight')}</button></div></div>
    </div>`;

    const listEl = document.getElementById('examList');
    const filterEl = document.getElementById('examFilter');

    function paint() {
      const shown = filter === 'all' ? items : items.filter((item) => (filter === 'upcoming' ? item.is_upcoming : !item.is_upcoming));
      if (!shown.length) {
        const title = filter === 'past' ? '还没有已结束的考试' : filter === 'upcoming' ? '暂无即将举行的考试' : '暂无考试安排';
        const desc = filter === 'upcoming' ? '近期没有需要参加的考试，先安心准备课程吧。' : '等有新的考试安排后，会显示在这里。';
        listEl.innerHTML = `<div class="panel">${emptyState('calendarCheck', title, desc)}</div>`;
      } else {
        listEl.innerHTML = shown.map(examCard).join('');
      }
      Array.from(filterEl.querySelectorAll('[data-exam-filter]')).forEach((button) => {
        const active = button.dataset.examFilter === filter;
        button.classList.toggle('is-active', active);
        button.setAttribute('aria-selected', String(active));
      });
    }

    filterEl.addEventListener('click', (event) => {
      const button = event.target.closest('[data-exam-filter]');
      if (!button) return;
      filter = button.dataset.examFilter;
      paint();
    });
    paint();
  }

  async function renderStudentAssignments() {
    const data = await api('/api/student/assignments');
    if (state.view !== 'assignments') return;
    const items = data.items || [];
    const counts = {
      all: items.length,
      open: items.filter((item) => item.is_open).length,
      closed: items.filter((item) => !item.is_open).length,
    };
    state.badges.assignments = counts.open;
    renderNav();
    let filter = counts.open > 0 ? 'open' : 'all';
    const labels = { open: '待提交', all: '全部', closed: '已截止' };

    viewEl.innerHTML = `<div class="page-stack">
      <div class="toolbar">
        <div><h2 style="font-size:17px;font-weight:700">共 ${items.length} 项作业</h2><p style="margin-top:3px;color:var(--muted);font-size:12px">当前有 ${counts.open} 项待提交。</p></div>
        <div class="segmented" id="assignmentFilter" role="tablist" aria-label="作业筛选">
          ${['open', 'all', 'closed'].map((key) => `<button type="button" class="segment${key === filter ? ' is-active' : ''}" data-assignment-filter="${key}" role="tab" aria-selected="${key === filter}">${labels[key]} ${counts[key]}</button>`).join('')}
        </div>
      </div>
      <div class="assignment-list" id="assignmentList"></div>
    </div>`;

    const listEl = document.getElementById('assignmentList');
    const filterEl = document.getElementById('assignmentFilter');

    function paint() {
      const shown = filter === 'all' ? items : items.filter((item) => (filter === 'open' ? item.is_open : !item.is_open));
      if (!shown.length) {
        const isOpen = filter === 'open';
        const title = filter === 'closed' ? '还没有已截止的作业' : isOpen ? '太棒了，没有待交作业' : '暂无作业';
        const desc = isOpen ? '所有作业都已截止。可以到「全部」里回顾已完成的任务。' : '老师发布作业后，会显示在这里。';
        listEl.innerHTML = `<div class="panel">${emptyState('clipboard', title, desc)}</div>`;
      } else {
        listEl.innerHTML = shown.map(assignmentCard).join('');
      }
      Array.from(filterEl.querySelectorAll('[data-assignment-filter]')).forEach((button) => {
        const active = button.dataset.assignmentFilter === filter;
        button.classList.toggle('is-active', active);
        button.setAttribute('aria-selected', String(active));
      });
    }

    filterEl.addEventListener('click', (event) => {
      const button = event.target.closest('[data-assignment-filter]');
      if (!button) return;
      filter = button.dataset.assignmentFilter;
      paint();
    });
    paint();
  }

  /* ------------------------------------------------------------------------
     Teacher views
     ------------------------------------------------------------------------ */
  function courseCardHTML(course) {
    const tone = courseTone(course.code);
    return `<article class="course-card tone-${tone}">
      <div class="course-card-top">
        <span class="course-code">${esc(course.code)}</span>
        <span class="course-count">${esc(course.student_count)} 人选课</span>
      </div>
      <h4 class="course-name">${esc(course.name)}</h4>
      <p class="course-desc">${esc(course.description || '暂无课程简介')}</p>
      <div class="course-schedule">${icon('calendar')}<span>${esc(course.schedule_summary || '上课时间待定')}</span></div>
      <div class="course-foot"><span>${esc(course.credits)} 学分</span><button type="button" class="link-btn" data-nav="chat" data-prompt="《${esc(course.name)}》有哪些学生？">查看学生${icon('arrowRight')}</button></div>
    </article>`;
  }

  function teacherExamMini(item) {
    const date = parseDateOnly(item.exam_date);
    const day = date ? pad2(date.getDate()) : '--';
    const month = date ? `${date.getMonth() + 1}月` : '';
    return `<div class="mini-item">
      <div class="mini-date tone-rose"><strong>${day}</strong><small>${month}</small></div>
      <div class="mini-body">
        <div class="mini-title">${esc(item.course_name)} · ${esc(item.title)}</div>
        <div class="mini-meta"><span>${formatDateCN(item.exam_date)} ${esc(item.start_time)}–${esc(item.end_time)}</span><span>${esc(item.location)}</span><span>${esc(item.audience_count ?? item.seat_count ?? 0)} 人</span></div>
      </div>
      <div class="mini-side"><span class="countdown">${esc(countdownText(item))}</span></div>
    </div>`;
  }

  async function renderTeacherOverview() {
    const data = await api('/api/teacher/overview');
    if (state.view !== 'overview') return;
    state.teacherCourses = data.courses || [];
    const stats = data.stats || {};
    const firstExam = (data.upcoming_exams || [])[0];
    const focusHTML = firstExam
      ? `<div class="hero-focus-label">${icon('calendarCheck')} 最近一场考试</div>
         <strong>${esc(firstExam.course_name)} · ${esc(firstExam.title)}</strong>
         <p>${esc(formatDateCN(firstExam.exam_date))} ${esc(firstExam.start_time)}–${esc(firstExam.end_time)} · ${esc(firstExam.location)}</p>
         <div class="hero-focus-time">${esc(firstExam.audience_count ?? 0)} 名学生 · 已分配 ${esc(firstExam.seat_count ?? 0)} 个座位</div>`
      : `<div class="hero-focus-label">${icon('calendarCheck')} 最近一场考试</div>
         <strong>暂无考试安排</strong>
         <p class="hero-focus-empty">还没有发布即将举行的考试。需要时可立即安排并自动分配座位。</p>`;

    const courses = data.courses || [];
    const assignments = data.recent_assignments || [];
    const exams = data.upcoming_exams || [];

    viewEl.innerHTML = `<div class="page-stack">
      <section class="hero-card role-teacher">
        <div class="hero-copy">
          <span class="hero-eyebrow">${icon('cap')} ${esc(state.semester)} · ${esc(todayLabel())}</span>
          <h2 class="hero-title">${esc(greetingText())}，<span>${esc(data.profile.name)}</span>老师</h2>
          <p class="hero-text">${esc(data.profile.title || '老师')} · ${esc(data.profile.department || '')}。你目前教授 ${esc(stats.course_count ?? 0)} 门课程，共有 ${esc(stats.student_count ?? 0)} 名学生选修。作业与考试发布后会立即同步给学生。</p>
          <div class="hero-actions">
            <button type="button" class="btn btn-white" data-nav="publish-assignment">${icon('filePlus')}发布作业</button>
            <button type="button" class="btn btn-glass" data-nav="publish-exam">${icon('calendarCheck')}发布考试</button>
          </div>
        </div>
        <div class="hero-focus">${focusHTML}</div>
      </section>

      <div class="stat-grid">
        <div class="stat-card">
          <span class="stat-icon tone-blue">${icon('layers')}</span>
          <div class="stat-data"><span class="stat-value">${esc(stats.course_count ?? 0)}</span><span class="stat-label">授课课程</span><span class="stat-meta">${esc(state.semester)}</span></div>
        </div>
        <div class="stat-card">
          <span class="stat-icon tone-teal">${icon('users')}</span>
          <div class="stat-data"><span class="stat-value">${esc(stats.student_count ?? 0)}</span><span class="stat-label">选课学生</span><span class="stat-meta">已去重统计</span></div>
        </div>
        <div class="stat-card">
          <span class="stat-icon tone-amber">${icon('clipboard')}</span>
          <div class="stat-data"><span class="stat-value">${esc(stats.open_assignment_count ?? 0)}</span><span class="stat-label">进行中作业</span><span class="stat-meta">学生端同步可见</span></div>
        </div>
        <div class="stat-card">
          <span class="stat-icon tone-rose">${icon('calendarCheck')}</span>
          <div class="stat-data"><span class="stat-value">${esc(stats.upcoming_exam_count ?? 0)}</span><span class="stat-label">即将举行考试</span><span class="stat-meta">座位已自动分配</span></div>
        </div>
      </div>

      <section class="panel">
        <div class="panel-head">
          <div><div class="panel-title"><span class="title-icon">${icon('layers')}</span>我的课程</div><p class="panel-sub">点击课程卡片底部，可查看选修该课程的名单。</p></div>
            <button type="button" class="btn btn-soft btn-sm" data-nav="students">${icon('users')}学生查询</button>
        </div>
        <div class="panel-body">
          ${courses.length ? `<div class="course-grid">${courses.map(courseCardHTML).join('')}</div>` : emptyState('layers', '还没有授课课程', '请联系教务管理员为你的账号分配课程。')}
        </div>
      </section>

      <div class="content-grid">
        <section class="panel">
          <div class="panel-head">
            <div><div class="panel-title"><span class="title-icon">${icon('clipboard')}</span>最近发布的作业</div><p class="panel-sub">发布后会实时出现在学生的作业列表中。</p></div>
            ${panelLink('发布新作业', 'publish-assignment')}
          </div>
          <div class="panel-body">
            ${assignments.length ? `<div class="mini-list">${assignments.map(miniAssignment).join('')}</div>` : emptyState('clipboard', '还没有发布作业', '从左侧「发布作业」开始，设置标题和截止时间即可。', '', true)}
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div><div class="panel-title"><span class="title-icon">${icon('calendarCheck')}</span>即将举行的考试</div><p class="panel-sub">系统会按学号顺序自动分配座位号。</p></div>
            ${panelLink('发布新考试', 'publish-exam')}
          </div>
          <div class="panel-body">
            ${exams.length ? `<div class="mini-list">${exams.map(teacherExamMini).join('')}</div>` : emptyState('calendarCheck', '还没有安排考试', '发布考试后，学生刷新页面即可查看时间和座位号。', '', true)}
          </div>
        </section>
      </div>
    </div>`;
  }

  function courseOptionsHTML(courses) {
    return courses.map((course) => `<option value="${esc(course.id)}">${esc(course.name)}（${esc(course.code)}）· ${esc(course.student_count)} 人</option>`).join('');
  }

  function publishAside(courses, type) {
    const isExam = type === 'exam';
    const coursesHTML = courses.length
      ? courses.map((course, index) => `<div class="aside-course"><strong>${esc(course.name)}</strong><small>${esc(course.student_count)} 人 · ${esc(course.credits)} 学分</small></div>`).join('')
      : '';
    return `<aside class="panel aside-panel">
      <h3>${icon(isExam ? 'calendarCheck' : 'clipboard')}${isExam ? '发布考试说明' : '发布作业说明'}</h3>
      <p>${isExam ? '填写考试信息后，系统会为所有选课学生生成座位号，学生端立即同步。' : '填写作业信息后，所有选修该课程的学生都会在「我的作业」中看到。'}</p>
      <ol class="aside-list">
        <li><span class="step-num">1</span><span>选择要发布到的课程。</span></li>
        <li><span class="step-num">2</span><span>${isExam ? '填写日期、起止时间与考场。' : '填写标题、截止时间与作业说明。'}</span></li>
        <li><span class="step-num">3</span><span>${isExam ? '提交后自动分配座位，学生可查看座位号。' : '提交后学生端作业列表立即更新。'}</span></li>
      </ol>
      <div class="aside-note">${isExam ? '提交前请确认考试时间不与学校统一安排冲突。座位号格式为 A-01、A-02……' : '截止时间必须晚于当前时间；满分范围 1–200 分。'}</div>
      ${coursesHTML ? `<div class="aside-courses">${coursesHTML}</div>` : ''}
    </aside>`;
  }

  async function renderPublishAssignment() {
    const data = await api('/api/teacher/courses');
    if (state.view !== 'publish-assignment') return;
    const courses = data.courses || [];
    if (!courses.length) {
      viewEl.innerHTML = `<section class="panel">${emptyState('layers', '还没有可发布的课程', '请先让教务管理员为你的账号分配授课课程。')}</section>`;
      return;
    }
    const dueDefault = defaultDueValue();
    viewEl.innerHTML = `<div class="page-stack">
      <div class="publish-grid">
        <section class="panel form-panel">
          <div class="form-head">
            <span class="eyebrow">TEACHING NOTICE</span>
            <h2>发布一份新作业</h2>
            <p>学生端会按截止时间排序展示，并在学习概览中提示待办。</p>
          </div>
          <div class="form-feedback" id="assignmentFeedback" role="status" aria-live="polite"></div>
          <form id="assignmentForm" novalidate>
            <div class="form-grid">
              <div class="form-section-label">基本信息</div>
              <div class="field">
                <label for="assignmentCourse">课程 <span class="req">*</span></label>
                <select id="assignmentCourse" name="course" required>${courseOptionsHTML(courses)}</select>
              </div>
              <div class="field">
                <label for="assignmentTitle">作业标题 <span class="req">*</span></label>
                <input id="assignmentTitle" name="title" type="text" maxlength="150" placeholder="例如：实验五 图的最短路径" required>
              </div>
              <div class="form-section-label">时间与评分</div>
              <div class="field">
                <label for="assignmentDue">截止时间 <span class="req">*</span></label>
                <input id="assignmentDue" name="due" type="datetime-local" min="${nowDateTimeInputValue()}" value="${dueDefault}" required>
                <p class="field-hint">学生会在截止时间前看到待办提醒。</p>
              </div>
              <div class="field">
                <label for="assignmentScore">满分</label>
                <input id="assignmentScore" name="score" type="number" min="1" max="200" step="1" value="100">
              </div>
              <div class="field full">
                <label for="assignmentDesc">作业说明</label>
                <textarea id="assignmentDesc" name="description" maxlength="5000" placeholder="例如：提交源代码与实验报告，要求独立完成。"></textarea>
                <p class="field-hint">最多 5000 字，学生端会在作业卡片中展示前两行摘要。</p>
              </div>
            </div>
            <div class="form-actions">
              <span class="form-hint-inline">发布后将立即同步到学生端</span>
              <button type="button" class="btn btn-ghost" id="assignmentReset">重置</button>
              <button type="submit" class="btn btn-primary" id="assignmentSubmit">
                <span class="btn-label">${icon('filePlus')}发布作业</span>
                <span class="btn-spinner" aria-hidden="true"></span>
              </button>
            </div>
          </form>
        </section>
        ${publishAside(courses, 'assignment')}
      </div>
    </div>`;

    const form = document.getElementById('assignmentForm');
    const feedback = document.getElementById('assignmentFeedback');
    const submit = document.getElementById('assignmentSubmit');
    const courseSelect = document.getElementById('assignmentCourse');
    const titleInput = document.getElementById('assignmentTitle');
    const dueInput = document.getElementById('assignmentDue');
    const scoreInput = document.getElementById('assignmentScore');
    const descInput = document.getElementById('assignmentDesc');

    function showFeedback(type, html) {
      feedback.classList.remove('is-hidden');
      feedback.innerHTML = alertBox(type, html);
    }

    function resetFields() {
      titleInput.value = '';
      descInput.value = '';
      scoreInput.value = '100';
      dueInput.value = defaultDueValue();
      dueInput.min = nowDateTimeInputValue();
    }

    document.getElementById('assignmentReset').addEventListener('click', () => {
      resetFields();
      feedback.classList.add('is-hidden');
      feedback.innerHTML = '';
    });

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!titleInput.value.trim()) {
        showFeedback('error', '请填写作业标题。');
        titleInput.focus();
        return;
      }
      if (!dueInput.value) {
        showFeedback('error', '请选择截止时间。');
        dueInput.focus();
        return;
      }
      const maxScore = Number(scoreInput.value);
      if (!Number.isFinite(maxScore) || maxScore < 1 || maxScore > 200) {
        showFeedback('error', '满分需在 1 到 200 之间。');
        scoreInput.focus();
        return;
      }
      feedback.classList.add('is-hidden');
      feedback.innerHTML = '';
      btnLoading(submit, true, '发布中…');
      try {
        const payload = await api('/api/teacher/assignments', {
          method: 'POST',
          body: {
            course_id: Number(courseSelect.value),
            title: titleInput.value.trim(),
            description: descInput.value.trim(),
            due_date: dueInput.value,
            max_score: maxScore,
          },
        });
        const assignment = payload.assignment || {};
        showFeedback('success', `${esc(payload.message || '作业发布成功')}。${assignment.id ? `<button type="button" class="link-btn" data-nav="overview" style="margin-left:4px">返回工作台${icon('arrowRight')}</button>` : ''}`);
        toast(payload.message || '作业发布成功', 'success');
        resetFields();
        titleInput.focus();
      } catch (error) {
        showFeedback('error', esc(escapeErrorMessage(error)));
        toast(escapeErrorMessage(error), 'error');
      } finally {
        btnLoading(submit, false);
      }
    });
  }

  async function renderPublishExam() {
    const data = await api('/api/teacher/courses');
    if (state.view !== 'publish-exam') return;
    const courses = data.courses || [];
    if (!courses.length) {
      viewEl.innerHTML = `<section class="panel">${emptyState('layers', '还没有可发布的课程', '请先让教务管理员为你的账号分配授课课程。')}</section>`;
      return;
    }
    const dateDefault = defaultExamDateValue();
    viewEl.innerHTML = `<div class="page-stack">
      <div class="publish-grid">
        <section class="panel form-panel">
          <div class="form-head">
            <span class="eyebrow">EXAM ARRANGEMENT</span>
            <h2>安排一场新考试</h2>
            <p>提交后系统会按学号为选课学生自动分配座位，并同步到学生端考试安排。</p>
          </div>
          <div class="form-feedback" id="examFeedback" role="status" aria-live="polite"></div>
          <form id="examForm" novalidate>
            <div class="form-grid">
              <div class="form-section-label">考试信息</div>
              <div class="field">
                <label for="examCourse">课程 <span class="req">*</span></label>
                <select id="examCourse" required>${courseOptionsHTML(courses)}</select>
              </div>
              <div class="field">
                <label for="examTitle">考试标题 <span class="req">*</span></label>
                <input id="examTitle" type="text" maxlength="150" value="期末考试" required>
              </div>
              <div class="field">
                <label for="examType">考试类型</label>
                <select id="examType">
                  <option value="期末考试">期末考试</option>
                  <option value="期中考试">期中考试</option>
                  <option value="随堂测验">随堂测验</option>
                  <option value="补考">补考</option>
                </select>
              </div>
              <div class="field">
                <label for="examDate">考试日期 <span class="req">*</span></label>
                <input id="examDate" type="date" min="${dateOnlyISO(new Date())}" value="${dateDefault}" required>
              </div>
              <div class="field">
                <label for="examStart">开始时间 <span class="req">*</span></label>
                <input id="examStart" type="time" value="09:00" required>
              </div>
              <div class="field">
                <label for="examEnd">结束时间 <span class="req">*</span></label>
                <input id="examEnd" type="time" value="11:00" required>
              </div>
              <div class="field full">
                <label for="examLocation">考试地点 <span class="req">*</span></label>
                <input id="examLocation" type="text" maxlength="120" placeholder="例如：教一-101" required>
                <p class="field-hint">请填写具体教学楼与教室，方便学生提前找考场。</p>
              </div>
            </div>
            <div class="form-actions">
              <span class="form-hint-inline">提交后自动分配座位，无需手动录入</span>
              <button type="button" class="btn btn-ghost" id="examReset">重置</button>
              <button type="submit" class="btn btn-primary" id="examSubmit">
                <span class="btn-label">${icon('calendarCheck')}发布考试</span>
                <span class="btn-spinner" aria-hidden="true"></span>
              </button>
            </div>
          </form>
        </section>
        ${publishAside(courses, 'exam')}
      </div>
    </div>`;

    const form = document.getElementById('examForm');
    const feedback = document.getElementById('examFeedback');
    const submit = document.getElementById('examSubmit');
    const courseSelect = document.getElementById('examCourse');
    const titleInput = document.getElementById('examTitle');
    const typeInput = document.getElementById('examType');
    const dateInput = document.getElementById('examDate');
    const startInput = document.getElementById('examStart');
    const endInput = document.getElementById('examEnd');
    const locationInput = document.getElementById('examLocation');

    function showFeedback(type, html) {
      feedback.classList.remove('is-hidden');
      feedback.innerHTML = alertBox(type, html);
    }

    function resetFields() {
      titleInput.value = '期末考试';
      typeInput.value = '期末考试';
      dateInput.value = defaultExamDateValue();
      dateInput.min = dateOnlyISO(new Date());
      startInput.value = '09:00';
      endInput.value = '11:00';
      locationInput.value = '';
    }

    document.getElementById('examReset').addEventListener('click', () => {
      resetFields();
      feedback.classList.add('is-hidden');
      feedback.innerHTML = '';
    });

    typeInput.addEventListener('change', () => {
      const currentTitle = titleInput.value.trim();
      const defaultTitles = ['期末考试', '期中考试', '随堂测验', '补考', ''];
      if (defaultTitles.includes(currentTitle)) titleInput.value = typeInput.value;
    });

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!titleInput.value.trim()) {
        showFeedback('error', '请填写考试标题。');
        titleInput.focus();
        return;
      }
      if (!dateInput.value) {
        showFeedback('error', '请选择考试日期。');
        dateInput.focus();
        return;
      }
      if (!startInput.value || !endInput.value) {
        showFeedback('error', '请选择开始和结束时间。');
        return;
      }
      if (startInput.value >= endInput.value) {
        showFeedback('error', '结束时间必须晚于开始时间。');
        endInput.focus();
        return;
      }
      if (!locationInput.value.trim()) {
        showFeedback('error', '请填写考试地点。');
        locationInput.focus();
        return;
      }
      feedback.classList.add('is-hidden');
      feedback.innerHTML = '';
      btnLoading(submit, true, '发布中…');
      try {
        const payload = await api('/api/teacher/exams', {
          method: 'POST',
          body: {
            course_id: Number(courseSelect.value),
            title: titleInput.value.trim(),
            exam_type: typeInput.value,
            exam_date: dateInput.value,
            start_time: startInput.value,
            end_time: endInput.value,
            location: locationInput.value.trim(),
          },
        });
        const exam = payload.exam || {};
        showFeedback('success', `${esc(payload.message || '考试发布成功')}。${exam.id ? `<button type="button" class="link-btn" data-nav="overview" style="margin-left:4px">返回工作台${icon('arrowRight')}</button>` : ''}`);
        toast(payload.message || '考试发布成功', 'success');
        resetFields();
      } catch (error) {
        showFeedback('error', esc(escapeErrorMessage(error)));
        toast(escapeErrorMessage(error), 'error');
      } finally {
        btnLoading(submit, false);
      }
    });
  }

  async function renderStudentLookup() {
    const data = await api('/api/teacher/students');
    if (state.view !== 'students') return;
    const students = data.students || [];
    viewEl.innerHTML = `<div class="page-stack">
      <section class="panel lookup-card">
        <div class="form-head" style="margin-bottom:16px">
          <span class="eyebrow">STUDENT LOOKUP</span>
          <h2 style="margin-top:5px;font-size:20px">查询选课学生</h2>
          <p>只能查看选修了你所授课程的学生。系统会在服务端校验选课关系。</p>
        </div>
        <form class="lookup-form" id="lookupForm" novalidate>
          <div class="input-with-icon">
            ${icon('search', 'field-icon')}
            <input id="lookupInput" type="text" inputmode="numeric" maxlength="30" placeholder="输入学号，例如 20230101" autocomplete="off" required>
          </div>
          <button type="submit" class="btn btn-primary" id="lookupSubmit"><span class="btn-label">${icon('search')}查询</span><span class="btn-spinner" aria-hidden="true"></span></button>
        </form>
        ${students.length ? `<div class="student-quick"><span class="student-quick-label">我的学生</span>${students.map((student) => `<button type="button" class="student-chip" data-lookup-no="${esc(student.student_no)}"><strong>${esc(student.name)}</strong>${esc(student.student_no)}</button>`).join('')}</div>` : ''}
      </section>
      <div class="student-result" id="studentResult">
        <section class="panel">${emptyState('search', '输入学号开始查询', '可以查看学生的专业班级、课表、考试安排与待交作业。', '', true)}</section>
      </div>
    </div>`;

    const form = document.getElementById('lookupForm');
    const input = document.getElementById('lookupInput');
    const submit = document.getElementById('lookupSubmit');
    const resultEl = document.getElementById('studentResult');

    function openResultError(message) {
      resultEl.innerHTML = `<section class="panel"><div class="panel-body">${alertBox('error', esc(message))}</div></section>`;
    }

    async function loadStudent(studentNo) {
      const cleanNo = String(studentNo || '').trim();
      if (!cleanNo) {
        toast('请输入学号', 'error');
        input.focus();
        return;
      }
      resultEl.innerHTML = `<section class="panel"><div class="loading-inline"><span class="spinner"></span>正在查询学号 ${esc(cleanNo)} 的教务信息…</div></section>`;
      btnLoading(submit, true, '查询中…');
      try {
        const payload = await api(`/api/teacher/students/${encodeURIComponent(cleanNo)}`);
        if (state.view !== 'students') return;
        resultEl.innerHTML = renderStudentBundle(payload.student);
      } catch (error) {
        if (state.view !== 'students') return;
        openResultError(escapeErrorMessage(error));
      } finally {
        btnLoading(submit, false);
      }
    }

    form.addEventListener('submit', (event) => {
      event.preventDefault();
      loadStudent(input.value);
    });

    viewEl.querySelectorAll('[data-lookup-no]').forEach((button) => {
      button.addEventListener('click', () => {
        input.value = button.dataset.lookupNo;
        loadStudent(button.dataset.lookupNo);
      });
    });
  }

  function renderStudentBundle(bundle) {
    const student = bundle.profile || {};
    const timetable = bundle.timetable || [];
    const exams = (bundle.exams || []).filter((item) => item.is_upcoming);
    const assignments = (bundle.assignments || []).filter((item) => item.is_open);
    const closedCount = (bundle.assignments || []).filter((item) => !item.is_open).length;

    const profileHTML = `<section class="student-banner">
      <div class="profile-avatar">${esc(initialOf(student.name))}</div>
      <div class="student-banner-main">
        <div class="student-banner-name">${esc(student.name)}${badgeHTML(`学号 ${student.student_no}`, 'teal')}</div>
        <div class="student-banner-meta">${esc(student.major || '')} · ${esc(student.class_name || '')} · ${esc(student.grade || '')}</div>
        <div class="student-tags">
          <span>${esc(student.gender || '未填写')}</span>
          <span>${esc(student.phone || '未填写手机号')}</span>
          <span>${esc(student.email || '未填写邮箱')}</span>
        </div>
      </div>
    </section>`;

    const examHTML = exams.length
      ? `<div class="exam-list">${exams.map(examCard).join('')}</div>`
      : emptyState('calendarCheck', '暂无即将举行的考试', '该学生当前没有尚未结束的考试安排。');

    const assignmentHTML = assignments.length
      ? `<div class="assignment-list">${assignments.map(assignmentCard).join('')}</div>`
      : emptyState('clipboard', '没有待交作业', closedCount > 0 ? `该学生有 ${closedCount} 项作业已截止，可在学生端查看历史作业。` : '该学生当前没有未截止的作业。');

    return `<div class="student-result">
      ${profileHTML}
      ${timetablePanelHTML(timetable, '课表', `${esc(student.name)} · ${esc(student.class_name || '')} · 共 ${timetable.length} 节`)}
      <div class="content-grid">
        <section class="panel">
          <div class="panel-head">
            <div><div class="panel-title"><span class="title-icon">${icon('calendarCheck')}</span>考试安排</div><p class="panel-sub">仅展示尚未结束的考试。</p></div>
          </div>
          <div class="panel-body">${examHTML}</div>
        </section>
        <section class="panel">
          <div class="panel-head">
            <div><div class="panel-title"><span class="title-icon">${icon('clipboard')}</span>待交作业</div><p class="panel-sub">当前有 ${assignments.length} 项待提交${closedCount ? `，${closedCount} 项已截止` : ''}。</p></div>
          </div>
          <div class="panel-body">${assignmentHTML}</div>
        </section>
      </div>
    </div>`;
  }

  /* ------------------------------------------------------------------------
     Knowledge base
     ------------------------------------------------------------------------ */
  function categoryOptionsHTML(categories, includeAll = false) {
    const options = [];
    if (includeAll) options.push('<option value="">全部分类</option>');
    (categories || DEFAULT_CATEGORIES).forEach((category) => {
      options.push(`<option value="${esc(category)}">${esc(category)}</option>`);
    });
    return options.join('');
  }

  function knowledgeSearchPanelHTML(categories) {
    const suggestions = ['图书馆借书能借多久', '考试作弊怎么处理', '缓考怎么申请', '国家奖学金申请条件'];
    return `<section class="panel kb-search-panel">
      <div class="form-head">
        <span class="eyebrow">RAG · 校园知识库</span>
        <h2>先查资料，再回答问题</h2>
        <p>所有回答都来自学校资料库的检索片段，并会带上资料来源。可以按分类筛选，也可以直接输入问题。</p>
      </div>
      <form class="kb-search-form" id="kbSearchForm" novalidate>
        <div class="kb-search-input">
          ${icon('search', 'field-icon')}
          <input id="kbQuery" type="text" maxlength="500" placeholder="例如：图书馆借书能借多久？" autocomplete="off" required>
        </div>
        <select id="kbCategory" aria-label="资料分类">${categoryOptionsHTML(categories, true)}</select>
        <button type="submit" class="btn btn-primary" id="kbSearchBtn"><span class="btn-label">${icon('search')}检索</span><span class="btn-spinner" aria-hidden="true"></span></button>
      </form>
      <div class="kb-search-tip">
        <span>试试：</span>
        ${suggestions.map((item) => `<button type="button" class="chip" data-kb-query="${esc(item)}">${esc(item)}</button>`).join('')}
      </div>
    </section>`;
  }

  function docRowHTML(doc, canDelete) {
    return `<div class="doc-row">
      <span class="doc-icon">${icon('fileText')}</span>
      <div class="doc-main">
        <div class="doc-title">${esc(doc.title)}</div>
        <div class="doc-meta">
          ${badgeHTML(doc.category || '其他', 'teal')}
          <span class="dot">${esc(doc.chunk_count)} 个片段</span>
          <span class="dot">${esc(doc.creator || '系统内置')}</span>
          <span class="dot">${formatDateShortCN(doc.created_at)}</span>
        </div>
      </div>
      ${canDelete ? `<button type="button" class="doc-delete" data-doc-delete="${esc(doc.id)}" aria-label="删除资料 ${esc(doc.title)}" title="删除资料">${icon('trash')}</button>` : ''}
    </div>`;
  }

  function docListHTML(docs, canDelete) {
    if (!docs || !docs.length) {
      return emptyState('bookOpen', '知识库还是空的', canDelete ? '在左侧粘贴文本或上传文件，系统会自动切分并建立向量索引。' : '教师上传资料后，会显示在这里。', '', true);
    }
    return docs.map((doc) => docRowHTML(doc, canDelete)).join('');
  }

  function docsPanelHTML(docs, canDelete, title, subtitle) {
    return `<section class="panel doc-panel">
      <div class="doc-panel-head">
        <div><h3>${icon('bookOpen')}${esc(title)}</h3><p>${esc(subtitle)}</p></div>
        <span class="badge badge-teal" id="docCount">${(docs || []).length} 份</span>
      </div>
      <div class="doc-list" id="docList">${docListHTML(docs, canDelete)}</div>
    </section>`;
  }

  function uploadPanelHTML(categories) {
    return `<section class="panel upload-panel" id="uploadPanel">
      <div class="doc-panel-head">
        <div><h3>${icon('upload')}添加资料</h3><p>入库后会立即建立 Chroma 向量索引，智能助手即可检索到。</p></div>
      </div>
      <div class="upload-tabs" role="tablist" aria-label="添加方式">
        <button type="button" class="upload-tab is-active" data-upload-tab="text" role="tab" aria-selected="true">粘贴文本</button>
        <button type="button" class="upload-tab" data-upload-tab="file" role="tab" aria-selected="false">上传文件</button>
      </div>
      <div class="form-feedback" id="uploadFeedback" role="status" aria-live="polite"></div>

      <form class="upload-pane is-active" data-upload-pane="text" id="textDocForm" novalidate>
        <div class="field">
          <label for="docTitle">资料标题 <span class="req">*</span></label>
          <input id="docTitle" type="text" maxlength="200" placeholder="例如：2027 年春季学期选课通知" required>
        </div>
        <div class="field">
          <label for="docCategory">资料分类</label>
          <select id="docCategory">${categoryOptionsHTML(categories)}</select>
        </div>
        <div class="field">
          <label for="docContent">资料正文 <span class="req">*</span></label>
          <textarea id="docContent" rows="6" maxlength="300000" placeholder="粘贴规章制度、通知或办事指南正文。支持 Markdown 标题，系统会自动切分。" required></textarea>
          <p class="field-hint">最多 30 万字符。建议用「## 小标题」分段，检索效果更好。</p>
        </div>
        <button type="submit" class="btn btn-primary btn-block" id="docTextSubmit">
          <span class="btn-label">${icon('upload')}入库并建立索引</span>
          <span class="btn-spinner" aria-hidden="true"></span>
        </button>
      </form>

      <form class="upload-pane" data-upload-pane="file" id="fileDocForm" novalidate>
        <div class="field">
          <label for="uploadTitle">资料标题（可选）</label>
          <input id="uploadTitle" type="text" maxlength="200" placeholder="不填时使用文件名或 Markdown 头信息">
        </div>
        <div class="field">
          <label for="uploadCategory">资料分类</label>
          <select id="uploadCategory">${categoryOptionsHTML(categories)}</select>
        </div>
        <label class="dropzone" id="dropzone" for="fileInput" tabindex="0" role="button">
          <input class="file-input" id="fileInput" type="file" accept=".md,.markdown,.txt,.pdf,.docx">
          <span class="drop-icon">${icon('upload')}</span>
          <strong>点击选择文件，或拖拽到此处</strong>
          <small>支持 Markdown / TXT / PDF / DOCX，最大 8 MB</small>
          <span class="file-preview is-hidden" id="filePreview"></span>
        </label>
        <button type="submit" class="btn btn-primary btn-block" id="fileUploadSubmit" style="margin-top:14px">
          <span class="btn-label">${icon('upload')}上传并入库</span>
          <span class="btn-spinner" aria-hidden="true"></span>
        </button>
      </form>
    </section>`;
  }

  async function renderKnowledge() {
    const data = await api('/api/knowledge/documents');
    if (state.view !== 'knowledge') return;
    const docs = data.documents || [];
    const categories = (data.categories && data.categories.length) ? data.categories : DEFAULT_CATEGORIES;
    state.knowledgeDocs = docs;
    state.knowledgeCategories = categories;
    const isTeacher = role === 'teacher';

    const docsPanel = docsPanelHTML(
      docs,
      isTeacher,
      isTeacher ? '资料管理' : '资料目录',
      isTeacher ? '删除资料会同时移除对应向量片段，请谨慎操作。' : '这些资料构成了智能助手回答校规校纪问题的知识来源。'
    );

    viewEl.innerHTML = `<div class="page-stack">
      ${knowledgeSearchPanelHTML(categories)}
      <section class="panel is-hidden" id="kbResultPanel">
        <div class="panel-head">
          <div><div class="panel-title"><span class="title-icon">${icon('search')}</span>检索结果</div><p class="panel-sub" id="kbResultSub"></p></div>
        </div>
        <div class="panel-body"><div class="kb-results" id="kbResults"></div></div>
      </section>
      ${isTeacher ? `<div class="kb-manage-grid">${uploadPanelHTML(categories)}${docsPanel}</div>` : docsPanel}
      <div class="kb-note">${icon('info')}<div>知识库检索使用 Chroma 向量相似度，并返回相关片段与来源。不要把真实学生隐私或未公开的内部文件上传到 Demo 环境。</div></div>
    </div>`;

    bindKnowledgePage({ docs, categories, isTeacher });
  }

  function bindKnowledgePage({ isTeacher }) {
    const searchForm = document.getElementById('kbSearchForm');
    const queryInput = document.getElementById('kbQuery');
    const categoryInput = document.getElementById('kbCategory');
    const searchBtn = document.getElementById('kbSearchBtn');
    const resultPanel = document.getElementById('kbResultPanel');
    const resultsEl = document.getElementById('kbResults');
    const resultSub = document.getElementById('kbResultSub');

    async function runSearch(query, category) {
      const cleanQuery = String(query || '').trim();
      if (!cleanQuery) {
        toast('请输入要检索的问题', 'error');
        queryInput.focus();
        return;
      }
      btnLoading(searchBtn, true, '检索中…');
      resultPanel.classList.remove('is-hidden');
      resultSub.textContent = `正在检索“${cleanQuery}”…`;
      resultsEl.innerHTML = `<div class="loading-inline"><span class="spinner"></span>正在计算向量相似度…</div>`;
      resultPanel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      try {
        const params = new URLSearchParams({ q: cleanQuery, top_k: '4' });
        if (category) params.set('category', category);
        const payload = await api(`/api/knowledge/search?${params.toString()}`);
        if (state.view !== 'knowledge') return;
        const results = payload.results || [];
        resultSub.textContent = `“${cleanQuery}” · 找到 ${results.length} 条相关资料${category ? ` · 分类：${category}` : ''}`;
        if (!results.length) {
          resultsEl.innerHTML = emptyState('search', '没有找到相关资料', '换一种问法，或去掉分类筛选后再试。', '', true);
        } else {
          resultsEl.innerHTML = results.map((item) => `<article class="kb-result">
            <div class="kb-result-head">
              <div class="kb-result-title">${esc(item.title)}${badgeHTML(item.category || '其他', 'teal')}</div>
              <span class="kb-result-score">相关度 ${Math.round(Number(item.relevance || 0) * 100)}%</span>
            </div>
            <div class="kb-result-body">${esc(item.content)}</div>
            <div class="kb-result-source"><span>${icon('fileText')}${esc(item.source || '校园知识库')}</span><span>${icon('layers')}片段 #${Number(item.chunk_index || 0) + 1}</span></div>
          </article>`).join('');
        }
      } catch (error) {
        if (state.view !== 'knowledge') return;
        resultSub.textContent = '检索失败';
        resultsEl.innerHTML = alertBox('error', esc(escapeErrorMessage(error)));
      } finally {
        btnLoading(searchBtn, false);
      }
    }

    searchForm.addEventListener('submit', (event) => {
      event.preventDefault();
      runSearch(queryInput.value, categoryInput.value);
    });

    viewEl.querySelectorAll('[data-kb-query]').forEach((button) => {
      button.addEventListener('click', () => {
        queryInput.value = button.dataset.kbQuery;
        runSearch(queryInput.value, categoryInput.value);
      });
    });

    const docList = document.getElementById('docList');
    const canDelete = isTeacher;

    async function refreshDocList() {
      try {
        const payload = await api('/api/knowledge/documents');
        state.knowledgeDocs = payload.documents || [];
        if (docList) docList.innerHTML = docListHTML(state.knowledgeDocs, canDelete);
        const countEl = document.getElementById('docCount');
        if (countEl) countEl.textContent = `${state.knowledgeDocs.length} 份`;
      } catch (error) {
        toast(escapeErrorMessage(error), 'error');
      }
    }

    if (docList && canDelete) {
      docList.addEventListener('click', async (event) => {
        const button = event.target.closest('[data-doc-delete]');
        if (!button) return;
        const docId = button.dataset.docDelete;
        const doc = state.knowledgeDocs.find((item) => String(item.id) === String(docId));
        const title = doc ? doc.title : '这份资料';
        const ok = await confirmDialog('删除知识库资料', `删除《${title}》后，对应的向量片段会一并移除，智能助手将无法再检索到这份资料。`, '删除');
        if (!ok) return;
        button.disabled = true;
        try {
          const payload = await api(`/api/knowledge/documents/${encodeURIComponent(docId)}`, { method: 'DELETE' });
          toast(payload.message || '资料已删除', 'success');
          await refreshDocList();
        } catch (error) {
          button.disabled = false;
          toast(escapeErrorMessage(error), 'error');
        }
      });
    }

    if (!isTeacher) return;

    // ---------------- Teacher upload UI ----------------
    const uploadPanel = document.getElementById('uploadPanel');
    const uploadFeedback = document.getElementById('uploadFeedback');
    const uploadTabs = Array.from(uploadPanel.querySelectorAll('[data-upload-tab]'));
    const uploadPanes = Array.from(uploadPanel.querySelectorAll('[data-upload-pane]'));

    uploadTabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        uploadTabs.forEach((item) => {
          const active = item === tab;
          item.classList.toggle('is-active', active);
          item.setAttribute('aria-selected', String(active));
        });
        uploadPanes.forEach((pane) => pane.classList.toggle('is-active', pane.dataset.uploadPane === tab.dataset.uploadTab));
        uploadFeedback.classList.add('is-hidden');
      });
    });

    function showUploadFeedback(type, message) {
      uploadFeedback.classList.remove('is-hidden');
      uploadFeedback.innerHTML = alertBox(type, esc(message));
    }

    const textForm = document.getElementById('textDocForm');
    const textSubmit = document.getElementById('docTextSubmit');
    textForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      const title = document.getElementById('docTitle').value.trim();
      const category = document.getElementById('docCategory').value;
      const content = document.getElementById('docContent').value.trim();
      if (!title) {
        showUploadFeedback('error', '请填写资料标题');
        document.getElementById('docTitle').focus();
        return;
      }
      if (!content) {
        showUploadFeedback('error', '请粘贴资料正文');
        document.getElementById('docContent').focus();
        return;
      }
      btnLoading(textSubmit, true, '入库并建立索引…');
      showUploadFeedback('info', '正在切分文本并写入 Chroma 向量库，请稍候…');
      try {
        const payload = await api('/api/knowledge/documents', {
          method: 'POST',
          body: { title, category, content, source: title },
        });
        showUploadFeedback('success', payload.message || '资料已入库');
        toast(payload.message || '资料已入库', 'success');
        document.getElementById('docTitle').value = '';
        document.getElementById('docContent').value = '';
        await refreshDocList();
      } catch (error) {
        showUploadFeedback('error', escapeErrorMessage(error));
        toast(escapeErrorMessage(error), 'error');
      } finally {
        btnLoading(textSubmit, false);
      }
    });

    const fileForm = document.getElementById('fileDocForm');
    const fileInput = document.getElementById('fileInput');
    const dropzone = document.getElementById('dropzone');
    const filePreview = document.getElementById('filePreview');
    const fileSubmit = document.getElementById('fileUploadSubmit');
    let selectedFile = null;
    const MAX_FILE_BYTES = 8 * 1024 * 1024;

    function setSelectedFile(file) {
      selectedFile = file || null;
      if (selectedFile) {
        filePreview.textContent = `${selectedFile.name} · ${(selectedFile.size / 1024).toFixed(1)} KB`;
        filePreview.classList.remove('is-hidden');
      } else {
        filePreview.textContent = '';
        filePreview.classList.add('is-hidden');
      }
    }

    fileInput.addEventListener('change', () => setSelectedFile(fileInput.files && fileInput.files[0]));
    dropzone.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        fileInput.click();
      }
    });
    ['dragenter', 'dragover'].forEach((eventName) => {
      dropzone.addEventListener(eventName, (event) => {
        event.preventDefault();
        dropzone.classList.add('is-dragover');
      });
    });
    ['dragleave', 'drop'].forEach((eventName) => {
      dropzone.addEventListener(eventName, (event) => {
        event.preventDefault();
        dropzone.classList.remove('is-dragover');
      });
    });
    dropzone.addEventListener('drop', (event) => {
      const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      if (!file) return;
      try {
        const transfer = new DataTransfer();
        transfer.items.add(file);
        fileInput.files = transfer.files;
      } catch (error) { /* 某些旧浏览器不支持；仍使用 selectedFile */ }
      setSelectedFile(file);
    });

    fileForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!selectedFile) {
        showUploadFeedback('error', '请先选择要上传的文件');
        return;
      }
      if (selectedFile.size > MAX_FILE_BYTES) {
        showUploadFeedback('error', '文件不能超过 8 MB，请压缩或拆分后再上传');
        return;
      }
      const formData = new FormData();
      formData.append('file', selectedFile, selectedFile.name);
      formData.append('title', document.getElementById('uploadTitle').value.trim());
      formData.append('category', document.getElementById('uploadCategory').value);
      btnLoading(fileSubmit, true, '上传并建立索引…');
      showUploadFeedback('info', '正在上传、解析并写入向量库，请稍候…');
      try {
        const payload = await api('/api/knowledge/documents/upload', { method: 'POST', body: formData });
        showUploadFeedback('success', payload.message || '文件已上传并入库');
        toast(payload.message || '文件已上传并入库', 'success');
        document.getElementById('uploadTitle').value = '';
        fileInput.value = '';
        setSelectedFile(null);
        await refreshDocList();
      } catch (error) {
        showUploadFeedback('error', escapeErrorMessage(error));
        toast(escapeErrorMessage(error), 'error');
      } finally {
        btnLoading(fileSubmit, false);
      }
    });
  }

  /* ------------------------------------------------------------------------
     Chat
     ------------------------------------------------------------------------ */
  function teacherPublishSuggestion() {
    const course = (state.teacherCourses || [])[0];
    const courseName = course ? course.name : '我的课程';
    const date = new Date();
    date.setDate(date.getDate() + 5);
    return `给${courseName}发布作业：第三章课后习题，说明：完成教材第三章习题，截止${dateOnlyISO(date)} 23:59`;
  }

  function chatSuggestionItems() {
    if (role === 'teacher') {
      return [
        { text: '我教哪些课程？', icon: 'layers' },
        { text: '查一下 20230101 的课表和考试', icon: 'users' },
        { text: teacherPublishSuggestion(), icon: 'filePlus' },
        { text: '学生请假超过 7 天怎么审批？', icon: 'bookOpen' },
      ];
    }
    return [
      { text: '我明天有什么课？', icon: 'calendar' },
      { text: '最近有哪些考试？', icon: 'calendarCheck' },
      { text: '我还有哪些作业没交？', icon: 'clipboard' },
      { text: '图书馆借书能借多久？', icon: 'bookOpen' },
    ];
  }

  function chatWelcomeHTML() {
    const info = modeInfo();
    const suggestions = chatSuggestionItems().map((item) =>
      `<button type="button" class="suggestion" data-chat-suggestion="${esc(item.text)}"><span class="sug-icon">${icon(item.icon)}</span><span>${esc(item.text)}</span></button>`
    ).join('');
    const capabilities = role === 'teacher'
      ? ['课程名单', '学生查询', '发布作业', '发布考试', '校园知识库', '来源引用']
      : ['个人课表', '考试座位', '作业截止', '校园知识库', '来源引用'];
    return `<div class="chat-welcome">
      <div class="chat-welcome-icon">${icon('sparkles')}</div>
      <h2>${esc(greetingText())}，${esc(state.profile.name)}${role === 'teacher' ? '老师' : ''}</h2>
      <p>${role === 'teacher' ? '我可以查询授课课程与选课学生，帮你发布作业和考试，也能从校园知识库中查找校内资料。' : '我可以查询你的课表、考试和作业，也能从校园知识库中查找校规校纪与办事流程。每一次查询都会调用真实工具。'}</p>
      <div class="chat-welcome-mode" id="chatWelcomeMode">${icon('info')}${esc(info.welcome)}</div>
      <div class="chat-suggestions">${suggestions}</div>
      <div class="chat-capabilities">${capabilities.map((item) => `<span>${esc(item)}</span>`).join('')}</div>
    </div>`;
  }

  function modePillHTML() {
    const info = modeInfo();
    return `<span class="mode-pill ${info.cls}" id="chatModePill">${icon('sparkles')}${esc(info.label)}</span>`;
  }

  function chatShellHTML() {
    const isTeacher = role === 'teacher';
    return `<div class="chat-shell" id="chatShell">
      <aside class="chat-sidebar" aria-label="历史对话">
        <div class="chat-sidebar-head">
          <button type="button" class="chat-new-btn" id="newChatBtn">${icon('plus')}新建对话</button>
        </div>
        <div class="session-list" id="sessionList"></div>
        <div class="chat-sidebar-foot">对话仅自己可见。AI 回答仅供参考，请以教务系统和学校正式通知为准。</div>
      </aside>
      <section class="chat-main">
        <header class="chat-head">
          <button type="button" class="chat-mobile-toggle" id="chatSessionsToggle" aria-label="打开历史对话">${icon('menu')}</button>
          <div class="chat-head-icon">${icon(isTeacher ? 'cap' : 'sparkles')}</div>
          <div class="chat-head-info">
            <h2>${isTeacher ? 'AI 教学助手' : 'AI 学习助手'}${modePillHTML()}</h2>
            <p>${isTeacher ? '查询数据 · 发布通知 · 检索资料' : '查询个人数据 · 检索校园知识库'}</p>
          </div>
        </header>
        <div class="chat-messages" id="chatMessages"></div>
        <div class="chat-composer">
          <form class="composer-box" id="chatForm">
            <textarea id="chatInput" rows="1" maxlength="4000" placeholder="${isTeacher ? '例如：查一下 20230101 的课表和考试' : '例如：我明天有什么课？'}" aria-label="输入问题"></textarea>
            <button type="submit" class="send-btn" id="chatSendBtn" aria-label="发送消息" title="发送">${icon('send')}</button>
          </form>
          <div class="composer-hint">
            <span>Enter 发送 · Shift + Enter 换行</span>
            <span>AI 回复由智能助手生成，请以教务系统为准</span>
          </div>
        </div>
      </section>
    </div>`;
  }

  function sessionRowHTML(session) {
    const active = Number(session.id) === Number(state.chatSessionId);
    const count = Number(session.message_count || 0);
    return `<div class="session-row${active ? ' is-active' : ''}">
      <button type="button" class="session-main" data-session-open="${esc(session.id)}" title="${esc(session.title)}">
        <span class="session-title">${esc(session.title || '新对话')}</span>
        <span class="session-meta">${esc(formatSessionTime(session.updated_at))} · ${count} 条消息</span>
      </button>
      <button type="button" class="session-del" data-session-delete="${esc(session.id)}" aria-label="删除对话" title="删除对话">${icon('trash')}</button>
    </div>`;
  }

  function paintSessionList() {
    const listEl = document.getElementById('sessionList');
    if (!listEl) return;
    if (!state.chatSessions.length) {
      listEl.innerHTML = '<div class="empty-sessions">还没有历史对话<br>发送第一条消息后会自动保存</div>';
      return;
    }
    listEl.innerHTML = state.chatSessions.map(sessionRowHTML).join('');
  }

  async function refreshChatSessions() {
    try {
      const payload = await api('/api/chat/sessions');
      state.chatSessions = payload.sessions || [];
      if (state.chatSessionId != null) {
        const exists = state.chatSessions.some((item) => Number(item.id) === Number(state.chatSessionId));
        if (!exists) state.chatSessionId = null;
      }
      paintSessionList();
    } catch (error) {
      // 会话列表刷新失败不打断当前对话
    }
  }

  function traceHTML(trace) {
    if (!Array.isArray(trace) || !trace.length) return '';
    const items = trace.map((event) => {
      const ok = event.ok !== false;
      const label = TOOL_LABELS[event.tool] || event.tool || '工具调用';
      const ms = event.elapsed_ms != null ? `${event.elapsed_ms}ms` : '';
      return `<li class="trace-item">
        <span class="trace-dot${ok ? '' : ' is-fail'}"></span>
        <div class="trace-body">
          <div class="trace-line"><span class="trace-label">${esc(label)}</span><code class="trace-code">${esc(event.tool || '')}</code></div>
          ${event.summary ? `<span class="trace-summary">${esc(event.summary)}</span>` : ''}
        </div>
        <span class="trace-ms">${esc(ms)}</span>
      </li>`;
    }).join('');
    return `<details class="agent-trace">
      <summary>${icon('tool')}已调用 ${trace.length} 个工具<span class="chevron">${icon('chevronDown')}</span></summary>
      <ul class="trace-list">${items}</ul>
    </details>`;
  }

  function citationsHTML(citations) {
    if (!Array.isArray(citations) || !citations.length) return '';
    const chips = citations.map((item) => `<span class="citation-chip" title="${esc(item.source || item.title || '')}">${icon('bookOpen')}<span>${esc(item.title || '校园资料')}</span></span>`).join('');
    return `<div class="citations">${chips}</div>`;
  }

  function chatMessageHTML(message) {
    const isUser = message.role === 'user';
    const meta = message.meta || {};
    const time = formatClock(message.created_at);
    if (isUser) {
      return `<div class="msg-row user">
        <div class="msg-avatar">${icon('user')}</div>
        <div class="msg-block">
          <div class="msg-bubble">${esc(message.content)}</div>
          <div class="msg-foot"><span>${esc(time)}</span></div>
        </div>
      </div>`;
    }
    const modePill = meta.mode === 'llm'
      ? `<span class="mode-pill is-llm" title="由大模型生成">${icon('sparkles')}大模型</span>`
      : meta.mode === 'fallback'
        ? `<span class="mode-pill is-fallback" title="由本地规则引擎生成">${icon('bot')}规则引擎</span>`
        : '';
    const warning = meta.warning ? `<div class="msg-warning">${icon('alert')}<span>${esc(meta.warning)}</span></div>` : '';
    const latency = meta.latency_ms != null ? `<span>耗时 ${esc(formatLatency(meta.latency_ms))}</span>` : '';
    return `<div class="msg-row assistant">
      <div class="msg-avatar">${icon('bot')}</div>
      <div class="msg-block">
        <div class="msg-bubble">${renderMarkdown(message.content)}</div>
        ${warning}
        ${traceHTML(meta.trace)}
        ${citationsHTML(meta.citations)}
        <div class="msg-foot">${modePill}<span>${esc(time)}</span>${latency}</div>
      </div>
    </div>`;
  }

  function chatErrorHTML(message) {
    return `<div class="msg-row assistant">
      <div class="msg-avatar">${icon('bot')}</div>
      <div class="msg-block">
        <div class="msg-bubble"><p><strong>回复失败</strong></p><p>${esc(message)}</p><p>请稍后重试，或换一种问法。</p></div>
      </div>
    </div>`;
  }

  function scrollChatToBottom(smooth = false) {
    const box = document.getElementById('chatMessages');
    if (!box) return;
    window.requestAnimationFrame(() => {
      box.scrollTo({ top: box.scrollHeight, behavior: smooth ? 'smooth' : 'auto' });
    });
  }

  function autoResizeChatInput(input) {
    if (!input) return;
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, 150)}px`;
  }

  function paintMessages(messages) {
    const box = document.getElementById('chatMessages');
    if (!box) return;
    if (!messages || !messages.length) {
      box.innerHTML = chatWelcomeHTML();
    } else {
      box.innerHTML = messages.map(chatMessageHTML).join('');
      const traces = box.querySelectorAll('.agent-trace');
      if (traces.length) traces[traces.length - 1].open = true;
    }
    applyHealthUI();
    scrollChatToBottom(false);
  }

  function closeChatSessions() {
    const shell = document.getElementById('chatShell');
    if (shell) shell.classList.remove('show-sessions');
  }

  async function loadChatConversation(sessionId) {
    if (state.chatSending) {
      toast('请等待当前回复完成后再切换对话', 'info');
      return;
    }
    const id = Number(sessionId);
    if (!Number.isFinite(id)) return;
    const box = document.getElementById('chatMessages');
    if (!box) return;
    state.chatSessionId = id;
    paintSessionList();
    closeChatSessions();
    box.innerHTML = '<div class="loading-inline"><span class="spinner"></span>正在加载对话…</div>';
    try {
      const payload = await api(`/api/chat/sessions/${id}`);
      if (state.view !== 'chat' || Number(state.chatSessionId) !== id) return;
      paintMessages(payload.messages || []);
    } catch (error) {
      if (state.view !== 'chat' || Number(state.chatSessionId) !== id) return;
      if (error.status === 404) {
        state.chatSessionId = null;
        paintSessionList();
        paintMessages([]);
        toast('对话不存在或已被删除', 'error');
      } else {
        box.innerHTML = `<div class="panel-body">${alertBox('error', esc(escapeErrorMessage(error)))}</div>`;
      }
    }
  }

  async function sendChatMessage(text) {
    const clean = String(text || '').trim();
    if (!clean || state.chatSending || state.view !== 'chat') return;
    const box = document.getElementById('chatMessages');
    const input = document.getElementById('chatInput');
    const sendBtn = document.getElementById('chatSendBtn');
    if (!box || !input || !sendBtn) return;

    state.chatSending = true;
    input.value = '';
    input.disabled = true;
    sendBtn.disabled = true;
    autoResizeChatInput(input);

    const welcome = box.querySelector('.chat-welcome');
    if (welcome) welcome.remove();
    box.insertAdjacentHTML('beforeend', chatMessageHTML({ role: 'user', content: clean, created_at: new Date().toISOString(), meta: {} }));
    const typingId = `chatTyping-${Date.now()}`;
    box.insertAdjacentHTML('beforeend', `<div class="msg-row assistant typing-row" id="${typingId}">
      <div class="msg-avatar">${icon('bot')}</div>
      <div class="msg-block"><div class="msg-bubble"><span class="typing-dot"></span><span class="typing-dot"></span><span class="typing-dot"></span></div></div>
    </div>`);
    scrollChatToBottom(true);

    try {
      const body = { message: clean };
      if (state.chatSessionId != null) body.session_id = state.chatSessionId;
      const payload = await api('/api/chat', { method: 'POST', body });
      state.chatSessionId = payload.session_id;
      const typing = document.getElementById(typingId);
      if (typing) typing.remove();
      const currentBox = document.getElementById('chatMessages');
      if (currentBox) {
        currentBox.insertAdjacentHTML('beforeend', chatMessageHTML(payload.message));
        const traces = currentBox.querySelectorAll('.agent-trace');
        if (traces.length) traces[traces.length - 1].open = true;
        scrollChatToBottom(true);
      }
      await refreshChatSessions();
    } catch (error) {
      const typing = document.getElementById(typingId);
      if (typing) typing.remove();
      const currentBox = document.getElementById('chatMessages');
      if (currentBox) {
        currentBox.insertAdjacentHTML('beforeend', chatErrorHTML(escapeErrorMessage(error)));
        scrollChatToBottom(true);
      }
      toast(escapeErrorMessage(error), 'error');
    } finally {
      state.chatSending = false;
      const currentInput = document.getElementById('chatInput');
      const currentSend = document.getElementById('chatSendBtn');
      if (currentInput) {
        currentInput.disabled = false;
        currentInput.focus();
      }
      if (currentSend) currentSend.disabled = false;
    }
  }

  function bindChatEvents() {
    const shell = document.getElementById('chatShell');
    const form = document.getElementById('chatForm');
    const input = document.getElementById('chatInput');
    const messagesBox = document.getElementById('chatMessages');
    const sessionList = document.getElementById('sessionList');
    const newChatBtn = document.getElementById('newChatBtn');
    const sessionsToggle = document.getElementById('chatSessionsToggle');

    if (form && input && messagesBox) {
      form.addEventListener('submit', (event) => {
        event.preventDefault();
        sendChatMessage(input.value);
      });
      input.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
          event.preventDefault();
          form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event('submit', { cancelable: true }));
        }
      });
      input.addEventListener('input', () => autoResizeChatInput(input));
      messagesBox.addEventListener('click', (event) => {
        const suggestion = event.target.closest('[data-chat-suggestion]');
        if (suggestion) {
          if (state.chatSending) return;
          sendChatMessage(suggestion.dataset.chatSuggestion);
          return;
        }
        if (window.innerWidth <= 980) closeChatSessions();
      });
    }

    if (newChatBtn) {
      newChatBtn.addEventListener('click', () => {
        if (state.chatSending) {
          toast('请等待当前回复完成后再新建对话', 'info');
          return;
        }
        state.chatSessionId = null;
        paintSessionList();
        paintMessages([]);
        closeChatSessions();
        if (input) {
          input.value = '';
          autoResizeChatInput(input);
          input.focus();
        }
      });
    }

    if (sessionsToggle) {
      sessionsToggle.addEventListener('click', () => {
        if (shell) shell.classList.toggle('show-sessions');
      });
    }

    if (sessionList) {
      sessionList.addEventListener('click', async (event) => {
        if (state.chatSending) {
          toast('请等待当前回复完成后再操作对话', 'info');
          return;
        }
        const deleteBtn = event.target.closest('[data-session-delete]');
        if (deleteBtn) {
          event.stopPropagation();
          const id = Number(deleteBtn.dataset.sessionDelete);
          const session = state.chatSessions.find((item) => Number(item.id) === id);
          const title = session ? session.title : '这条对话';
          const ok = await confirmDialog('删除对话', `删除“${title}”后，这段对话中的全部消息将无法恢复。`, '删除');
          if (!ok) return;
          try {
            const payload = await api(`/api/chat/sessions/${id}`, { method: 'DELETE' });
            toast(payload.message || '对话已删除', 'success');
            if (Number(state.chatSessionId) === id) {
              state.chatSessionId = null;
              paintMessages([]);
            }
            await refreshChatSessions();
          } catch (error) {
            toast(escapeErrorMessage(error), 'error');
          }
          return;
        }
        const openBtn = event.target.closest('[data-session-open]');
        if (openBtn) {
          await loadChatConversation(openBtn.dataset.sessionOpen);
        }
      });
    }

    if (messagesBox && shell) {
      // 移动端点击会话列表外部时关闭覆盖层
      document.getElementById('chatForm')?.addEventListener('focusin', () => {
        if (window.innerWidth <= 980) closeChatSessions();
      });
    }
  }

  async function renderChat() {
    let sessionsPayload;
    let courses = [];
    try {
      if (role === 'teacher') {
        const [sessionsData, coursesData] = await Promise.all([
          api('/api/chat/sessions'),
          api('/api/teacher/courses').catch(() => ({ courses: [] })),
        ]);
        sessionsPayload = sessionsData;
        courses = coursesData.courses || [];
      } else {
        sessionsPayload = await api('/api/chat/sessions');
      }
    } catch (error) {
      throw error;
    }
    if (state.view !== 'chat') return;

    state.chatSessions = sessionsPayload.sessions || [];
    if (role === 'teacher') state.teacherCourses = courses;
    if (state.chatSessionId != null) {
      const exists = state.chatSessions.some((item) => Number(item.id) === Number(state.chatSessionId));
      if (!exists) state.chatSessionId = null;
    }

    viewEl.innerHTML = chatShellHTML();
    bindChatEvents();
    paintSessionList();

    if (state.chatSessionId != null) {
      const box = document.getElementById('chatMessages');
      if (box) box.innerHTML = '<div class="loading-inline"><span class="spinner"></span>正在加载对话…</div>';
      try {
        const payload = await api(`/api/chat/sessions/${state.chatSessionId}`);
        if (state.view !== 'chat') return;
        paintMessages(payload.messages || []);
      } catch (error) {
        if (state.view !== 'chat') return;
        state.chatSessionId = null;
        paintSessionList();
        paintMessages([]);
      }
    } else {
      paintMessages([]);
    }

    const input = document.getElementById('chatInput');
    const sendBtn = document.getElementById('chatSendBtn');
    if (input && sendBtn && state.chatSending) {
      input.disabled = true;
      sendBtn.disabled = true;
    }
    if (input && state.pendingPrompt) {
      input.value = state.pendingPrompt;
      state.pendingPrompt = null;
      autoResizeChatInput(input);
    }
    if (input && !state.chatSending) input.focus();
    applyHealthUI();
  }

  /* ------------------------------------------------------------------------
     Boot
     ------------------------------------------------------------------------ */
  renderSidebarIdentity();
  renderNav();
  bindShell();
  loadHealth();
  switchView('overview');
})();
