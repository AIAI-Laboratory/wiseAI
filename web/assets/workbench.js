class ApiClient {
  constructor(fetchImpl = globalThis.fetch.bind(globalThis)) {
    this.fetch = fetchImpl;
  }

  async request(path, options = {}) {
    let response;
    try {
      response = await this.fetch(path, options);
    } catch {
      throw new Error('Không kết nối được API. Kiểm tra API đang chạy trên địa chỉ hiện tại rồi thử tra cứu lại thủ công.');
    }
    const text = await response.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; }
    catch { data = {detail: text || 'Phản hồi không phải JSON.'}; }
    if (!response.ok) {
      let detail = 'Yêu cầu không thành công.';
      if (typeof data.detail === 'string') detail = data.detail;
      else if (Array.isArray(data.detail)) {
        detail = data.detail.map((item) => `${(item.loc || []).join('.')}: ${item.msg}`).join('; ');
      }
      const runId = response.headers.get('X-Content-Run-ID');
      throw new Error(`HTTP ${response.status}: ${detail}${runId ? ` (run ID: ${runId})` : ''}`);
    }
    return data;
  }
}

class RunHistory {
  constructor(key = 'wiseai-run-ids') {
    this.key = key;
    try { this.storage = window.localStorage; }
    catch { this.storage = null; }
  }

  list() {
    try {
      const ids = JSON.parse(this.storage?.getItem(this.key) || '[]');
      return Array.isArray(ids) ? ids.filter((id) => typeof id === 'string') : [];
    } catch { return []; }
  }

  add(id) {
    if (!id) return true;
    try {
      const ids = this.list().filter((savedId) => savedId !== id);
      this.storage.setItem(this.key, JSON.stringify([id, ...ids].slice(0, 50)));
      return true;
    } catch { return false; }
  }

  clear() {
    try { this.storage?.removeItem(this.key); return true; }
    catch { return false; }
  }
}

class CostConfirmationDialog {
  constructor(dialog) {
    this.dialog = dialog;
    this.button = dialog.querySelector('#confirm-action');
  }

  async run(title, payload, description, action) {
    if (!await this.confirm(title, payload, description)) return;
    await action();
  }

  confirm(title, payload, description) {
    if (this.dialog.open) return Promise.resolve(false);
    this.dialog.querySelector('#dialog-title').textContent = title;
    this.dialog.querySelector('#dialog-description').textContent = description;
    this.dialog.querySelector('#dialog-preview').textContent = typeof payload === 'string'
      ? payload
      : JSON.stringify(payload, null, 2);

    return new Promise((resolve) => {
      const onConfirm = (event) => {
        event.preventDefault();
        this.dialog.close('confirm');
      };
      const onClose = () => {
        this.button.removeEventListener('click', onConfirm);
        resolve(this.dialog.returnValue === 'confirm');
      };
      this.button.addEventListener('click', onConfirm);
      this.dialog.addEventListener('close', onClose, {once: true});
      this.dialog.showModal();
    });
  }
}

class WorkbenchApp {
  constructor({apiClient = new ApiClient(), history = new RunHistory()} = {}) {
    this.apiClient = apiClient;
    this.history = history;
    this.confirmation = new CostConfirmationDialog(document.querySelector('#cost-dialog'));
    this.mode = 'qa';
    this.busy = false;
    this.mount();
  }

  async withBusy(button, action) {
    if (this.busy) return;
    this.busy = true;
    const oldText = button.textContent;
    button.disabled = true;
    button.textContent = 'Đang xử lý…';
    try { await action(); }
    finally {
      this.busy = false;
      button.disabled = false;
      button.textContent = oldText;
    }
  }

  mount() {
    'use strict';
    const $ = (selector, root = document) => root.querySelector(selector);
    const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
    const api = '/api/v1';
    const safe = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const split = (value) => value.split(/[\n,]/).map((part) => part.trim()).filter(Boolean);
    const request = (path, options = {}) => this.apiClient.request(path, options);
    const history = this.history;
    const confirmCall = (title, payload, description, action) => {
      if (this.busy) return;
      return this.confirmation.run(title, payload, description, () =>
        this.withBusy($('#confirm-action'), action));
    };

  function renderMarkup(element, markup) {
    const doc = new DOMParser().parseFromString(markup, 'text/html');
    doc.querySelectorAll('script,style,iframe,object,embed,form').forEach((node) => node.remove());
    doc.querySelectorAll('*').forEach((node) => {
      [...node.attributes].forEach((attr) => {
        if (attr.name.toLowerCase().startsWith('on')) node.removeAttribute(attr.name);
        if (['href','src'].includes(attr.name.toLowerCase()) && !safeImageUrl(attr.value) && !/^data:image\/(png|jpeg|webp);base64,/i.test(attr.value)) node.removeAttribute(attr.name);
      });
    });
    element.replaceChildren(...doc.body.childNodes);
  }
  function route() {
    const key = location.hash.slice(1) || 'qa';
    const view = ['qa','images','content','runs'].includes(key) ? key : 'qa';
    $$('.view').forEach((el) => { el.hidden = el.dataset.view !== view; });
    $$('.nav-link').forEach((el) => {
      const active = el.dataset.route === view;
      el.classList.toggle('active', active);
      if (active) el.setAttribute('aria-current', 'page');
      else el.removeAttribute('aria-current');
    });
  }
  window.addEventListener('hashchange', route); route();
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
  function setStatus(target, text, kind = '') {
    const el = typeof target === 'string' ? $(target) : target;
    el.textContent = text; el.className = `notice${kind ? ` ${kind}` : ''}`;
  }
  async function checkHealth(button) {
    const label = button.querySelector('.health-check-label');
    button.disabled = true; button.classList.remove('health-ok', 'health-bad'); label.textContent = 'Đang kiểm tra…';
    try { await request('/health'); label.textContent = 'API sẵn sàng'; button.classList.add('health-ok'); }
    catch { label.textContent = 'API lỗi'; button.classList.add('health-bad'); }
    finally { button.disabled = false; }
  }
  const healthCheck = $('#health-check');
  healthCheck.addEventListener('click', () => checkHealth(healthCheck));
  checkHealth(healthCheck);
  $$('.tab').forEach((tab) => tab.addEventListener('click', () => {
    this.mode = tab.dataset.mode;
    $$('.tab').forEach((el) => { const selected = el === tab; el.classList.toggle('active', selected); el.setAttribute('aria-pressed', String(selected)); });
    $('#query-label').textContent = this.mode === 'qa' ? 'Câu hỏi' : 'Truy vấn';
    $('#query-input').maxLength = this.mode === 'qa' ? 20000 : 1000;
    $('#query-input').placeholder = this.mode === 'qa' ? 'Nhập câu hỏi...' : 'Nhập chủ đề cần tìm...';
    $('#max-label').hidden = $('#max-results').hidden = this.mode === 'qa';
    $('#query-submit').textContent = this.mode === 'qa' ? 'Xem trước & Xác nhận gửi' : 'Xem trước & Xác nhận truy vấn';
  }));
  $('#query-form').addEventListener('submit', (event) => {
    event.preventDefault(); const query = $('#query-input').value.trim(); if (!query) return;
    const requestMode = this.mode;
    const payload = requestMode === 'qa' ? {question:query} : {query, max_results:Number($('#max-results').value)};
    const path = requestMode === 'qa' ? '/qa' : `/${requestMode}`;
    let callLabel = 'Tìm kiếm web và tổng hợp bằng mô hình';
    if (requestMode === 'qa') callLabel = 'Gửi câu hỏi tới mô hình';
    else if (requestMode === 'search') callLabel = 'Tìm kiếm web';
    setStatus('#query-status', 'Đang chờ xác nhận. Provider chưa được gọi.');
    confirmCall(callLabel, payload, 'Thao tác này gọi provider. Có thể phát sinh phí; chi phí không được ước tính hoặc giới hạn ở đây.', async () => {
      setStatus('#query-status', `${callLabel} đang chạy…`);
      try { const data = await request(api + path, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}); renderQuery(data, requestMode); setStatus('#query-status', 'Yêu cầu hoàn tất.', 'success'); }
      catch (error) { setStatus('#query-status', error.message, 'error'); }
    });
  });
  function renderQuery(data, requestMode) {
    const root = $('#query-result');
    if (requestMode === 'qa') renderMarkup(root, `<article class="result-card"><h2>Trả lời</h2><div class="pre-wrap">${safe(data.answer || 'API không trả về câu trả lời.')}</div></article>`);
    else if (requestMode === 'search') renderMarkup(root, `<article class="result-card"><h2>Kết quả tìm kiếm (${(data.results || []).length})</h2>${(data.results || []).length ? data.results.map(sourceHtml).join('') : emptyHtml('Không có kết quả phù hợp','Thử truy vấn khác. API không trả về nguồn sử dụng được.')}</article>`);
    else renderMarkup(root, `<article class="result-card"><h2>Tổng hợp</h2><div class="pre-wrap">${safe(data.answer || 'API không trả về nội dung tổng hợp.')}</div><h3>Nguồn (${(data.sources || []).length})</h3>${(data.sources || []).length ? data.sources.map(sourceHtml).join('') : '<p>Không có nguồn được trả về.</p>'}</article>`);
  }
  function sourceHtml(source) {
    const url = safe(source.url); const title = safe(source.title || source.url || 'Nguồn');
    return `<div class="source-item"><a href="${url}" target="_blank" rel="noopener noreferrer">${title}</a><p class="pre-wrap">${safe(source.content)}</p></div>`;
  }
  function emptyHtml(title, text) { return `<div class="empty-state"><strong>${safe(title)}</strong><p>${safe(text)}</p></div>`; }
  $('#image-form').addEventListener('submit', (event) => {
    event.preventDefault(); const prompt = $('#image-prompt').value.trim(); if (!prompt) return;
    const payload = {prompt}; setStatus('#image-status', 'Đang chờ xác nhận.');
    confirmCall('Gọi provider tạo hình ảnh', payload, 'Yêu cầu gửi prompt tới provider tạo ảnh; có thể phát sinh phí. Không có ước tính hoặc mức trần chi phí.', async () => {
      setStatus('#image-status', 'Đang tạo ảnh…');
      try { const data = await request(`${api}/images`, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}); renderImage(data); setStatus('#image-status', 'Đã nhận phản hồi từ API.', 'success'); }
      catch (error) { setStatus('#image-status', error.message, 'error'); }
    });
  });
  function renderImage(data) {
    const root = $('#image-result'); let image = '';
    if (data.image_base64) { const mime = base64Mime(data.image_base64); image = mime ? `<img class="generated-img" alt="Hình ảnh được provider tạo" src="data:${mime};base64,${safe(data.image_base64)}">` : '<p>Ảnh base64 không có định dạng JPEG, PNG hoặc WebP hợp lệ để hiển thị.</p>'; }
    else if (data.image_url && safeImageUrl(data.image_url)) image = `<img class="generated-img" alt="Hình ảnh được provider tạo" src="${safe(data.image_url)}">`;
    else if (data.image_url) image = `<p>URL ảnh không được hiển thị vì không phải HTTPS an toàn.</p>`;
    else image = '<p>Provider không trả về dữ liệu ảnh hoặc URL ảnh.</p>';
    renderMarkup(root, `<article class="result-card"><h2>Kết quả tạo ảnh</h2>${image}${data.image_url && safeImageUrl(data.image_url) ? `<p><a href="${safe(data.image_url)}" target="_blank" rel="noopener noreferrer">Mở URL provider</a></p>` : ''}<h3>Prompt đã chỉnh sửa</h3><p class="pre-wrap">${safe(data.revised_prompt || 'Provider không trả về prompt đã chỉnh sửa.')}</p></article>`);
  }
  function base64Mime(value) {
    try {
      const bytes = atob(value.slice(0, 32));
      if ([137,80,78,71,13,10,26,10].every((byte, index) => bytes.charCodeAt(index) === byte)) return 'image/png';
      if ([255,216,255].every((byte, index) => bytes.charCodeAt(index) === byte)) return 'image/jpeg';
      if (bytes.length >= 12 && bytes.startsWith('RIFF') && bytes.slice(8,12) === 'WEBP') return 'image/webp';
    } catch {
      return '';
    }
    return '';
  }
  function safeImageUrl(value) { try { const u = new URL(value, location.href); return u.protocol === 'https:' || (u.origin === location.origin && u.pathname.startsWith('/api/v1/content-runs/')); } catch { return false; } }
  $('#brief-form').addEventListener('submit', (event) => {
    event.preventDefault(); if (!event.currentTarget.reportValidity()) return;
    const files = [...$('#upload-images').files];
    if (files.length > 5) { setStatus('#content-status', 'Chỉ được tải lên tối đa 5 ảnh.', 'error'); return; }
    const sourceUrls = $('#source-urls').value.split(/\r?\n/).map((url) => url.trim()).filter(Boolean);
    const brief = {
      product_name:$('#product-name').value.trim(), objective:$('#objective').value.trim(),
      platforms:split($('#platforms').value), post_type:$('#post-type').value.trim(),
      audience:$('#audience').value.trim(), language:$('#language').value.trim(),
      market:$('#market').value.trim(), tone:split($('#tone').value),
      key_points:split($('#key-points').value), claims_to_avoid:split($('#claims').value),
      call_to_action:$('#call-to-action').value.trim(), source_urls:sourceUrls,
      asset_ids:split($('#asset-ids').value)
    };
    const limits = {platforms:10, tone:10, key_points:20, claims_to_avoid:20, source_urls:10, asset_ids:20};
    for (const [field, limit] of Object.entries(limits)) {
      if (brief[field].length > limit) { setStatus('#content-status', `${field} vượt quá giới hạn ${limit} mục.`, 'error'); return; }
    }
    if ([...brief.platforms, ...brief.tone, ...brief.key_points, ...brief.claims_to_avoid, ...brief.asset_ids].some((entry) => entry.length > 200)) {
      setStatus('#content-status', 'Mỗi mục trong danh sách phải dài tối đa 200 ký tự.', 'error'); return;
    }
    if (brief.source_urls.some((url) => { try { const parsed = new URL(url); return !['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password; } catch { return true; } })) {
      setStatus('#content-status', 'Mỗi URL nguồn phải là HTTP(S) hợp lệ và không chứa thông tin đăng nhập.', 'error'); return;
    }
    if (!brief.platforms.length) { setStatus('#content-status', 'Nhập ít nhất một nền tảng.', 'error'); return; }
    if (files.some((file) => file.size > 10 * 1024 * 1024 || !['image/jpeg','image/png','image/webp'].includes(file.type))) {
      setStatus('#content-status', 'Mỗi ảnh phải là JPEG, PNG hoặc WebP và không vượt quá 10 MB.', 'error'); return;
    }
    const preview = {brief, images:files.map((f) => ({name:f.name,type:f.type,size_bytes:f.size}))};
    confirmCall('Tạo lượt chạy và tìm nguồn', preview, 'Giai đoạn 1 gọi tìm kiếm web theo brief. Ảnh tải lên được lưu làm tham khảo, không gửi tới image provider. Provider có thể tính phí.', async () => {
      setStatus('#content-status', 'Đang tạo lượt chạy và tìm nguồn…');
      const body = new FormData(); body.append('brief', JSON.stringify(brief)); files.forEach((file) => body.append('images', file));
      try { const run = await request(`${api}/content-runs`, {method:'POST',body}); saveRun(run.run_id); renderRun(run, '#run-detail'); setStatus('#content-status', `Đã tạo run ${run.run_id}.`, 'success'); }
      catch (error) { setStatus('#content-status', error.message, 'error'); }
    });
  });
  function runPath(id) { return `${api}/content-runs/${encodeURIComponent(id)}`; }
  function saveRun(id) {
    if (!id) return;
    if (history.add(id)) renderSavedRuns();
    else setStatus('#content-status', 'Run đã tạo nhưng trình duyệt không cho phép lưu ID vào localStorage.', 'error');
  }
  function renderRun(run, target) {
    const root = $(target); if (!run || !run.run_id) { renderMarkup(root, emptyHtml('Không có dữ liệu lượt chạy','Phản hồi không có run ID.')); return; }
    const phase = Number(run.phase || 0); const plan = run.creative_plan; const plans = plan?.platform_plans || plan?.platforms || [];
    const canPhase2 = phase === 1 && run.status === 'needs_review'; const canPhase3 = phase === 2 && run.status === 'needs_review';
    renderMarkup(root, `<article class="result-card"><div class="section-head"><h2>Run <code>${safe(run.run_id)}</code></h2><span class="tag ${run.status === 'completed' ? 'good' : 'warning'}">${safe(run.status || 'trạng thái không rõ')}</span></div><div class="meta-grid"><div class="meta"><strong>Giai đoạn</strong><span>${safe(run.phase ?? 'Chưa có')}</span></div><div class="meta"><strong>Trạng thái</strong><span>${safe(run.status ?? 'Chưa có')}</span></div><div class="meta"><strong>Mã lỗi</strong><span>${safe(run.error_code || 'Không có')}</span></div></div>${run.phase_statuses ? `<h3>Trạng thái giai đoạn</h3><pre class="preview-box">${safe(JSON.stringify(run.phase_statuses,null,2))}</pre>` : ''}${warningsHtml(run.warnings)}${briefHtml(run.brief)}${sourcesBlock(run.sources)}${factsBlock(run.facts)}${assetsBlock(run)}${planHtml(plan)}${copyHtml(run.generated_copy)}${imagesHtml(run)}${canPhase2 ? `<div class="button-row"><button class="button primary" id="phase2-action">Duyệt giai đoạn 1 & gọi mô hình lập kế hoạch</button></div><p class="hint">Sẽ gửi lời gọi text provider sau khi bạn xác nhận; có thể phát sinh phí.</p>` : ''}${canPhase3 ? `<div class="phase3-controls"><h3>Chọn ảnh cần tạo (1 đến 3)</h3><div id="platform-options">${plans.map((entry) => { const name = typeof entry === 'string' ? entry : entry.platform; return `<label class="check-option"><input type="checkbox" value="${safe(name)}"> ${safe(name)}</label>`; }).join('')}</div><button class="button primary" id="phase3-action" type="button">Duyệt kế hoạch & xác nhận tạo nội dung</button><p class="hint">Gọi mô hình văn bản và ảnh đã chọn; có thể phát sinh phí cho mỗi provider.</p></div>` : ''}</article>`);
    $('#phase2-action', root)?.addEventListener('click', () => confirmCall('Duyệt giai đoạn 1 và gọi mô hình văn bản', {approve_phase_1:true,authorize_text_model:true}, 'Gọi text model để tạo kế hoạch sáng tạo. Thao tác có thể phát sinh phí; xác nhận chỉ ghi nhận ý định, không xác thực danh tính.', async () => transition(run.run_id, '/phase-2', {approve_phase_1:true,authorize_text_model:true}, target)));
    $('#phase3-action', root)?.addEventListener('click', () => {
      const chosen = $$('input[type=checkbox]:checked', $('#platform-options',root)).map((el) => el.value);
      if (chosen.length < 1 || chosen.length > 3) { setStatus(root.closest('[data-view="content"]') ? '#content-status' : '#lookup-status', 'Chọn từ 1 đến 3 nền tảng trong kế hoạch.', 'error'); return; }
      const payload = {approve_plan:true,authorize_provider_calls:true,image_platforms:chosen};
      confirmCall('Duyệt kế hoạch và gọi provider', payload, 'Gọi text model để tạo copy và image provider cho các nền tảng đã chọn. Có thể phát sinh phí cho từng provider; không có giới hạn chi phí được đảm bảo.', async () => transition(run.run_id, '/phase-3', payload, target));
    });
  }
  async function transition(id, endpoint, payload, target) {
    const statusTarget = target === '#run-detail' ? '#content-status' : '#lookup-status'; setStatus(statusTarget, 'Provider đang xử lý giai đoạn…');
    try { const data = await request(`${runPath(id)}${endpoint}`, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}); renderRun(data,target); setStatus(statusTarget, `Giai đoạn đã hoàn tất: ${data.status || 'đã cập nhật'}.`, 'success'); saveRun(id); }
    catch (error) { setStatus(statusTarget, error.message, 'error'); }
  }
  function warningsHtml(items) { return items?.length ? `<h3>Cảnh báo và điểm cần rà soát</h3><ul class="warning-list">${items.map((x) => `<li>${safe(typeof x === 'string' ? x : JSON.stringify(x))}</li>`).join('')}</ul>` : ''; }
  function briefHtml(brief) { if (!brief) return ''; return `<h3>Brief đã lưu</h3><div class="meta-grid">${Object.entries(brief).map(([key,val]) => `<div class="meta"><strong>${safe(key)}</strong><span>${safe(Array.isArray(val) ? val.join(', ') : val || 'Không có')}</span></div>`).join('')}</div>`; }
  function sourcesBlock(items) { return `<h3>Nguồn (${items?.length || 0})</h3>${items?.length ? items.map(sourceHtml).join('') : '<p>Không có nguồn trong phản hồi. Trích đoạn nguồn chưa được xác minh thành facts.</p>'}`; }
  function factsBlock(items) { return `<h3>Facts (${items?.length || 0})</h3>${items?.length ? `<pre class="preview-box">${safe(JSON.stringify(items,null,2))}</pre>` : '<p>Chưa có facts đã xác minh.</p>'}`; }
  function assetsBlock(run) {
    const items = run.assets || []; if (!items.length) return '<h3>Tài nguyên (0)</h3><p>Không có tài nguyên được lưu.</p>';
    return `<h3>Tài nguyên (${items.length})</h3>${items.map((asset) => `<div class="asset-item"><strong>${safe(asset.asset_id || asset.id || 'Tài nguyên')}</strong> · ${safe(asset.origin || asset.media_type || '')} ${asset.asset_id ? `<p><a href="${safe(runPath(run.run_id)+'/assets/'+encodeURIComponent(asset.asset_id))}" target="_blank" rel="noopener noreferrer">Mở hoặc tải tài nguyên</a></p>` : ''}</div>`).join('')}`;
  }
  function planHtml(plan) { if (!plan) return '<h3>Kế hoạch sáng tạo</h3><p>Chưa có kế hoạch.</p>'; const items = plan.platform_plans || plan.platforms || []; return `<h3>Kế hoạch sáng tạo</h3>${plan.summary ? `<p class="pre-wrap">${safe(plan.summary)}</p>` : ''}${items.map((entry) => `<div class="plan-item"><strong>${safe(entry.platform || entry.name || 'Nền tảng')}</strong>${Object.entries(entry).filter(([key]) => key !== 'platform').map(([key,val]) => `<p><b>${safe(key)}:</b> <span class="pre-wrap">${safe(typeof val === 'string' ? val : JSON.stringify(val))}</span></p>`).join('')}</div>`).join('')}${plan.unresolved_risks?.length ? `<h3>Risks chưa giải quyết</h3><ul class="warning-list">${plan.unresolved_risks.map((x) => `<li>${safe(x)}</li>`).join('')}</ul>` : ''}`; }
  function copyHtml(data) { if (!data) return '<h3>Copy đã tạo</h3><p>Chưa có copy.</p>'; const items = Array.isArray(data) ? data : data.platform_copies || data.platform_copy || data.items || data.platforms || []; return `<h3>Copy đã tạo</h3>${items.length ? items.map((x) => `<div class="copy-item"><strong>${safe(x.platform || 'Nội dung')}</strong><p class="pre-wrap">${safe(x.caption || x.copy || x.text || JSON.stringify(x))}</p>${x.call_to_action ? `<p><b>Kêu gọi hành động:</b> ${safe(x.call_to_action)}</p>` : ''}${x.hashtags?.length ? `<p>${x.hashtags.map((tag) => `<span class="tag">${safe(tag)}</span>`).join('')}</p>` : ''}</div>`).join('') : `<pre class="preview-box">${safe(JSON.stringify(data,null,2))}</pre>`}`; }
  function imagesHtml(run) { const items = run.generated_images || []; if (!items.length) return '<h3>Ảnh đã tạo (0)</h3><p>Chưa có ảnh được tạo.</p>'; return `<h3>Ảnh đã tạo (${items.length})</h3>${items.map((img) => `<div class="asset-item"><strong>${safe(img.platform || 'Ảnh')}</strong> · ${safe(img.status || 'trạng thái không rõ')}${img.asset_id ? `<p><a href="${safe(runPath(run.run_id)+'/assets/'+encodeURIComponent(img.asset_id))}" target="_blank" rel="noopener noreferrer">Mở ảnh đã lưu</a></p>` : ''}${img.provider_url && safeImageUrl(img.provider_url) ? `<p><a href="${safe(img.provider_url)}" target="_blank" rel="noopener noreferrer">Mở URL provider</a></p>` : ''}${img.error_code ? `<p>${safe(img.error_code)}</p>` : ''}</div>`).join('')}`; }
  $('#lookup-form').addEventListener('submit', async (event) => {
    event.preventDefault(); const id = $('#lookup-id').value.trim(); if (!id) return; const button = $('button[type=submit]',event.currentTarget); const original = button.textContent; button.disabled = true; button.textContent = 'Đang tra cứu…'; setStatus('#lookup-status','Đang đọc run từ API…');
    try { const data = await request(runPath(id)); renderRun(data,'#lookup-result'); saveRun(data.run_id); setStatus('#lookup-status','Đã đọc dữ liệu. GET không gọi provider.','success'); }
    catch (error) { setStatus('#lookup-status',error.message,'error'); renderMarkup($('#lookup-result'), emptyHtml('Không tra cứu được run', 'Kiểm tra run ID và API. Không có dữ liệu giả được hiển thị.')); }
    finally { button.disabled = false; button.textContent = original; }
  });
  function renderSavedRuns() {
    const ids = history.list();
    const ul = $('#saved-runs');
    renderMarkup(ul, ids.length
      ? ids.map((id) => `<li><code>${safe(id)}</code><button class="button small" type="button" data-id="${safe(id)}">Tra cứu</button></li>`).join('')
      : '<li class="empty-inline">Chưa lưu run ID nào trên trình duyệt.</li>');
    $$('button[data-id]', ul).forEach((button) => button.addEventListener('click', () => {
      $('#lookup-id').value = button.dataset.id;
      $('#lookup-form').requestSubmit();
    }));
  }
  $('#clear-history').addEventListener('click', () => {
    history.clear();
    renderSavedRuns();
  });
  renderSavedRuns();
  }
}

new WorkbenchApp();
