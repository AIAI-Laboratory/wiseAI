(() => {
  const $ = (selector) => document.querySelector(selector);
  const $$ = (selector) => [...document.querySelectorAll(selector)];
  const views = ['runs', 'posts'];

  function route() {
    const requested = location.hash.slice(1);
    const view = views.includes(requested) ? requested : 'posts';
    if (requested !== view) window.history.replaceState(null, '', `#${view}`);
    $$('.view').forEach((section) => { section.hidden = section.dataset.view !== view; });
    $$('.nav-link').forEach((link) => {
      const active = link.dataset.route === view;
      link.classList.toggle('active', active);
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
  }

  window.addEventListener('hashchange', route);
  route();

  const sidebarToggle = $('#sidebar-toggle');
  sidebarToggle.addEventListener('click', () => {
    const expanded = sidebarToggle.getAttribute('aria-expanded') === 'true';
    $('.shell').classList.toggle('is-sidebar-collapsed', expanded);
    sidebarToggle.setAttribute('aria-expanded', String(!expanded));
    const label = expanded ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng';
    sidebarToggle.setAttribute('aria-label', label);
    sidebarToggle.title = label;
  });

  const root = document.documentElement;
  const systemTheme = window.matchMedia('(prefers-color-scheme: dark)');
  const themeInputs = $$('input[name="theme"]');
  const themeStatus = $('#theme-status');
  let themePreference = root.dataset.themePreference || 'auto';

  function applyTheme(preference) {
    if (!['auto', 'light', 'dark'].includes(preference)) return;
    themePreference = preference;
    root.dataset.themePreference = preference;
    let theme = preference;
    if (preference === 'auto') theme = systemTheme.matches ? 'dark' : 'light';
    root.dataset.theme = theme;
    $('#theme-color').content = getComputedStyle(root).getPropertyValue('--background').trim();
    themeInputs.forEach((input) => { input.checked = input.value === preference; });
  }

  function saveThemePreference(preference) {
    try {
      localStorage.setItem('wiseai-theme', preference);
      themeStatus.textContent = '';
    } catch {
      themeStatus.textContent = 'Không lưu được lựa chọn. Chế độ này chỉ có hiệu lực trong trang hiện tại.';
    }
  }

  themeInputs.forEach((input) => input.addEventListener('change', () => {
    if (!input.checked) return;
    applyTheme(input.value);
    saveThemePreference(input.value);
  }));
  systemTheme.addEventListener('change', () => {
    if (themePreference === 'auto') applyTheme('auto');
  });
  applyTheme(themePreference);

  async function checkHealth() {
    const button = $('#health-check');
    const label = $('.health-check-label');
    button.disabled = true;
    button.classList.remove('health-ok', 'health-bad');
    label.textContent = 'Đang kiểm tra…';
    try {
      const response = await fetch('/health');
      if (!response.ok) throw new Error('API không sẵn sàng.');
      label.textContent = 'API sẵn sàng';
      button.classList.add('health-ok');
    } catch {
      label.textContent = 'API lỗi';
      button.classList.add('health-bad');
    } finally {
      button.disabled = false;
    }
  }

  $('#health-check').addEventListener('click', checkHealth);
  checkHealth();
})();
