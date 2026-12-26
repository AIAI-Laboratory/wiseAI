// Typed client for the WiseAI Studio API.

export type Aspect = "auto" | "1:1" | "4:3" | "3:4" | "4:5" | "3:2" | "2:3" | "16:9" | "9:16";
export type Size = "1k" | "2k";
export type Quality = "fast" | "standard" | "best";
export type ProviderMode = "auto" | "openai" | "gemini" | "openrouter" | "azure" | "custom_openai";

export interface GenerateSettings {
  aspect: Aspect;
  size: Size;
  quality: Quality;
  count: number;
  transparent: boolean;
  avoid: string;
  /** Kept optional for reading legacy workflow snapshots saved before Custom API migration. */
  advanced?: { negative?: string };
}

export const defaultSettings: GenerateSettings = {
  aspect: "auto",
  size: "1k",
  quality: "standard",
  count: 1,
  transparent: false,
  avoid: "",
};

export interface Asset {
  id: string;
  /** The original file name as uploaded or saved (not the internal storage name). */
  name: string;
  path: string;
  url: string;
  thumb: string;
  width: number;
  height: number;
  hasAlpha: boolean;
}

export interface Folder {
  id: string;
  path: string;
  name: string;
  pinned: boolean;
  count: number;
  cover: string | null;
  exists: boolean;
  lastUsedAt: number | null;
}

export interface FsListing {
  path: string;
  name: string;
  parent: string | null;
  crumbs: { name: string; path: string }[];
  dirs: { name: string; path: string }[];
  places: { name: string; path: string; kind: string }[];
}

export interface FolderImage {
  path: string;
  name: string;
  mtime: number;
  width: number | null;
  height: number | null;
  thumb: string;
  url: string;
}

/** Settings saved in each generated PNG (the "studio" text chunk). */
export interface StudioMeta {
  kind?: "generate" | "removeBackground";
  prompt?: string;
  avoid?: string;
  negative?: string;
  quality?: Quality;
  aspect?: Aspect;
  size?: Size;
  variation?: number;
  width?: number;
  height?: number;
  transparent?: boolean;
  inputs?: string[];
  model?: string;
  createdAt?: number;
}

export interface FileInfo {
  path: string;
  name: string;
  width: number;
  height: number;
  bytes: number;
  mtime: number;
  meta: StudioMeta | null;
}

export type EndpointKind = "llm" | "image" | "tts";

export interface EndpointStatus {
  configured: boolean;
  hasStoredKey: boolean;
  hasEnvKey: boolean;
  apiKeyPreview: string;
  providerMode: ProviderMode;
  apiBase: string;
  model: string;
  editModel?: string;
  multiImageEdit?: boolean;
  maxConcurrency?: number;
}

export interface TtsEndpointStatus {
  providerMode?: ProviderMode;
  configured: boolean;
  hasStoredKey: boolean;
  hasEnvKey: boolean;
  apiKeyPreview: string;
  baseUrl: string;
  model: string;
  voice: string;
  models: string[];
}

export interface ProviderEndpoints {
  llm: EndpointStatus;
  image: EndpointStatus;
  tts: TtsEndpointStatus;
}

export interface ProviderStatus {
  configured: boolean;
  hasStoredKey: boolean;
  hasEnvKey: boolean;
  apiKeyPreview: string;
  providerMode: ProviderMode;
  apiBase: string;
  imageModel: string;
  imageEditModel: string;
  textModel: string;
  multiImageEdit: boolean;
  maxConcurrency: number;
  endpoints?: ProviderEndpoints;
}

export interface EndpointSettingsPatch {
  providerMode?: ProviderMode;
  apiBase?: string;
  apiKey?: string;
  clearApiKey?: boolean;
  copyKeyFrom?: EndpointKind;
  model?: string;
  editModel?: string;
  voice?: string;
  multiImageEdit?: boolean;
  maxConcurrency?: number;
}

export interface ProviderSettingsPatch {
  providerMode?: ProviderMode;
  apiBase?: string;
  apiKey?: string;
  clearApiKey?: boolean;
  imageModel?: string;
  imageEditModel?: string;
  textModel?: string;
  multiImageEdit?: boolean;
  maxConcurrency?: number;
  llm?: EndpointSettingsPatch;
  image?: EndpointSettingsPatch;
  tts?: EndpointSettingsPatch;
}

export interface ProviderModels {
  imageModels: string[];
  textModels: string[];
  ttsModels?: string[];
  allModels: string[];
  total: number;
  endpoint?: string;
}

export interface ProviderTestResult {
  ok: boolean;
  kind?: "text" | "image";
  model: string;
  bytes?: number;
}

export interface SettingsResponse {
  defaultFolder: string;
  provider: ProviderStatus;
}

export interface Status {
  provider: ProviderStatus;
  defaultFolder: string;
  buildId?: string;
}

// ---- Graph (shared by workflows and runs; the same shape React Flow uses) ----
/** "note" is a sticky note on the canvas; it never runs and has no connections. */
export type NodeType = "image" | "kol" | "product" | "generate" | "removeBackground" | "promptPlan" | "video3d" | "note";

export type Video3DStyle = "editorial" | "hybrid" | "stickman_light";
export type Video3DAspect = "9:16" | "1:1" | "16:9" | "4:5";
export type Video3DBgm = "upbeat" | "ambient" | "custom" | "none";

export interface Video3DVoiceOption {
  id: string;
  label: string;
  lang: string;
}

export interface Video3DPreset {
  id: Video3DStyle;
  label: string;
  description: string;
}

export interface Video3DScene {
  index: number;
  layout?: string;
  pose?: string;
  eyebrow?: string;
  stat?: string;
  subtitle?: string;
  badge?: string;
  imageKey?: string;
  items?: { label: string; detail?: string; value?: number; unit?: string; good?: boolean | null }[];
  title: string;
  start: number;
  end: number;
  camera: string;
  visual: string;
  caption: string;
  voiceover?: string;
  visualPrompt?: string;
  motion: string;
}

export interface Video3DProject {
  id: string;
  name: string;
  idea: string;
  style: Video3DStyle;
  aspect: Video3DAspect;
  duration: number;
  fps: number;
  assets: Asset[];
  script: Video3DScene[];
  sceneCode: string;
  audioAsset: string | null;
  voice: string;
  voiceRate: string;
  bgm: Video3DBgm;
  hud: boolean;
  captions: boolean;
  status: "draft" | "scripting" | "scripted" | "generating" | "ready" | "rendering" | "done" | "failed";
  progress: number;
  error: string | null;
  videoUrl: string | null;
  thumbUrl: string | null;
  sheetUrl: string | null;
  sceneUrl: string | null;
  folder: string | null;
  groupId?: string | null;
  createdAt: number;
  updatedAt: number;
}

export interface Video3DNodeData {
  prompt: string;
  style: Video3DStyle;
  aspect: Video3DAspect;
  duration: number;
  fps: number;
  voice?: string;
  bgm?: Video3DBgm;
  hud?: boolean;
  captions: boolean;
  inputs: string[];
  folder: string | null;
}

export interface MultiRefNodeData {
  assets: string[];
  notes?: string;
}

export interface PromptPlanNodeData {
  prompt: string;
  styleFormat: string;
  count: number;
  inputs: string[];
}

export type NoteColor = "yellow" | "blue" | "green" | "pink" | "gray";

export interface NoteNodeData {
  text: string;
  color: NoteColor;
}

export interface ImageNodeData {
  asset: string | null;
}

export interface GenerateNodeData extends GenerateSettings {
  prompt: string;
  inputs: string[];
  autoImprove: boolean;
  folder: string | null;
}

export interface RemoveBackgroundNodeData {
  folder: string | null;
  /** Steps preset for the cut-out; the backend defaults to "standard". */
  quality?: Quality;
}

export type NodeData =
  | ImageNodeData
  | MultiRefNodeData
  | GenerateNodeData
  | RemoveBackgroundNodeData
  | PromptPlanNodeData
  | Video3DNodeData
  | NoteNodeData;

export interface GraphNode {
  id: string;
  type: NodeType;
  position: { x: number; y: number };
  data: NodeData;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  sourceHandle?: string | null;
  targetHandle?: string | null;
}

export interface Graph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface Workflow {
  id: string;
  name: string;
  graph: Graph;
  folder: string | null;
  groupId?: string | null;
  createdAt: number;
  updatedAt: number;
}

export type RunStatus = "queued" | "running" | "done" | "failed" | "canceled";
export type NodeStatus = "waiting" | "queued" | "running" | "done" | "failed" | "skipped" | "canceled";

export interface WorkflowSummary {
  id: string;
  name: string;
  updatedAt: number;
  nodeCount: number;
  cover: string | null;
  lastRun: { id: string; status: RunStatus; total: number; done: number } | null;
}

export interface RunSummary {
  id: string;
  kind: "create" | "workflow";
  workflowId: string | null;
  name: string;
  /** 1 for a workflow's first run, 2 for the second…; null for Create runs. */
  number: number | null;
  status: RunStatus;
  total: number;
  done: number;
  progress: number;
  createdAt: number;
  startedAt: number | null;
  finishedAt: number | null;
  error: string | null;
  thumbs: string[];
  /** Up to 12 finished images, oldest first. */
  outputs: OutputImage[];
  current: { nodeId: string; nodeType?: NodeType; step: number; steps: number } | null;
}

export interface OutputImage {
  id: string;
  url: string;
  thumb: string;
  path: string;
  name: string;
  kind?: "image" | "video";
}

export interface NodeState {
  status: NodeStatus;
  progress: number;
  step: number;
  steps: number;
  error: string | null;
  outputs: OutputImage[];
  result?: string | null;
}

export interface RunDetail extends RunSummary {
  graph: Graph;
  folder: string;
  nodes: Record<string, NodeState>;
}

export interface EnhanceResult {
  prompt: string;
}

export interface CreateRequest extends GenerateSettings {
  prompt: string;
  images: string[];
  folder: string | null;
}

export interface CkeyTtsConfig {
  baseUrl: string;
  configured: boolean;
  apiKeyPreview: string;
  model: string;
  voice: string;
  models: string[];
}

export interface Video3DPresetsResponse {
  presets: Video3DPreset[];
  voices: Video3DVoiceOption[];
  ttsConfig?: CkeyTtsConfig;
  bgmOptions: { id: Video3DBgm; label: string }[];
  ttsAvailable: boolean;
  playwrightAvailable: boolean;
  ffmpegAvailable: boolean;
}

// ---- transport ----
export class ApiError extends Error {}

async function request<T>(method: string, url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const init: RequestInit = { method, signal };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    init.headers = { "Content-Type": "application/json" };
  }
  const res = await fetch(url, init);
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (data?.error) message = data.error;
    } catch {
      /* keep the status text */
    }
    throw new ApiError(message);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const q = (params: Record<string, string | number | undefined>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined) s.set(k, String(v));
  return s.toString();
};

export const api = {
  status: () => request<Status>("GET", "/api/status"),
  settings: () => request<SettingsResponse>("GET", "/api/settings"),
  saveSettings: (patch: { defaultFolder?: string; provider?: ProviderSettingsPatch }) =>
    request<SettingsResponse>("PUT", "/api/settings", patch),
  listProviderModels: (override?: {
    kind?: EndpointKind;
    copyKeyFrom?: EndpointKind;
    providerMode?: ProviderMode;
    apiBase?: string;
    apiKey?: string;
  }) => request<ProviderModels>("POST", "/api/provider/models", override ?? {}),
  testProvider: (kind: "text" | "image" = "text") =>
    request<ProviderTestResult>("POST", "/api/provider/test", { kind }),

  listDir: (path?: string) => request<FsListing>("GET", `/api/fs?${q({ path })}`),
  makeDir: (parent: string, name: string) => request<{ path: string }>("POST", "/api/fs/folder", { parent, name }),

  folders: () => request<Folder[]>("GET", "/api/folders"),
  addFolder: (path: string, pinned?: boolean) => request<Folder>("POST", "/api/folders", { path, pinned }),
  updateFolder: (id: string, patch: { pinned?: boolean; name?: string }) => request<Folder>("PATCH", `/api/folders/${id}`, patch),
  forgetFolder: (id: string) => request<void>("DELETE", `/api/folders/${id}`),
  folderImages: (path: string, offset = 0, limit = 120) =>
    request<{ items: FolderImage[]; total: number }>("GET", `/api/folders/images?${q({ path, offset, limit })}`),
  /** Deletes an image into the app's own trash (kept 30 days); `restore` puts it back. */
  trash: (path: string) => request<{ id: string }>("POST", "/api/files/trash", { path }),
  restore: (id: string) => request<{ path: string }>("POST", "/api/files/restore", { id }),
  fileInfo: (path: string) => request<FileInfo>("GET", `/api/files/info?${q({ path })}`),

  upload: (files: File[] | Blob[], meta?: Record<string, unknown>) => {
    const form = new FormData();
    files.forEach((f, i) => form.append("files", f, f instanceof File ? f.name : `image-${i}.png`));
    if (meta) form.append("meta", JSON.stringify(meta));
    return request<Asset[]>("POST", "/api/assets/upload", form);
  },
  assetFromPath: (path: string) => request<Asset>("POST", "/api/assets/from-path", { path }),
  asset: (id: string) => request<Asset>("GET", `/api/assets/${id}`),

  create: (req: CreateRequest) => request<{ runId: string }>("POST", "/api/create", req),
  removeBackground: (asset: string, folder: string | null, quality?: Quality) =>
    request<{ runId: string }>("POST", "/api/remove-background", { asset, folder, quality }),
  enhance: (prompt: string, images: string[], signal?: AbortSignal) =>
    request<EnhanceResult>("POST", "/api/enhance", { prompt, images }, signal),

  workflows: () => request<WorkflowSummary[]>("GET", "/api/workflows"),
  createWorkflow: (body: { name?: string; graph?: Graph; folder?: string | null; starter?: "blank" | "combine" | "cutout" | "social_set" | "video_3d" }) =>
    request<Workflow>("POST", "/api/workflows", body),
  workflow: (id: string) => request<Workflow>("GET", `/api/workflows/${id}`),
  saveWorkflow: (id: string, patch: { name?: string; graph?: Graph; folder?: string | null }) =>
    request<Workflow>("PUT", `/api/workflows/${id}`, patch),
  deleteWorkflow: (id: string) => request<void>("DELETE", `/api/workflows/${id}`),
  duplicateWorkflow: (id: string) => request<Workflow>("POST", `/api/workflows/${id}/duplicate`),
  exportWorkflow: (id: string) => request<Record<string, unknown>>("GET", `/api/workflows/${id}/export`),
  importWorkflow: (data: unknown) => request<Workflow>("POST", "/api/workflows/import", data),
  runWorkflow: (id: string) => request<{ runId: string }>("POST", `/api/workflows/${id}/run`),

  runs: (limit = 60) => request<RunSummary[]>("GET", `/api/runs?${q({ limit })}`),
  run: (id: string) => request<RunDetail>("GET", `/api/runs/${id}`),
  cancelRun: (id: string) => request<void>("POST", `/api/runs/${id}/cancel`),
  /** Starts the run's own graph again: `fresh` makes every image anew; otherwise finished images are kept. */
  retryRun: (id: string, fresh = false) => request<{ runId: string }>("POST", `/api/runs/${id}/retry`, { fresh }),
  deleteRun: (id: string) => request<void>("DELETE", `/api/runs/${id}`),
  clearFinishedRuns: () => request<{ deleted: number }>("DELETE", "/api/runs"),

  video3d: {
    presets: () => request<Video3DPresetsResponse>("GET", "/api/video3d/presets"),
    ttsConfig: () => request<CkeyTtsConfig>("GET", "/api/video3d/tts-config"),
    saveTtsConfig: (body: { baseUrl?: string; apiKey?: string; model?: string; voice?: string }) =>
      request<{ config: CkeyTtsConfig; voices: Video3DVoiceOption[] }>("PUT", "/api/video3d/tts-config", body),
    loadTtsModels: (body: { baseUrl?: string; apiKey?: string }) =>
      request<{ models: string[]; allModels: string[]; total: number; config: CkeyTtsConfig; voices: Video3DVoiceOption[] }>(
        "POST",
        "/api/video3d/tts-models",
        body,
      ),
    previewVoice: async (body: { voice: string; rate?: string; text?: string }): Promise<Blob> => {
      const res = await fetch("/api/video3d/tts-preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        let message = `${res.status} ${res.statusText}`;
        try {
          const data = await res.json();
          if (data?.error) message = data.error;
        } catch {
          /* keep status text */
        }
        throw new ApiError(message);
      }
      return await res.blob();
    },
    list: () => request<Video3DProject[]>("GET", "/api/video3d"),
    create: (body: {
      name?: string;
      idea?: string;
      style?: Video3DStyle;
      aspect?: Video3DAspect;
      duration?: number;
      fps?: number;
      assets?: string[];
      voice?: string;
      voiceRate?: string;
      bgm?: Video3DBgm;
      hud?: boolean;
      captions?: boolean;
      folder?: string | null;
    }) => request<Video3DProject>("POST", "/api/video3d", body),
    get: (id: string) => request<Video3DProject>("GET", `/api/video3d/${id}`),
    patch: (
      id: string,
      body: Partial<{
        name: string;
        idea: string;
        style: Video3DStyle;
        aspect: Video3DAspect;
        duration: number;
        fps: number;
        assets: string[];
        script: Video3DScene[];
        sceneCode: string;
        audioAsset: string | null;
        voice: string;
        voiceRate: string;
        bgm: Video3DBgm;
        hud: boolean;
        captions: boolean;
        folder: string | null;
      }>,
    ) => request<Video3DProject>("PATCH", `/api/video3d/${id}`, body),
    delete: (id: string, deleteVideo = false) =>
      request<void>("DELETE", `/api/video3d/${id}${deleteVideo ? "?delete_video=true" : ""}`),
    generateScript: (id: string) => request<Video3DProject>("POST", `/api/video3d/${id}/script`),
    uploadAudio: (id: string, file: File) => {
      const form = new FormData();
      form.append("file", file);
      return request<Video3DProject>("POST", `/api/video3d/${id}/audio`, form);
    },
    generateScene: (id: string, codeOverride?: string) =>
      request<Video3DProject>("POST", `/api/video3d/${id}/generate`, codeOverride ? { codeOverride } : {}),
    render: (id: string) => request<Video3DProject>("POST", `/api/video3d/${id}/render`),
  },
};

export const fileUrl = (path: string) => `/api/file?${q({ path })}`;
export const thumbUrl = (path: string) => `/api/thumb?${q({ path })}`;
