(() => {
  'use strict';

  const form = document.getElementById('loginForm');
  const usernameInput = document.getElementById('username');
  const passwordInput = document.getElementById('password');
  const roleTabs = Array.from(document.querySelectorAll('.role-tab'));
  const usernameLabel = document.getElementById('usernameLabel');
  const errorBox = document.getElementById('loginError');
  const submitBtn = document.getElementById('loginSubmit');
  const passwordToggle = document.getElementById('passwordToggle');
  const demoButtons = Array.from(document.querySelectorAll('.demo-account'));

  let activeRole = 'student';
  let submitting = false;

  function setRole(role, focus = false) {
    activeRole = role === 'teacher' ? 'teacher' : 'student';
    const roleSwitch = document.querySelector('.role-switch');
    if (roleSwitch) roleSwitch.dataset.role = activeRole;
    roleTabs.forEach((tab) => {
      const isActive = tab.dataset.role === activeRole;
      tab.classList.toggle('is-active', isActive);
      tab.setAttribute('aria-selected', String(isActive));
    });
    if (activeRole === 'teacher') {
      usernameLabel.textContent = '工号';
      usernameInput.placeholder = '请输入教师工号';
    } else {
      usernameLabel.textContent = '学号';
      usernameInput.placeholder = '请输入学号';
    }
    if (focus) usernameInput.focus();
  }

  function showError(message) {
    errorBox.textContent = message || '';
    errorBox.classList.toggle('is-visible', Boolean(message));
  }

  function setSubmitting(value) {
    submitting = value;
    submitBtn.disabled = value;
    submitBtn.classList.toggle('is-loading', value);
    submitBtn.querySelector('.btn-label').textContent = value ? '正在验证…' : '进入工作台';
  }

  roleTabs.forEach((tab) => {
    tab.addEventListener('click', () => setRole(tab.dataset.role));
  });

  demoButtons.forEach((button) => {
    button.addEventListener('click', () => {
      setRole(button.dataset.role);
      usernameInput.value = button.dataset.username;
      passwordInput.value = button.dataset.password;
      showError('');
      demoButtons.forEach((item) => item.classList.toggle('is-selected', item === button));
      submitBtn.focus();
    });
  });

  passwordToggle.addEventListener('click', () => {
    const showing = passwordInput.type === 'text';
    passwordInput.type = showing ? 'password' : 'text';
    passwordToggle.textContent = showing ? '显示' : '隐藏';
    passwordToggle.setAttribute('aria-label', showing ? '显示密码' : '隐藏密码');
    passwordInput.focus();
  });

  [usernameInput, passwordInput].forEach((input) => {
    input.addEventListener('input', () => showError(''));
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (submitting) return;
    const username = usernameInput.value.trim();
    const password = passwordInput.value;
    if (!username) {
      showError(activeRole === 'teacher' ? '请输入教师工号' : '请输入学号');
      usernameInput.focus();
      return;
    }
    if (!password) {
      showError('请输入密码');
      passwordInput.focus();
      return;
    }
    showError('');
    setSubmitting(true);
    try {
      const response = await fetch('/api/auth/login', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password, role: activeRole }),
      });
      let data = null;
      try { data = await response.json(); } catch (error) { data = null; }
      if (!response.ok) {
        let detail = data && data.detail;
        if (Array.isArray(detail)) detail = detail.map((item) => item.msg || '').join('；');
        throw new Error(detail || '登录失败，请稍后重试');
      }
      window.location.href = '/app';
    } catch (error) {
      showError(error.message || '网络异常，请检查服务是否已启动');
      setSubmitting(false);
      passwordInput.select();
    }
  });

  // 支持 /login?role=teacher
  const urlRole = new URLSearchParams(window.location.search).get('role');
  if (urlRole === 'teacher' || urlRole === 'student') {
    setRole(urlRole);
  } else {
    setRole('student');
  }
  usernameInput.focus();
})();
