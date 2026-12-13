import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ActionIcon,
  Alert,
  AppShell,
  Badge,
  Button,
  FileInput,
  MantineProvider,
  Select,
  Text,
  Textarea,
  TextInput,
  createTheme,
} from "@mantine/core";
import { useForm } from "@mantine/form";
import "@mantine/core/styles.css";
import "./app.css";

const TARGET_AUDIENCE =
  "Người dưới 50 tuổi, thường dùng mạng xã hội, với nghề nghiệp, lối sống và sở thích đa dạng. Họ dễ tiếp nhận nội dung ngắn gọn, ngôn ngữ gần gũi, hình ảnh rõ ràng và thông tin hữu ích.";

const theme = createTheme({
  primaryColor: "blue",
  defaultRadius: "md",
  fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
  headings: {
    fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
  },
});

function Icon({ name, size = 18 }) {
  const paths = {
    document: <><rect x="5" y="3" width="14" height="18" rx="2" /><path d="M8 8h8M8 12h8M8 16h5" /></>,
    upload: <><path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5" /><path d="M5 15v4a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-4" /></>,
    panel: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16" /></>,
    arrow: <><path d="M4 12h15m-6-6 6 6-6 6" /></>,
    close: <><path d="m6 6 12 12M18 6 6 18" /></>,
    sparkle: <><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z" /><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z" /></>,
  };
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {paths[name]}
    </svg>
  );
}

function fileError(files) {
  const accepted = /\.(txt|md|png|jpe?g)$/i;
  const unsupported = files.find((file) => !accepted.test(file.name));
  if (unsupported) return `${unsupported.name} không thuộc định dạng được hỗ trợ.`;
  if (files.length > 10) return "Có thể chọn tối đa 10 tệp.";
  if (files.some((file) => file.size > 10 * 1024 * 1024)) {
    return "Mỗi tệp không được vượt quá 10 MiB.";
  }
  if (files.reduce((total, file) => total + file.size, 0) > 25 * 1024 * 1024) {
    return "Tổng dung lượng tệp vượt quá 25 MiB.";
  }
  return null;
}

function boundedImageText(value, limit) {
  const text = typeof value === "string" ? value.trim() : "";
  if (text.length <= limit) return text;
  const marker = " (đã rút gọn)";
  return `${text.slice(0, limit - marker.length).trimEnd()}${marker}`;
}

function imageListText(items, limit, maxItems = 3) {
  return (Array.isArray(items) ? items : [])
    .slice(0, maxItems)
    .map((item) => boundedImageText(typeof item === "string" ? item : item?.text, limit))
    .filter(Boolean)
    .join("\n");
}

function buildPostImagePrompt(values, normalizedInput, approvedPlan, approvedDraft) {
  const objective = values.objective.trim();
  if (!objective) throw new Error("Nhập mục tiêu bài đăng trước khi tạo ảnh.");

  const sections = [];
  const addSection = (label, value, limit) => {
    const text = boundedImageText(value, limit);
    if (text) sections.push(`${label}: ${text}`);
  };

  addSection("Mục tiêu bài đăng", objective, 180);
  addSection("Sản phẩm hoặc thương hiệu", values.product, 150);
  addSection(
    "Đối tượng",
    normalizedInput?.audience || (values.audience === TARGET_AUDIENCE ? null : values.audience),
    150,
  );
  addSection("Nền tảng", values.platform, 80);
  addSection("Ngôn ngữ", values.language, 80);
  addSection("Ghi chú của người dùng", values.notes, 220);

  if (normalizedInput) {
    if (!values.product.trim()) addSection("Tên sản phẩm", normalizedInput.product_name, 150);
    addSection("Mô tả sản phẩm", normalizedInput.product_description, 180);
    addSection("Thông tin không được thể hiện", imageListText(normalizedInput.claims_to_avoid, 80, 2), 180);
    const uncertainInformation = [
      ...(normalizedInput.claims_to_verify || []),
      ...(normalizedInput.missing_information || []),
      ...(normalizedInput.conflicts || []),
    ];
    addSection(
      "Không thể hiện thông tin chưa xác minh hoặc còn thiếu",
      imageListText(uncertainInformation, 80),
      220,
    );
  }

  if (approvedPlan) {
    addSection("Thông điệp chính", approvedPlan.key_message, 150);
    addSection("Hướng hình ảnh đã duyệt", approvedPlan.visual_direction, 400);
  }

  if (approvedDraft) {
    addSection("Bài đăng đã duyệt", approvedDraft.caption, 450);
    addSection("Lời kêu gọi hành động đã duyệt", approvedDraft.call_to_action, 120);
    addSection("Chữ chính xác cần đặt trên ảnh", approvedDraft.on_image_text, 500);
  }

  const instructions = [
    "Minh họa bài đã duyệt theo hướng hình ảnh, nền tảng và đối tượng đã chọn. Tài liệu chỉ để tham khảo. Không tự thêm logo, giá, số liệu hay công dụng. Chỉ chèn chữ được chỉ định ở mục chữ chính xác.",
  ];
  const prompt = [...instructions, ...sections].join("\n\n");
  if (prompt.length > 4000) {
    throw new Error("Thông tin bài đăng quá dài để tạo ảnh. Hãy rút gọn ghi chú rồi thử lại.");
  }
  return prompt;
}

function collectWorkflowSources(results, productName) {
  const candidates = [
    ...(results.research?.sources || []),
    ...(results.search?.results || []),
  ];
  const sourceUrls = new Set();
  const sources = [];
  const requiredTerms = String(productName || "")
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .match(/[\p{L}\p{N}]+/gu)
    ?.filter((term) => term.length > 1) || [];

  for (const source of candidates) {
    const url = typeof source?.url === "string" ? source.url.trim() : "";
    const sourceText = `${source?.title || ""} ${source?.content || ""}`
      .normalize("NFD")
      .replace(/\p{Diacritic}/gu, "")
      .toLowerCase();
    if (
      !url ||
      url.length > 2048 ||
      sourceUrls.has(url) ||
      (requiredTerms.length && !requiredTerms.every((term) => sourceText.includes(term)))
    ) continue;
    sourceUrls.add(url);
    sources.push({
      source_id: `research-${sources.length + 1}`,
      title: boundedImageText(source.title || "Nguồn tham khảo", 500) || "Nguồn tham khảo",
      url,
      content: boundedImageText(source.content || "", 4000),
    });
    if (sources.length === 10) break;
  }

  return sources;
}

function buildContentBrief(values, normalizedInput, results, includeResearch) {
  let research = null;

  if (includeResearch) {
    const sources = collectWorkflowSources(
      results,
      values.product.trim() || normalizedInput?.product_name,
    );
    const summary = sources.length
      ? boundedImageText(results.research?.answer || "", 20000)
      : "";
    research = sources.length ? { summary: summary || null, sources } : null;
  }

  return {
    objective: values.objective.trim(),
    platform: values.platform,
    language: values.language.trim(),
    product_name: values.product.trim() || normalizedInput?.product_name || null,
    audience: normalizedInput?.audience || values.audience || null,
    notes: values.notes.trim() || null,
    normalized_input: normalizedInput,
    research,
  };
}

function formatSize(bytes) {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KiB`
    : `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
}

function App() {
  const [apiStatus, setApiStatus] = useState("checking");
  const [files, setFiles] = useState([]);
  const [fileMessage, setFileMessage] = useState("");
  const [feedback, setFeedback] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [currentOperation, setCurrentOperation] = useState(null);
  const [results, setResults] = useState({});
  const [approved, setApproved] = useState({});
  const [panel, setPanel] = useState("brief");
  const [imagePrompt, setImagePrompt] = useState("");
  const [extractedSources, setExtractedSources] = useState([]);

  useEffect(() => {
    let stopped = false;
    let controller;

    async function checkApi() {
      controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), 5000);

      try {
        const response = await fetch("/health", {
          signal: controller.signal,
          headers: { Accept: "application/json" },
        });
        const health = response.ok ? await response.json() : null;
        if (!stopped) {
          setApiStatus(health?.status === "ok" ? "online" : "error");
        }
      } catch {
        if (!stopped) setApiStatus("error");
      } finally {
        window.clearTimeout(timeout);
      }
    }

    checkApi();
    const interval = window.setInterval(checkApi, 30000);

    return () => {
      stopped = true;
      window.clearInterval(interval);
      controller?.abort();
    };
  }, []);

  const form = useForm({
    mode: "uncontrolled",
    initialValues: {
      objective: "",
      product: "",
      audience: TARGET_AUDIENCE,
      platform: null,
      language: "Tiếng Việt",
      notes: "",
    },
    validate: {
      objective: (value) => value.trim() ? null : "Nhập mục tiêu bài đăng.",
      platform: (value) => value ? null : "Chọn một nền tảng.",
      language: (value) => value.trim() ? null : "Nhập ngôn ngữ.",
    },
  });

  function invalidateWorkflow() {
    setResults({});
    setApproved({});
    setExtractedSources([]);
    setFeedback(null);
  }

  function updateFiles(nextFiles) {
    const error = fileError(nextFiles);
    if (error) {
      setFileMessage(error);
      return;
    }
    setFiles(nextFiles);
    setFileMessage("");
    invalidateWorkflow();
  }

  function addFiles(incomingFiles) {
    const uniqueFiles = incomingFiles.filter((incoming) => !files.some((file) => (
      file.name === incoming.name
      && file.size === incoming.size
      && file.lastModified === incoming.lastModified
    )));
    updateFiles([...files, ...uniqueFiles]);
  }

  function removeFile(index) {
    updateFiles(files.filter((_, fileIndex) => fileIndex !== index));
  }

  function showError(error, operation) {
    const detail = error?.payload?.detail;
    const messages = {
      400: "Yêu cầu không hợp lệ. Kiểm tra lại dữ liệu.",
      413: "Tệp vượt giới hạn dung lượng API cho phép.",
      422: "Dữ liệu thiếu thông tin hoặc vượt giới hạn cho phép.",
      502: "Nhà cung cấp AI gặp lỗi. Thử lại sau.",
      503: "API chưa được cấu hình khóa nhà cung cấp cần thiết.",
    };
    setFeedback({
      color: "red",
      operation,
      message: messages[error.status] || "Không thể hoàn tất yêu cầu. Hãy kiểm tra kết nối API rồi thử lại.",
    });
    if (detail && !messages[error.status]) {
      console.error("API request failed", error.status, detail);
    }
  }

  async function requestJson(path, options) {
    const response = await fetch(path, {
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...options.headers,
      },
    });
    const payload = await response.json().catch(() => null);
    if (!response.ok) {
      const error = new Error("API request failed");
      error.status = response.status;
      error.payload = payload;
      throw error;
    }
    return payload;
  }

  async function runOperation(operation) {
    const invalidatedResults = {
      normalize: ["research", "search", "plan", "draft", "image"],
      research: ["plan", "draft", "image"],
      search: ["plan", "draft", "image"],
      plan: ["draft", "image"],
      draft: ["image"],
    }[operation] || [];
    const invalidatedApprovals = {
      normalize: ["normalize", "research", "plan", "draft"],
      research: ["research", "plan", "draft"],
      search: ["research", "plan", "draft"],
      plan: ["plan", "draft"],
      draft: ["draft"],
    }[operation] || [];

    setBusy(true);
    setCurrentOperation(operation);
    setFeedback(null);
    setResults((current) => {
      const next = { ...current };
      for (const key of [operation, ...invalidatedResults]) delete next[key];
      return next;
    });
    setApproved((current) => {
      const next = { ...current };
      for (const key of invalidatedApprovals) delete next[key];
      return next;
    });
    try {
      if (["research", "search"].includes(operation)) {
        if (!query.trim()) throw new Error("Nhập tên sản phẩm trước khi tìm.");
        if (query.trim().length > 1000) throw new Error("Rút gọn tên sản phẩm còn tối đa 1.000 ký tự để tìm.");
      }

      let payload;
      if (operation === "intake") {
        if (files.length) {
          const body = new FormData();
          files.forEach((file) => body.append("files", file, file.name));
          payload = await requestJson("/api/v1/intake/files", { method: "POST", body });
        } else {
          const values = form.getValues();
          const text = [
            values.product.trim() && `Sản phẩm: ${values.product.trim()}`,
            `Mục tiêu: ${values.objective.trim()}`,
            `Ngôn ngữ: ${values.language.trim()}`,
            `Nền tảng: ${values.platform}`,
            `Đối tượng mặc định và sở thích: ${values.audience}`,
            values.notes.trim() && `Ghi chú: ${values.notes.trim()}`,
          ]
            .filter(Boolean)
            .join("\n\n");
          payload = await requestJson("/api/v1/intake/text", {
            method: "POST",
            body: JSON.stringify({ source_name: "brief", text }),
          });
        }
        const sources = payload.sources || [payload];
        setExtractedSources(sources);
        payload = { sources };
      } else if (operation === "research") {
        payload = await requestJson("/api/v1/research", {
          method: "POST",
          body: JSON.stringify({ query: query.trim() }),
        });
      } else if (operation === "search") {
        payload = await requestJson("/api/v1/search", {
          method: "POST",
          body: JSON.stringify({ query: query.trim() }),
        });
      } else if (operation === "plan") {
        const normalizedInput = results.normalize?.normalized_input;
        if (!approved.normalize || !normalizedInput) {
          throw new Error("Duyệt thông tin trước khi lập kế hoạch.");
        }
        const brief = buildContentBrief(
          form.getValues(),
          normalizedInput,
          results,
          approved.research,
        );
        payload = await requestJson("/api/v1/content/plan", {
          method: "POST",
          body: JSON.stringify({ brief }),
        });
      } else if (operation === "draft") {
        if (!approved.plan || !results.plan) {
          throw new Error("Duyệt kế hoạch trước khi soạn bài đăng.");
        }
        const brief = buildContentBrief(
          form.getValues(),
          results.normalize?.normalized_input,
          results,
          approved.research,
        );
        payload = await requestJson("/api/v1/content/draft", {
          method: "POST",
          body: JSON.stringify({ brief, plan: results.plan }),
        });
      } else if (operation === "image") {
        if (!approved.draft || !results.draft) {
          throw new Error("Duyệt bản nháp trước khi tạo ảnh.");
        }
        const prompt = imagePrompt.trim() || buildPostImagePrompt(
          form.getValues(),
          results.normalize?.normalized_input,
          results.plan,
          results.draft,
        );
        payload = await requestJson("/api/v1/images", {
          method: "POST",
          body: JSON.stringify({ prompt }),
        });
        payload = { ...payload, prompt_used: prompt };
      } else if (operation === "normalize") {
        if (!extractedSources.length || extractedSources.some((source) => source.status !== "completed")) {
          throw new Error("Chỉ chuẩn hóa khi mọi tài liệu đã trích xuất thành công.");
        }
        payload = await requestJson("/api/v1/intake/normalize", {
          method: "POST",
          body: JSON.stringify({ sources: extractedSources }),
        });
      }
      setResults((current) => ({ ...current, [operation]: payload }));
      if (operation === "normalize") setApproved((current) => ({ ...current, normalize: false }));
      setFeedback({ color: "green", operation, message: "Đã nhận kết quả. Hãy kiểm tra trước khi tiếp tục." });
    } catch (error) {
      if (operation === "intake") setPanel("brief");
      showError(error, operation);
      if (!error.status && error.message) {
        setFeedback({ color: "red", operation, message: error.message });
      }
    } finally {
      setBusy(false);
      setCurrentOperation(null);
    }
  }

  function handleSubmit() {
    setPanel("workflow");
    setResults({});
    setApproved({});
    setExtractedSources([]);
    runOperation("intake");
  }

  function approveStep(step) {
    setFeedback(null);
    setApproved((current) => ({ ...current, [step]: true }));
  }

  const imagePhaseStatus = currentOperation === "image"
    ? "Đang xử lý"
    : results.image
      ? results.image.image_url || results.image.image_base64 ? "Đã tạo" : "Chưa có ảnh"
      : approved.draft ? "Sẵn sàng" : "Chờ duyệt bài";
  const values = form.getValues();
  const product = values.product.trim() || results.normalize?.normalized_input?.product_name;
  const workflowSources = collectWorkflowSources(results, product);
  const query = product
    ? `"${product}" thông tin sản phẩm chính thức (${values.language.trim()})`
    : "";
  const pendingResearch = !approved.research && (results.research || results.search);

  return (
    <MantineProvider theme={theme}>
      <AppShell
        className={`wise-shell${sidebarOpen ? " sidebar-open" : ""}`}
        padding="md"
        navbar={{ width: 226, breakpoint: "sm", collapsed: { mobile: !sidebarOpen } }}
      >
        <AppShell.Navbar id="primary-sidebar" className="wise-sidebar" aria-label="Điều hướng chính">
          <a className="brand" href="/" aria-label="WiseAI, trang chủ">
            <img src="/brand/wiseai-mark.svg" alt="" />
            <span>WiseAI</span>
          </a>
          <div className="sidebar-group">
            <Text className="sidebar-label">KHÔNG GIAN</Text>
            <a className="sidebar-link is-current" href="/" aria-current="page">
              <Icon name="document" />
              <span>Bài đăng</span>
            </a>
          </div>
          <div
            className={`sidebar-bottom api-status api-status-${apiStatus}`}
            role="status"
            aria-live="polite"
          >
            <span className="connection-dot" aria-hidden="true" />
            <span>
              {apiStatus === "online"
                ? "API đang hoạt động"
                : apiStatus === "error"
                  ? "API không phản hồi"
                  : "Đang kiểm tra API"}
            </span>
          </div>
        </AppShell.Navbar>

        <AppShell.Main className="wise-main">
          <header className="titlebar">
            <div className="titlebar-title">
              <img src="/brand/wiseai-mark.svg" alt="" />
              <span>Tạo bài đăng</span>
            </div>
            <ActionIcon
              className="mobile-menu"
              variant="subtle"
              aria-label={sidebarOpen ? "Đóng thanh bên" : "Mở thanh bên"}
              aria-expanded={sidebarOpen}
              aria-controls="primary-sidebar"
              onClick={() => setSidebarOpen((open) => !open)}
            >
              <Icon name="panel" />
            </ActionIcon>
          </header>

          {/* UI_PAGE_EDITABLE: post:start */}
          <div className="post-layout page-post" data-panel={panel}>
            <div className="post-switch" role="group" aria-label="Chọn khung làm việc">
              <Button variant="default" aria-pressed={panel === "brief"} onClick={() => setPanel("brief")}>Thông tin</Button>
              <Button variant="default" aria-pressed={panel === "workflow"} onClick={() => setPanel("workflow")}>Luồng bài đăng</Button>
            </div>
            <section className="brief-panel" aria-labelledby="brief-title">
              <div className="panel-heading">
                <div>
                  <h1 id="brief-title">Chuẩn bị bài đăng</h1>
                  <p>Nhập mục tiêu, thông tin sản phẩm và tài liệu nguồn.</p>
                </div>
              </div>

              <div className="brief-scroll">
                <form className="brief-form" onSubmit={form.onSubmit(handleSubmit)}>
                  <Textarea
                    label="Mục tiêu bài đăng"
                    disabled={busy}
                    placeholder="Ví dụ: giới thiệu bộ sưu tập mới"
                    required
                    autosize
                    minRows={2}
                    maxRows={4}
                    key={form.key("objective")}
                    {...form.getInputProps("objective")}
                    onChange={(event) => {
                      form.getInputProps("objective").onChange(event);
                      invalidateWorkflow();
                    }}
                  />
                  <TextInput
                    label="Sản phẩm hoặc thương hiệu"
                    disabled={busy}
                    placeholder="Tên sản phẩm"
                    key={form.key("product")}
                    {...form.getInputProps("product")}
                    onChange={(event) => {
                      form.getInputProps("product").onChange(event);
                      invalidateWorkflow();
                    }}
                  />
                  <div className="field-grid">
                    <Select
                      label="Nền tảng"
                      placeholder="Chọn nền tảng"
                      data={["Instagram", "Facebook", "TikTok", "LinkedIn"]}
                      disabled={busy}
                      searchable
                      required
                      key={form.key("platform")}
                      {...form.getInputProps("platform")}
                      onChange={(value) => {
                        form.getInputProps("platform").onChange(value);
                        invalidateWorkflow();
                      }}
                    />
                    <TextInput
                      label="Ngôn ngữ"
                      required
                      disabled={busy}
                      key={form.key("language")}
                      {...form.getInputProps("language")}
                      onChange={(event) => {
                        form.getInputProps("language").onChange(event);
                        invalidateWorkflow();
                      }}
                    />
                  </div>

                  <div className="source-section">
                    <div className="section-heading">
                      <div>
                        <h2>Tài liệu nguồn</h2>
                        <p>Thêm thông tin đã duyệt, ảnh hoặc ghi chú liên quan.</p>
                      </div>
                      <span className="optional-label">Không bắt buộc</span>
                    </div>
                    <FileInput
                      className="source-picker"
                      aria-label="Thêm ảnh hoặc tài liệu"
                      placeholder="Chọn tệp từ thiết bị"
                      leftSection={<Icon name="upload" />}
                      multiple
                      accept=".txt,.md,.png,.jpg,.jpeg"
                      value={[]}
                      onChange={(selected) => addFiles(selected || [])}
                      clearable={false}
                      disabled={busy}
                    />
                    <div className="upload-hint">
                      TXT, MD, PNG, JPG · Tối đa 10 tệp, 10 MiB mỗi tệp, 25 MiB tổng
                    </div>
                    {fileMessage && <Text className="file-error" role="alert">{fileMessage}</Text>}
                    {files.length > 0 && (
                      <ul className="file-list" aria-label="Tệp đã chọn">
                        {files.map((file, index) => (
                          <li className="file-row" key={`${file.name}-${file.lastModified}-${index}`}>
                            <span className="file-icon"><Icon name="document" size={16} /></span>
                            <span className="file-name">{file.name}</span>
                            <span className="file-size">{formatSize(file.size)}</span>
                            <ActionIcon
                              className="file-remove"
                              variant="subtle"
                              size="sm"
                              aria-label={`Bỏ tệp ${file.name}`}
                              disabled={busy}
                              onClick={() => removeFile(index)}
                            >
                              <Icon name="close" size={15} />
                            </ActionIcon>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <Textarea
                    label="Ghi chú thêm"
                    placeholder="Thông điệp cần giữ, điều cần tránh, lời kêu gọi hành động..."
                    autosize
                    minRows={2}
                    maxRows={4}
                    key={form.key("notes")}
                    {...form.getInputProps("notes")}
                    disabled={busy}
                    onChange={(event) => {
                      form.getInputProps("notes").onChange(event);
                      invalidateWorkflow();
                    }}
                  />
                  <Textarea
                    label="Mô tả hình ảnh (không bắt buộc)"
                    placeholder="Mô tả hình ảnh muốn tạo"
                    value={imagePrompt}
                    disabled={busy}
                    onChange={(event) => {
                      setImagePrompt(event.currentTarget.value);
                      setResults((current) => {
                        const next = { ...current };
                        delete next.image;
                        return next;
                      });
                    }}
                    maxLength={4000}
                    autosize
                    minRows={2}
                    maxRows={4}
                  />
                  <div className="upload-hint">
                    Để trống để tạo mô tả từ bài đăng và hướng hình ảnh đã duyệt.
                  </div>

                  <div className="upload-hint">Tệp nguồn và nội dung nhập sẽ được gửi tới dịch vụ AI để trích xuất. Hãy kiểm tra kết quả trước khi tiếp tục.</div>
                  {feedback?.operation === "intake" && (
                    <Alert
                      className={`form-feedback form-feedback-${feedback.color}`}
                      color={feedback.color}
                      role="status"
                      icon={<Icon name="document" size={16} />}
                    >
                      {feedback.message}
                    </Alert>
                  )}

                  <div className="form-actions">
                    <span>{busy ? "Đang gửi tài liệu tới dịch vụ AI" : "Có thể phát sinh phí xử lý"}</span>
                    <Button type="submit" loading={busy} disabled={busy} rightSection={<Icon name="arrow" size={16} />}>
                      Tiếp nhận nguồn
                    </Button>
                  </div>
                </form>
              </div>
            </section>

            <section className="canvas-panel" aria-labelledby="canvas-title">
              <div className="canvas-heading">
                <div>
                  <h2 id="canvas-title">Luồng bài đăng</h2>
                  <p>Theo dõi kết quả và kiểm tra từng bước.</p>
                </div>
              </div>

              {feedback?.operation && feedback.operation !== "intake" && (
                <Alert
                  className={`form-feedback form-feedback-${feedback.color}`}
                  color={feedback.color}
                  role="status"
                  icon={<Icon name="document" size={16} />}
                >
                  {feedback.message}
                </Alert>
              )}
              <ol className="workflow-list" tabIndex={0} aria-label="Các giai đoạn bài đăng" aria-busy={busy}>
                <li className={`workflow-step${results.intake ? " is-complete" : ""}`}>
                  <div className="workflow-step-heading">
                    <span className="workflow-index">1</span>
                    <div>
                      <h3>Tiếp nhận tài liệu</h3>
                      <p>{results.intake ? "Đã nhận kết quả trích xuất. Kiểm tra nội dung bên dưới." : "Gửi thông tin hoặc tệp để trích xuất."}</p>
                    </div>
                    <Badge className="phase-state" variant="light">{currentOperation === "intake" ? "Đang xử lý" : results.intake ? results.intake.sources.every((source) => source.status === "completed") ? "Đã trích xuất" : "Cần kiểm tra" : "Chưa chạy"}</Badge>
                  </div>
                  {results.intake && <SourceResults sources={results.intake.sources} />}
                </li>

                <li className={`workflow-step${results.normalize ? " is-complete" : ""}`}>
                  <div className="workflow-step-heading">
                    <span className="workflow-index">2</span>
                    <div>
                      <h3>Rà soát thông tin</h3>
                      <p>Chuẩn hóa nội dung trích xuất thành thông tin có cấu trúc.</p>
                    </div>
                    <Badge className="phase-state" variant="light">{currentOperation === "normalize" ? "Đang xử lý" : results.normalize ? "Đã chuẩn hóa" : "Chờ tài liệu"}</Badge>
                  </div>
                  {results.normalize && <NormalizedResults data={results.normalize.normalized_input} />}
                  {results.intake && extractedSources.length > 0 && extractedSources.every((source) => source.status === "completed") && !results.normalize && (
                    <Button type="button" disabled={busy} loading={currentOperation === "normalize"} onClick={() => runOperation("normalize")}>
                      Duyệt nguồn và chuẩn hóa
                    </Button>
                  )}
                  {results.normalize && !approved.normalize && (
                    <Button type="button" disabled={busy} onClick={() => approveStep("normalize")}>Duyệt thông tin</Button>
                  )}
                  {approved.normalize && <p className="approval-note">Đã duyệt trong phiên này.</p>}
                </li>

                <li className={`workflow-step${results.research || results.search ? " is-complete" : ""}`}>
                  <div className="workflow-step-heading">
                    <span className="workflow-index">3</span>
                    <div>
                      <h3>Nghiên cứu</h3>
                      <p>Tìm theo tên sản phẩm. Trích đoạn của dịch vụ tìm kiếm được giữ nguyên; hãy mở nguồn để đối chiếu.</p>
                    </div>
                    <Badge className="phase-state" variant="light">{currentOperation && ["research", "search"].includes(currentOperation) ? "Đang xử lý" : results.research || results.search ? "Có kết quả" : "Chờ duyệt thông tin"}</Badge>
                  </div>
                  <div className="workflow-actions">
                    <p className="workflow-help">{approved.normalize ? product ? `Truy vấn: ${query}` : "Thêm tên sản phẩm vào thông tin bên trái để tìm nguồn." : "Duyệt thông tin để tra cứu theo tên sản phẩm."}</p>
                    <div className="workflow-buttons">
                      <Button type="button" disabled={busy || !approved.normalize || !product} loading={currentOperation === "research"} onClick={() => runOperation("research")}>Tìm thông tin sản phẩm</Button>
                      <Button type="button" variant="default" disabled={busy || !approved.normalize || !product} loading={currentOperation === "search"} onClick={() => runOperation("search")}>Tìm thêm nguồn</Button>
                    </div>
                    {results.research && workflowSources.length > 0 && <ResearchResults result={results.research} sources={workflowSources} />}
                    {!results.research && results.search && <SourceList sources={workflowSources} />}
                    {(results.research || results.search) && workflowSources.length === 0 && (
                      <p className="workflow-help">Chưa tìm thấy nguồn nhắc đúng tên sản phẩm. Không dùng kết quả chung làm căn cứ.</p>
                    )}
                    {(results.research || results.search) && !approved.research && (
                      <Button type="button" disabled={busy} onClick={() => approveStep("research")}>Duyệt kết quả nghiên cứu</Button>
                    )}
                    {approved.research && <p className="approval-note">Đã duyệt trong phiên này.</p>}
                  </div>
                </li>

                <li className={`workflow-step${results.plan ? " is-complete" : !approved.normalize ? " is-upcoming" : ""}`}>
                  <div className="workflow-step-heading">
                    <span className="workflow-index">4</span>
                    <div>
                      <h3>Lập kế hoạch</h3>
                      <p>Chọn thông điệp và dàn ý.</p>
                    </div>
                    <Badge className="phase-state" variant="light">
                      {currentOperation === "plan" ? "Đang lập" : approved.plan ? "Đã duyệt" : results.plan ? "Chờ duyệt" : pendingResearch ? "Chờ duyệt nguồn" : approved.normalize ? "Sẵn sàng" : "Chờ thông tin"}
                    </Badge>
                  </div>
                  <div className="workflow-actions">
                    <Button
                      type="button"
                      disabled={busy || !approved.normalize || Boolean(pendingResearch)}
                      loading={currentOperation === "plan"}
                      onClick={() => runOperation("plan")}
                    >
                      {results.plan ? "Lập lại kế hoạch" : "Lập kế hoạch"}
                    </Button>
                    {results.plan && <ContentPlanResult plan={results.plan} />}
                    {results.plan && !approved.plan && (
                      <Button type="button" disabled={busy} onClick={() => approveStep("plan")}>
                        Duyệt kế hoạch
                      </Button>
                    )}
                    {approved.plan && <p className="approval-note">Đã duyệt trong phiên này.</p>}
                  </div>
                </li>

                <li className={`workflow-step${results.draft ? " is-complete" : !approved.plan ? " is-upcoming" : ""}`}>
                  <div className="workflow-step-heading">
                    <span className="workflow-index">5</span>
                    <div>
                      <h3>Soạn bài đăng</h3>
                      <p>Soạn bài đăng theo kế hoạch đã duyệt.</p>
                    </div>
                    <Badge className="phase-state" variant="light">
                      {currentOperation === "draft" ? "Đang soạn" : approved.draft ? "Đã duyệt" : results.draft ? "Chờ duyệt" : approved.plan ? "Sẵn sàng" : "Chờ duyệt kế hoạch"}
                    </Badge>
                  </div>
                  <div className="workflow-actions">
                    <Button
                      type="button"
                      disabled={busy || !approved.plan}
                      loading={currentOperation === "draft"}
                      onClick={() => runOperation("draft")}
                    >
                      {results.draft ? "Soạn lại bản nháp" : "Soạn bài đăng"}
                    </Button>
                    {results.draft && <PostDraftResult draft={results.draft} />}
                    {results.draft && !approved.draft && (
                      <Button type="button" disabled={busy} onClick={() => approveStep("draft")}>
                        Duyệt bản nháp
                      </Button>
                    )}
                    {approved.draft && <p className="approval-note">Đã duyệt trong phiên này.</p>}
                  </div>
                </li>

                <li className="workflow-step">
                  <div className="workflow-step-heading">
                    <span className="workflow-index">6</span>
                    <div>
                      <h3>Tạo ảnh minh họa</h3>
                      <p>Ảnh sẽ dựa trên bản nháp nếu bạn không nhập mô tả riêng.</p>
                    </div>
                    <Badge className="phase-state" variant="light">{imagePhaseStatus}</Badge>
                  </div>
                  <div className="workflow-actions">
                    <Button type="button" disabled={busy || !approved.draft} loading={currentOperation === "image"} onClick={() => runOperation("image")}>Tạo ảnh</Button>
                    {!approved.draft && <p className="workflow-help">Duyệt bản nháp trước khi tạo ảnh.</p>}
                    {results.image && <ImageResult result={results.image} />}
                  </div>
                </li>
              </ol>

              <div className="canvas-footnote">
                <span className="status-dot" aria-hidden="true" />
                <span>Tải lại trang sẽ xóa kết quả và trạng thái duyệt.</span>
              </div>
            </section>
          </div>
          {/* UI_PAGE_EDITABLE: post:end */}
        </AppShell.Main>
      </AppShell>
    </MantineProvider>
  );
}

createRoot(document.getElementById("root")).render(<App />);

function SourceResults({ sources = [] }) {
  return (
    <div className="api-result">
      {sources.map((source) => (
        <section className="result-source" key={source.source_id}>
          <h4>{source.source_name}: {source.status === "completed" ? "Đã trích xuất" : source.status === "rejected" ? "Không được chấp nhận" : "Trích xuất thất bại"}</h4>
          {source.source_id && <p className="workflow-reference">Mã nguồn: {source.source_id}</p>}
          {source.error && <p role="alert">{source.error}</p>}
          {source.content && <pre>{source.content}</pre>}
        </section>
      ))}
    </div>
  );
}

function NormalizedResults({ data }) {
  const fields = [
    ["Sản phẩm", data.product_name],
    ["Mô tả", data.product_description],
    ["Đối tượng", data.audience],
    ["Ngôn ngữ", data.language],
                    ["Điểm chính", data.key_points?.map((item) => `${item.text} (Nguồn: ${item.source_ids.join(", ")})`)],
                    ["Bản nháp có trong tài liệu", data.post_drafts?.map((item) => `${item.text} (Nguồn: ${item.source_ids.join(", ")})`)],
                    ["Thông tin cần kiểm tra", data.claims_to_verify?.map((item) => `${item.text} (Nguồn: ${item.source_ids.join(", ")})`)],
    ["Thông tin cần tránh", data.claims_to_avoid],
    ["Lời kêu gọi hành động", data.call_to_action],
    ["Thông tin còn thiếu", data.missing_information],
    ["Mâu thuẫn giữa các nguồn", data.conflicts],
  ].filter(([, value]) => Array.isArray(value) ? value.length : value);

  return (
    <dl className="normalized-fields">
      {fields.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{Array.isArray(value) ? value.join("; ") : value}</dd>
        </div>
      ))}
    </dl>
  );
}

function ResearchResults({ result, sources = result.sources }) {
  return (
    <div className="api-result">
      <h4>Kết quả nghiên cứu</h4>
      <p>{result.answer}</p>
      <SourceList sources={sources} />
    </div>
  );
}
function ContentPlanResult({ plan }) {
  return (
    <div className="api-result" aria-live="polite">
      <h4>Kế hoạch nội dung</h4>
      <dl className="normalized-fields">
        <div><dt>Góc tiếp cận</dt><dd>{plan.angle}</dd></div>
        <div><dt>Thông điệp chính</dt><dd>{plan.key_message}</dd></div>
        <div><dt>Hướng hình ảnh</dt><dd>{plan.visual_direction}</dd></div>
        <div><dt>Lời kêu gọi hành động</dt><dd>{plan.call_to_action || "Chưa đề xuất"}</dd></div>
      </dl>
      <section>
        <h5>Dàn ý đề xuất</h5>
        <ol className="workflow-outline">
          {plan.outline.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}
        </ol>
      </section>
      <ClaimReviewList claims={plan.claims_for_review} />
      <RiskList label="Điểm còn cần làm rõ" items={plan.unresolved_risks} />
      <p className="workflow-review-note">Thông tin thực tế cần được kiểm tra trước khi đăng.</p>
    </div>
  );
}

function PostDraftResult({ draft }) {
  return (
    <div className="api-result" aria-live="polite">
      <h4>Bản nháp bài đăng</h4>
      <dl className="normalized-fields">
        <div><dt>Nội dung bài đăng</dt><dd className="workflow-copy">{draft.caption}</dd></div>
        <div><dt>Lời kêu gọi hành động</dt><dd>{draft.call_to_action || "Chưa đề xuất"}</dd></div>
        <div><dt>Hashtag</dt><dd>{draft.hashtags.length ? draft.hashtags.join(" ") : "Không đề xuất"}</dd></div>
        <div><dt>Chữ trên ảnh</dt><dd>{draft.on_image_text || "Không đề xuất"}</dd></div>
      </dl>
      <ClaimReviewList claims={draft.claims_for_review} />
      <RiskList label="Điểm còn cần làm rõ" items={draft.unresolved_risks} />
      <p className="workflow-review-note">Bản nháp do mô hình tạo, chưa được kiểm chứng.</p>
    </div>
  );
}

function ClaimReviewList({ claims = [] }) {
  if (!claims.length) return null;

  return (
    <section>
      <h5>Thông tin cần kiểm tra</h5>
      <ul className="workflow-review-list">
        {claims.map((claim, index) => (
          <li key={`${claim.text}-${index}`}>
            <p>{claim.text}</p>
            <p className="workflow-reference">
              {claim.source_ids.length
                ? `Nguồn tham chiếu: ${claim.source_ids.join(", ")}`
                : "Chưa có nguồn tham chiếu"}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}

function RiskList({ label, items = [] }) {
  if (!items.length) return null;

  return (
    <section>
      <h5>{label}</h5>
      <ul className="workflow-risk-list">
        {items.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}
      </ul>
    </section>
  );
}

function ImageResult({ result }) {
  const src = result.image_url || (result.image_base64 ? `data:image/png;base64,${result.image_base64}` : null);
  return (
    <div className="api-result">
      <h4>Ảnh được tạo</h4>
      {src ? <img className="generated-image" src={src} alt={result.revised_prompt || "Ảnh được tạo"} /> : <p>Dịch vụ chưa trả ảnh để hiển thị.</p>}
      {result.prompt_used && (
        <details className="image-prompt-details">
          <summary>Mô tả dùng để tạo ảnh</summary>
          <pre>{result.prompt_used}</pre>
        </details>
      )}
      {result.revised_prompt && <p><strong>Mô tả được điều chỉnh khi tạo ảnh:</strong> {result.revised_prompt}</p>}
    </div>
  );
}

function SourceList({ sources = [] }) {
  if (!sources.length) return <p>Không tìm thấy nguồn phù hợp.</p>;
  return (
    <ol className="result-sources">
      {sources.map((source, index) => (
        <li key={`${source.url}-${index}`}>
          {source.source_id && (
            <span className="workflow-reference">Mã nguồn: {source.source_id}</span>
          )}
          <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a>
          <p>{source.content}</p>
        </li>
      ))}
    </ol>
  );
}
