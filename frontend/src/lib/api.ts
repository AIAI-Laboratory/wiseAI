// Typed client for the Image Studio API (see docs/api.md).

export type Aspect = "auto" | "1:1" | "4:3" | "3:4" | "4:5" | "3:2" | "2:3" | "16:9" | "9:16";
export type Size = "1k" | "2k";
export type Quality = "fast" | "standard" | "best";

export interface GenerateSettings {
  aspect: Aspect;
  size: Size;
  quality: Quality;
  count: number;
  transparent: boolean;
  avoid: string;
}

export const defaultSettings: GenerateSettings = {
  aspect: "auto", size: "1k", quality: "standard", count: 5, transparent: false, avoid: "",
};

export interface Asset {
  id: string; name: string; path: string; url: string; thumb: string; width: number; height: number; hasAlpha: boolean;
}
export interface Folder {
  id: string; path: string; name: string; pinned: boolean; count: number; cover: string | null; exists: boolean; lastUsedAt: number | null;
}
export interface FsListing {
  path: string; name: string; parent: string | null; crumbs: { name: string; path: string }[];
  dirs: { name: string; path: string }[]; places: { name: string; path: string; kind: string }[];
}
export interface FolderImage { path: string; name: string; mtime: number; width: number | null; height: number | null; thumb: string; url: string; }
export interface StudioMeta {
  kind?: "generate" | "removeBackground"; prompt?: string; negative?: string; seed?: number; steps?: number; cfg?: number;
  width?: number; height?: number; sampler?: string; scheduler?: string; transparent?: boolean; avoid?: string;
  quality?: Quality; aspect?: Aspect; size?: Size; variation?: number; inputs?: string[]; model?: string; createdAt?: number;
}
export interface FileInfo { path: string; name: string; width: number; height: number; bytes: number; mtime: number; meta: StudioMeta | null; }
export interface ProviderStatus { configured: boolean; imageModel: string; imageEditModel: string; textModel: string; }
export interface Status { provider: ProviderStatus; defaultFolder: string; }

// Run snapshots preserve the graph metadata needed by the results view.
export type NodeType = "image" | "generate" | "removeBackground" | "caption";
export interface ImageNodeData { asset: string | null; }
export interface GenerateNodeData extends GenerateSettings { prompt: string; inputs: string[]; autoImprove: boolean; folder: string | null; targetSize?: string; campaignShotId?: string; campaignShotLabel?: string; campaignBrief?: string; batchBrief?: string; batchShotId?: string; batchShotLabel?: string; }
export interface RemoveBackgroundNodeData { folder: string | null; quality?: Quality; }
export interface CaptionNodeData { prompt: string; inputs: string[]; campaignContent?: boolean; contentFormat?: "blog"; }
export type NodeData = ImageNodeData | GenerateNodeData | RemoveBackgroundNodeData | CaptionNodeData;
interface PositionedGraphNode { id: string; position: { x: number; y: number }; }
export type GraphNode =
  | (PositionedGraphNode & { type: "image"; data: ImageNodeData })
  | (PositionedGraphNode & { type: "generate"; data: GenerateNodeData })
  | (PositionedGraphNode & { type: "removeBackground"; data: RemoveBackgroundNodeData })
  | (PositionedGraphNode & { type: "caption"; data: CaptionNodeData });
export interface GraphEdge { id: string; source: string; target: string; }
export interface Graph { nodes: GraphNode[]; edges: GraphEdge[]; }
export type RunStatus = "queued" | "running" | "done" | "failed" | "canceled";
export type NodeStatus = "waiting" | "queued" | "running" | "done" | "failed" | "skipped" | "canceled";
export interface OutputImage { id: string; url: string; thumb: string; path: string; name: string; }
export interface RunSummary {
  id: string; kind: string; name: string;
  status: RunStatus; total: number; done: number; progress: number; createdAt: number; startedAt: number | null;
  finishedAt: number | null; error: string | null; thumbs: string[]; outputs: OutputImage[];
  current: { nodeId: string; step: number; steps: number } | null;
}
export interface NodeState { status: NodeStatus; progress: number; step: number; steps: number; error: string | null; outputs: OutputImage[]; result?: string | null; }
export interface RunDetail extends RunSummary { graph: Graph; folder: string; nodes: Record<string, NodeState>; }
export interface EnhanceResult { prompt: string; }
export interface CreateRequest extends GenerateSettings { prompt: string; images: string[]; folder: string | null; }
export interface CampaignRequest extends CreateRequest { productText: string; }

export class ApiError extends Error {}
async function request<T>(method: string, url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const init: RequestInit = { method, signal };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) { init.body = JSON.stringify(body); init.headers = { "Content-Type": "application/json" }; }
  const res = await fetch(url, init);
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try { const data = await res.json(); if (data?.error) message = data.error; } catch { /* keep status text */ }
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
  settings: () => request<{ defaultFolder: string }>("GET", "/api/settings"),
  saveSettings: (s: { defaultFolder: string }) => request<{ defaultFolder: string }>("PUT", "/api/settings", s),
  listDir: (path?: string) => request<FsListing>("GET", `/api/fs?${q({ path })}`),
  makeDir: (parent: string, name: string) => request<{ path: string }>("POST", "/api/fs/folder", { parent, name }),
  folders: () => request<Folder[]>("GET", "/api/folders"),
  addFolder: (path: string, pinned?: boolean) => request<Folder>("POST", "/api/folders", { path, pinned }),
  updateFolder: (id: string, patch: { pinned?: boolean; name?: string }) => request<Folder>("PATCH", `/api/folders/${id}`, patch),
  forgetFolder: (id: string) => request<void>("DELETE", `/api/folders/${id}`),
  folderImages: (path: string, offset = 0, limit = 120) => request<{ items: FolderImage[]; total: number }>("GET", `/api/folders/images?${q({ path, offset, limit })}`),
  trash: (path: string) => request<{ id: string | null; deletedPaths: string[] }>("POST", "/api/files/trash", { path }),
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
  create: (req: CreateRequest) => request<{ runId: string; folder: string }>("POST", "/api/create", req),
  campaign: (req: CampaignRequest) => request<{ runId: string; folder: string }>("POST", "/api/campaign", req),
  removeBackground: (asset: string, folder: string | null, quality?: Quality) => request<{ runId: string; folder: string }>("POST", "/api/remove-background", { asset, folder, quality }),
  enhance: (prompt: string, images: string[], signal?: AbortSignal) => request<EnhanceResult>("POST", "/api/enhance", { prompt, images }, signal),
  runs: (limit = 60) => request<RunSummary[]>("GET", `/api/runs?${q({ limit })}`),
  run: (id: string) => request<RunDetail>("GET", `/api/runs/${id}`),
  cancelRun: (id: string) => request<void>("POST", `/api/runs/${id}/cancel`),
  retryRun: (id: string, fresh = false) => request<{ runId: string }>("POST", `/api/runs/${id}/retry`, { fresh }),
  deleteRun: (id: string) => request<{ trashIds: string[]; deletedPaths: string[] }>("DELETE", `/api/runs/${id}`),
};
export const fileUrl = (path: string) => `/api/file?${q({ path })}`;
export const thumbUrl = (path: string) => `/api/thumb?${q({ path })}`;
