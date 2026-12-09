(() => {
  const $ = (selector) => document.querySelector(selector);
  const $$ = (selector) => [...document.querySelectorAll(selector)];
  const views = ['runs', 'posts'];

  function route() {
    const requested = location.hash.slice(1);
    const view = views.includes(requested) ? requested : 'posts';
    if (requested !== view) window.history.replaceState(null, '', `#${view}`);
    $$('.view').forEach((section) => { section.hidden = section.dataset.view !== view; });
    $('.shell').classList.toggle('studio-active', view === 'posts');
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

  const studioForm = $('#studio-form');
  if (studioForm) {
    const studioThread = $('#studio-thread');
    const studioStatus = $('#studio-status');
    const canvasContent = $('#studio-canvas-content');
    const submitButton = studioForm.querySelector('[type="submit"]');

    function addMessage(role, message) {
      const article = document.createElement('article');
      article.className = `chat-message ${role}-message`;
      const sender = document.createElement('span');
      sender.className = 'message-sender';
      sender.textContent = role === 'user' ? 'Bạn' : 'WiseAI';
      const paragraph = document.createElement('p');
      paragraph.textContent = message;
      article.append(sender, paragraph);
      studioThread.append(article);
      studioThread.scrollTop = studioThread.scrollHeight;
      return paragraph;
    }

    function makeElement(tag, className, text) {
      const element = document.createElement(tag);
      if (className) element.className = className;
      if (text !== undefined) element.textContent = text;
      return element;
    }

    function lines(name) {
      return String(new FormData(studioForm).get(name) || '')
        .split('\n')
        .map((entry) => entry.trim())
        .filter(Boolean);
    }

    function makeBrief() {
      const form = new FormData(studioForm);
      const platforms = String(form.get('platforms') || '')
        .split(',')
        .map((platform) => platform.trim())
        .filter(Boolean);
      const keyPoints = lines('key_points');
      const tone = String(form.get('tone') || '')
        .split(',')
        .map((entry) => entry.trim())
        .filter(Boolean);
      const claimsToAvoid = lines('claims_to_avoid');
      if (platforms.length > 10 || platforms.some((platform) => platform.length > 50)) {
        throw new Error('Nhập tối đa 10 nền tảng, mỗi tên không quá 50 ký tự.');
      }
      if (keyPoints.length > 20 || keyPoints.some((point) => point.length > 200)) {
        throw new Error('Nhập tối đa 20 ý chính, mỗi ý không quá 200 ký tự.');
      }
      if (tone.length > 10 || tone.some((entry) => entry.length > 200)) {
        throw new Error('Nhập tối đa 10 mô tả giọng điệu, mỗi mô tả không quá 200 ký tự.');
      }
      if (claimsToAvoid.length > 20 || claimsToAvoid.some((claim) => claim.length > 200)) {
        throw new Error('Nhập tối đa 20 điều cần tránh, mỗi ý không quá 200 ký tự.');
      }
      return {
        product_name: form.get('product_name'),
        objective: form.get('objective'),
        audience: form.get('audience'),
        platforms,
        post_type: form.get('post_type'),
        language: form.get('language'),
        tone,
        key_points: keyPoints,
        research_requested: form.has('research_requested'),
        claims_to_avoid: claimsToAvoid,
        call_to_action: form.get('call_to_action') || null,
      };
    }

    function appendImage(article, image, platform, runId) {
      if (image?.status === 'failed') {
        article.append(makeElement('p', 'canvas-warning', 'Không tạo được ảnh cho nền tảng này.'));
        return;
      }
      let imageUrl = null;
      if (image?.status === 'saved' && image.asset_id) {
        imageUrl = `/api/v1/content-runs/${encodeURIComponent(runId)}/assets/${encodeURIComponent(image.asset_id)}`;
      } else if (image?.status === 'provider_reference') {
        imageUrl = image.provider_url;
      }
      if (!imageUrl) return;
      const preview = makeElement('img', 'canvas-post-visual');
      preview.src = imageUrl;
      preview.alt = `Ảnh nháp cho ${platform}`;
      article.append(preview);
    }

    function renderPost(platformPlan, copy, image, runId) {
      const article = makeElement('article', 'canvas-post');
      article.append(
        makeElement('h3', '', platformPlan.platform),
        makeElement('p', 'muted', platformPlan.angle),
      );
      if (copy) {
        article.append(makeElement('h4', '', 'Nội dung'));
        article.append(makeElement('p', '', copy.caption));
        if (copy.call_to_action) article.append(makeElement('p', '', copy.call_to_action));
        if (copy.hashtags?.length) article.append(makeElement('p', 'muted', copy.hashtags.join(' ')));
      }
      appendImage(article, image, platformPlan.platform, runId);
      return article;
    }

    function renderCanvas(run) {
      canvasContent.replaceChildren();
      const plan = run.creative_plan;
      if (!plan || !Array.isArray(plan.platform_plans)) {
        throw new Error('Phản hồi không có kế hoạch bài đăng để hiển thị.');
      }
      const summary = makeElement('section', 'canvas-summary');
      summary.append(makeElement('h3', '', 'Ý tưởng chung'), makeElement('p', '', plan.summary));
      canvasContent.append(summary);
      const copies = new Map((run.generated_copy || []).map((copy) => [copy.platform, copy]));
      const images = new Map((run.generated_images || []).map((image) => [image.platform, image]));
      for (const platformPlan of plan.platform_plans) {
        canvasContent.append(renderPost(
          platformPlan,
          copies.get(platformPlan.platform),
          images.get(platformPlan.platform),
          run.run_id,
        ));
      }
      if (run.warnings?.length) {
        const warning = makeElement('div', 'canvas-warning');
        for (const message of run.warnings) warning.append(makeElement('p', '', message));
        canvasContent.append(warning);
      }
      canvasContent.append(makeElement(
        'p',
        'canvas-warning',
        'Hãy kiểm tra thông tin và hình ảnh trước khi đăng. WiseAI chưa xác minh độc lập nội dung được tạo.',
      ));
      if (run.run_id) {
        const runId = makeElement('p', 'canvas-run-id');
        runId.append(document.createTextNode('Mã bản nháp: '));
        runId.append(makeElement('code', '', run.run_id));
        canvasContent.append(runId);
      }
    }

    studioForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!studioForm.reportValidity()) return;
      let brief;
      try {
        brief = makeBrief();
      } catch (error) {
        addMessage('assistant', error.message);
        return;
      }
      const userMessage = `${brief.product_name}: ${brief.objective} (${brief.platforms.join(', ')})`;
      addMessage('user', userMessage);
      const progressMessage = addMessage('assistant', 'Đang tạo bản nháp. Việc này có thể mất một lúc.');
      studioStatus.textContent = 'Đang xử lý';
      submitButton.disabled = true;
      submitButton.textContent = 'Đang tạo bản nháp';
      canvasContent.setAttribute('aria-busy', 'true');
      canvasContent.replaceChildren(makeElement('div', 'canvas-empty', 'Đang chuẩn bị nội dung và hình ảnh.'));
      try {
        const body = new FormData();
        body.set('brief', JSON.stringify(brief));
        const response = await fetch('/api/v1/content-studio', { method: 'POST', body });
        const run = await response.json().catch(() => ({}));
        if (!response.ok) {
          const detail = Array.isArray(run.detail)
            ? run.detail.map((entry) => entry.msg).join(' ')
            : run.detail;
          throw new Error(detail || 'Không tạo được bản nháp. Kiểm tra cấu hình API rồi thử lại.');
        }
        renderCanvas(run);
        const partial = run.status === 'partially_completed';
        const completion = partial
          ? 'Bản nháp đã có, nhưng một số ảnh chưa tạo được. Xem chi tiết trên canvas.'
          : 'Đã tạo xong bản nháp. Hãy kiểm tra nội dung và ảnh trên canvas.';
        progressMessage.textContent = completion;
        studioStatus.textContent = partial ? 'Hoàn tất một phần' : 'Đã tạo bản nháp';
      } catch (error) {
        const message = error instanceof Error ? error.message : 'Không tạo được bản nháp.';
        progressMessage.textContent = message;
        studioStatus.textContent = 'Không tạo được bản nháp';
        canvasContent.replaceChildren(makeElement('p', 'canvas-warning canvas-error', message));
      } finally {
        canvasContent.removeAttribute('aria-busy');
        submitButton.disabled = false;
        submitButton.textContent = 'Tạo bản nháp';
      }
    });
  }
})();
