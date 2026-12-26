import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, Eye, EyeOff, Image as ImageIcon, KeyRound, PlugZap, RefreshCw, Search, Trash2 } from "lucide-react";
import { api, type ProviderMode, type ProviderModels, type ProviderStatus } from "../lib/api";
import { useLive } from "../lib/events";
import { Button, Field, IconButton, Modal, Segmented, cx, inputClass, selectClass, toast } from "./ui";
import s from "./ProviderModal.module.css";

const PROVIDER_MODES: { value: ProviderMode; label: string; hint: string }[] = [
  { value: "auto", label: "Auto / OpenAI-compatible", hint: "Uses LiteLLM prefix routing, or OpenAI-compatible when Base URL is set." },
  { value: "custom_openai", label: "Custom OpenAI-compatible gateway", hint: "Routes /images and /chat via OpenAI protocol to your Base URL." },
  { value: "openai", label: "OpenAI", hint: "Official OpenAI API (gpt-image-1, gpt-4o-mini, …)." },
  { value: "gemini", label: "Google Gemini", hint: "Google AI Studio / Gemini models via LiteLLM." },
  { value: "openrouter", label: "OpenRouter", hint: "OpenRouter API via LiteLLM." },
  { value: "azure", label: "Azure OpenAI", hint: "Azure OpenAI endpoint (requires Base URL)." },
];

type ModelTab = "image" | "text" | "all";
const MAX_VISIBLE_MODELS = 120;

function isValidOptionalUrl(raw: string): boolean {
  const trimmed = raw.trim();
  if (!trimmed) return true;
  try {
    const parsed = new URL(trimmed);
    return (parsed.protocol === "http:" || parsed.protocol === "https:") && !!parsed.hostname;
  } catch {
    return false;
  }
}

export function ProviderModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [providerMode, setProviderMode] = useState<ProviderMode>("auto");
  const [apiBase, setApiBase] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [clearStoredKey, setClearStoredKey] = useState(false);
  const [imageModel, setImageModel] = useState("openai/gpt-image-1");
  const [imageEditModel, setImageEditModel] = useState("");
  const [textModel, setTextModel] = useState("openai/gpt-4o-mini");
  const [multiImageEdit, setMultiImageEdit] = useState(false);
  const [maxConcurrency, setMaxConcurrency] = useState(6);
  const [current, setCurrent] = useState<ProviderStatus | null>(null);
  const [loadedSettings, setLoadedSettings] = useState(false);

  const [models, setModels] = useState<ProviderModels | null>(null);
  const [loadingModels, setLoadingModels] = useState(false);
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<ModelTab>("image");
  const [search, setSearch] = useState("");

  const [saving, setSaving] = useState(false);
  const [testingKind, setTestingKind] = useState<"text" | "image" | null>(null);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);
  const reqIdRef = useRef(0);

  const fetchModels = useCallback(
    async (override?: { providerMode?: ProviderMode; apiBase?: string; apiKey?: string }, silent = false) => {
      const reqId = ++reqIdRef.current;
      setLoadingModels(true);
      setModelsError(null);
      try {
        const res = await api.listProviderModels(override);
        if (reqId !== reqIdRef.current) return;
        setModels(res);
        if (!silent) toast(`Loaded ${res.total} models (${res.imageModels.length} image)`);
      } catch (e) {
        if (reqId !== reqIdRef.current) return;
        const msg = (e as Error).message;
        setModelsError(msg);
        if (!silent) toast(msg, { tone: "error" });
      } finally {
        if (reqId === reqIdRef.current) setLoadingModels(false);
      }
    },
    [],
  );

  useEffect(() => {
    if (!open) {
      setLoadedSettings(false);
      setShowKey(false);
      return;
    }
    setTestResult(null);
    setModelsError(null);
    setApiKey("");
    setClearStoredKey(false);
    setLoadedSettings(false);
    setSearch("");
    api
      .settings()
      .then((res) => {
        const p = res.provider;
        setCurrent(p);
        setProviderMode(p.providerMode);
        setApiBase(p.apiBase);
        setImageModel(p.imageModel);
        setImageEditModel(p.imageEditModel);
        setTextModel(p.textModel);
        setMultiImageEdit(p.multiImageEdit);
        setMaxConcurrency(p.maxConcurrency ?? 6);
        setLoadedSettings(true);
      })
      .catch((e: Error) => toast(e.message, { tone: "error" }));
  }, [open]);

  // Auto-load models whenever modal opens or mode / base URL / key changes (debounced).
  useEffect(() => {
    if (!open || !loadedSettings) return;
    const hasKey = apiKey.trim().length > 0 || (current?.configured === true && !clearStoredKey);
    if (!hasKey || !isValidOptionalUrl(apiBase)) return;
    if (providerMode === "azure" && !apiBase.trim()) return;

    const timer = window.setTimeout(() => {
      void fetchModels(
        {
          providerMode,
          apiBase: apiBase.trim(),
          apiKey: apiKey.trim() || undefined,
        },
        true,
      );
    }, 600);
    return () => window.clearTimeout(timer);
  }, [open, loadedSettings, providerMode, apiBase, apiKey, current?.configured, clearStoredKey, fetchModels]);

  async function saveConfig(): Promise<ProviderStatus | null> {
    setSaving(true);
    try {
      const res = await api.saveSettings({
        provider: {
          providerMode,
          apiBase: apiBase.trim(),
          apiKey: apiKey.trim() || undefined,
          clearApiKey: clearStoredKey,
          imageModel: imageModel.trim(),
          imageEditModel: imageEditModel.trim(),
          textModel: textModel.trim(),
          multiImageEdit,
          maxConcurrency,
        },
      });
      setCurrent(res.provider);
      setApiKey("");
      setClearStoredKey(false);
      useLive.setState({ provider: res.provider });
      toast("API settings saved");
      return res.provider;
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
      return null;
    } finally {
      setSaving(false);
    }
  }

  async function handleSave() {
    const saved = await saveConfig();
    if (saved) onClose();
  }

  async function handleTest(kind: "text" | "image") {
    setTestingKind(kind);
    setTestResult(null);
    try {
      const saved = await saveConfig();
      if (!saved) return;
      const result = await api.testProvider(kind);
      const extra = kind === "image" && result.bytes ? ` (${Math.round(result.bytes / 1024)} KB PNG)` : "";
      setTestResult({ ok: true, message: `${kind === "image" ? "Image" : "Text"} model works: ${result.model}${extra}` });
    } catch (e) {
      setTestResult({ ok: false, message: (e as Error).message });
    } finally {
      setTestingKind(null);
    }
  }

  const imageList = models?.imageModels ?? [];
  const textList = models?.textModels ?? [];
  const allList = models?.allModels ?? [];
  const imageSet = useMemo(() => new Set(imageList), [imageList]);

  const filteredModels = useMemo(() => {
    const source = activeTab === "image" ? imageList : activeTab === "text" ? textList : allList;
    const q = search.trim().toLowerCase();
    if (!q) return source;
    return source.filter((id) => id.toLowerCase().includes(q));
  }, [activeTab, imageList, textList, allList, search]);

  const visibleModels = filteredModels.slice(0, MAX_VISIBLE_MODELS);
  const hiddenCount = Math.max(0, filteredModels.length - visibleModels.length);

  const modeHint = PROVIDER_MODES.find((m) => m.value === providerMode)?.hint;
  const keyBadge = clearStoredKey
    ? current?.hasEnvKey
      ? "Will fall back to .env key after saving"
      : "Saved key will be cleared"
    : current?.hasStoredKey
      ? `Saved in app: ${current.apiKeyPreview}`
      : current?.hasEnvKey
        ? `From .env: ${current.apiKeyPreview}`
        : "Not configured yet";
  const busy = saving || testingKind !== null;

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="API Provider Settings"
      size="wide"
      footer={
        <div className={s.footerRow}>
          <div className={s.footerGroup}>
            <Button
              size="sm"
              icon={<PlugZap size={14} />}
              loading={testingKind === "text"}
              disabled={busy}
              onClick={() => handleTest("text")}
              title="Saves settings and sends a tiny chat request to verify the text model."
            >
              Test text
            </Button>
            <Button
              size="sm"
              icon={<ImageIcon size={14} />}
              loading={testingKind === "image"}
              disabled={busy}
              onClick={() => handleTest("image")}
              title="Saves settings and sends a real low-quality image generation request (may incur provider charges)."
            >
              Test image
            </Button>
          </div>
          <div className={s.footerGroup}>
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button variant="primary" icon={<Check size={15} />} loading={saving} disabled={testingKind !== null} onClick={handleSave}>
              Save
            </Button>
          </div>
        </div>
      }
    >
      <div className={s.layout}>
        {/* Left column: Connection & Selected models */}
        <div className={s.column}>
          <div className={s.sectionHead}>
            <span className={s.sectionTitle}>Connection</span>
          </div>

          <Field label="Provider mode" hint={modeHint}>
            <select
              className={selectClass}
              value={providerMode}
              onChange={(e) => setProviderMode(e.target.value as ProviderMode)}
            >
              {PROVIDER_MODES.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
          </Field>

          <Field
            label="API Base URL (optional)"
            hint="Leave blank for official endpoints. Supports /models and automatic /v1/models fallback."
          >
            <input
              className={cx(inputClass, s.monoInput)}
              type="url"
              placeholder="https://api.example.com/v1"
              value={apiBase}
              onChange={(e) => setApiBase(e.target.value)}
            />
          </Field>

          <Field label="API Key" hint={keyBadge}>
            <div className={s.keyRow}>
              <div className={s.keyInputWrap}>
                <input
                  className={cx(inputClass, s.keyInput)}
                  type={showKey ? "text" : "password"}
                  autoComplete="off"
                  placeholder={current?.configured && !clearStoredKey ? "Enter a new key to replace…" : "sk-…"}
                  value={apiKey}
                  onChange={(e) => {
                    setApiKey(e.target.value);
                    if (e.target.value) setClearStoredKey(false);
                  }}
                />
                <IconButton
                  label={showKey ? "Hide API key" : "Show API key"}
                  small
                  className={s.eyeButton}
                  onClick={() => setShowKey((v) => !v)}
                >
                  {showKey ? <EyeOff size={15} /> : <Eye size={15} />}
                </IconButton>
              </div>
              {current?.hasStoredKey && !clearStoredKey && (
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<Trash2 size={14} />}
                  onClick={() => {
                    setClearStoredKey(true);
                    setApiKey("");
                  }}
                  title="Remove the key stored in this app"
                >
                  Clear
                </Button>
              )}
            </div>
          </Field>

          <div className={s.selectedCard}>
            <span className={s.sectionTitle}>Selected Models</span>
            <Field label="Image model">
              <input
                className={cx(inputClass, s.monoInput)}
                placeholder="openai/gpt-image-1"
                value={imageModel}
                onChange={(e) => setImageModel(e.target.value)}
              />
            </Field>
            <Field label="Edit model (optional)" hint="Leave empty to reuse Image model.">
              <input
                className={cx(inputClass, s.monoInput)}
                placeholder="Same as image model"
                value={imageEditModel}
                onChange={(e) => setImageEditModel(e.target.value)}
              />
            </Field>
            <Field label="Text / Prompt-improve model">
              <input
                className={cx(inputClass, s.monoInput)}
                placeholder="openai/gpt-4o-mini"
                value={textModel}
                onChange={(e) => setTextModel(e.target.value)}
              />
            </Field>
          </div>

          <Field label="Parallel tasks" hint="Max images generated simultaneously across workflows and variations.">
            <Segmented<string>
              label="Parallel tasks"
              value={String(maxConcurrency)}
              onChange={(v) => setMaxConcurrency(Number(v))}
              options={["2", "4", "6", "8", "10"].map((n) => ({ value: n, label: n }))}
            />
          </Field>

          <label className={s.checkboxRow}>
            <input
              type="checkbox"
              checked={multiImageEdit}
              onChange={(e) => setMultiImageEdit(e.target.checked)}
            />
            <span>Send 3–5 reference images natively (for multi-image models like gpt-image, gemini-image, nano-banana, Kling; otherwise combines into a labeled KOL/Product grid)</span>
          </label>

          <div className={s.securityNote}>
            <KeyRound size={15} />
            <span>
              API keys are stored locally in SQLite and never sent back to the browser. Prompts and attached images are sent only to your configured provider.
            </span>
          </div>
        </div>

        {/* Right column: Live Searchable Model Browser */}
        <div className={s.browserPanel}>
          <div className={s.sectionHead}>
            <span className={s.sectionTitle}>
              Available Models{models ? ` (${models.total})` : ""}
            </span>
            <Button
              size="sm"
              icon={<RefreshCw size={14} />}
              loading={loadingModels}
              disabled={busy}
              onClick={() =>
                void fetchModels({
                  providerMode,
                  apiBase: apiBase.trim(),
                  apiKey: apiKey.trim() || undefined,
                })
              }
            >
              Load models
            </Button>
          </div>

          {models?.endpoint && (
            <div className={s.endpointPill} title={models.endpoint}>
              {models.endpoint}
            </div>
          )}
          {modelsError && <div className={s.endpointError}>{modelsError}</div>}

          <div className={s.browserControls}>
            <Segmented<ModelTab>
              label="Model category"
              value={activeTab}
              onChange={setActiveTab}
              options={[
                { value: "image", label: `Image (${imageList.length})` },
                { value: "text", label: `Text (${textList.length})` },
                { value: "all", label: `All (${allList.length})` },
              ]}
            />
            <div className={s.searchWrap}>
              <Search size={15} className={s.searchIcon} />
              <input
                className={cx(inputClass, s.searchInput)}
                placeholder={models ? `Search ${filteredModels.length} models…` : "Search models…"}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </div>

          <div className={s.listBox} role="list" aria-label="Available models">
            {visibleModels.length === 0 ? (
              <div className={s.listEmpty}>
                {loadingModels
                  ? "Fetching models from provider…"
                  : models
                    ? "No models match your search."
                    : "Enter a Base URL and API Key to automatically load available models."}
              </div>
            ) : (
              <>
                {visibleModels.map((mid) => {
                  const isImage = mid === imageModel;
                  const isEdit = mid === imageEditModel;
                  const isText = mid === textModel;
                  const active = isImage || isEdit || isText;
                  const showImageActions = activeTab === "image" || (activeTab === "all" && imageSet.has(mid));
                  return (
                    <div key={mid} role="listitem" className={cx(s.modelRow, active && s.modelRowActive)}>
                      <span className={s.modelId} title={mid}>
                        {mid}
                      </span>
                      <div className={s.rowActions}>
                        {showImageActions ? (
                          <>
                            <button
                              type="button"
                              className={cx(s.pillBtn, isImage && s.pillBtnActive)}
                              onClick={() => setImageModel(mid)}
                            >
                              {isImage && <Check size={12} />}
                              Image
                            </button>
                            <button
                              type="button"
                              className={cx(s.pillBtn, isEdit && s.pillBtnActive)}
                              onClick={() => setImageEditModel(mid)}
                            >
                              {isEdit && <Check size={12} />}
                              Edit
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              className={cx(s.pillBtn, isText && s.pillBtnActive)}
                              onClick={() => setTextModel(mid)}
                            >
                              {isText && <Check size={12} />}
                              Text
                            </button>
                            {activeTab === "all" && (
                              <button
                                type="button"
                                className={cx(s.pillBtn, isImage && s.pillBtnActive)}
                                onClick={() => setImageModel(mid)}
                              >
                                {isImage && <Check size={12} />}
                                Image
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  );
                })}
                {hiddenCount > 0 && (
                  <div className={s.listFooterHint}>
                    Showing {visibleModels.length} of {filteredModels.length} — refine your search to see {hiddenCount} more.
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </div>

      {testResult && (
        <div className={testResult.ok ? s.testOk : s.testError} role="status">
          {testResult.message}
        </div>
      )}
    </Modal>
  );
}
