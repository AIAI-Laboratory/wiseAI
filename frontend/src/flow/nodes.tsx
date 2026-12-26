// Node cards for the workflow canvas, used by the editor and the read-only run view.
import "@xyflow/react/dist/style.css";
import { createContext, memo, useContext, useRef, useState, type DragEvent, type ReactNode } from "react";
import { Handle, NodeResizer, Position, useEdges, useNodes, type NodeProps } from "@xyflow/react";
import { AlertCircle, Check, Clapperboard, Clock, ImagePlus, MessageSquareText, Package, Plus, Scissors, Sparkles, StickyNote, UserRound, Wand2, X } from "lucide-react";
import type { Asset, NodeState, NoteColor } from "../lib/api";
import { usePreview } from "../lib/events";
import { uploadImages } from "../components/composer/ImageStrip";
import { stepLabel } from "../components/media/ImageCard";
import { Lightbox } from "../components/media/Lightbox";
import { ProgressRing, Spinner, cx, toast } from "../components/ui";
import { rememberAsset, useAsset } from "./assets";
import {
  IMAGE_CHROME,
  MAX_KOL_ASSETS,
  MAX_PRODUCT_ASSETS,
  NOTE_COLORS,
  imageBoxSize,
  inheritedRefIds,
  nodeTitle,
  refBreakdown,
  type FlowNode,
  type GenerateFlowNode,
  type ImageFlowNode,
  type KolFlowNode,
  type NoteFlowNode,
  type ProductFlowNode,
  type PromptPlanFlowNode,
  type RemoveBgFlowNode,
  type Video3DFlowNode,
} from "./graph";
import s from "./flow.module.css";

export interface FlowContextValue {
  readOnly: boolean;
  /** The run whose states are shown on the nodes (latest run in the editor, the run in the run view). */
  runId: string | null;
  states: Record<string, NodeState> | null;
  /** Show finished/queued rings too (run view); the editor only highlights running and failed nodes. */
  showAllStates: boolean;
  onImageAsset?: (nodeId: string, asset: Asset) => void;
  onMultiRefAssets?: (nodeId: string, assets: string[]) => void;
  onOpenOutputs?: (nodeId: string) => void;
  onNoteChange?: (nodeId: string, patch: { text?: string; color?: NoteColor }) => void;
  onPromptChange?: (nodeId: string, prompt: string) => void;
}

export const FlowContext = createContext<FlowContextValue>({ readOnly: false, runId: null, states: null, showAllStates: false });

function useNodeRun(id: string) {
  const ctx = useContext(FlowContext);
  const state = ctx.states?.[id];
  const preview = usePreview(ctx.runId ?? undefined, id);
  return { ctx, state, preview };
}

function statusClass(state: NodeState | undefined, all: boolean): string | undefined {
  if (!state) return undefined;
  switch (state.status) {
    case "running":
      return s.running;
    case "failed":
      return s.failedNode;
    case "done":
      return all ? s.doneNode : undefined;
    case "queued":
      return all ? s.queuedNode : undefined;
    case "skipped":
    case "canceled":
      return all ? s.skippedNode : undefined;
    default:
      return undefined;
  }
}

interface CardProps {
  id: string;
  type: string;
  selected: boolean;
  icon: ReactNode;
  input?: boolean;
  output?: boolean;
  state?: NodeState;
  /** Card width in pixels; cards without one keep the standard width. */
  width?: number;
  children: ReactNode;
}

function NodeCard({ id, type, selected, icon, input, output, state, width, children }: CardProps) {
  const { ctx } = useNodeRun(id);
  const nodes = useNodes();
  const title = nodeTitle({ id, type }, nodes);
  return (
    <div className={cx(s.node, selected && s.selected, statusClass(state, ctx.showAllStates))} data-type={type} style={width ? { width } : undefined}>
      <div className={s.nodeHeader}>
        <span className={cx(s.nodeIcon, s[`icon_${type}`])}>{icon}</span>
        <span className={s.nodeTitle}>{title}</span>
        <StatusBadge state={state} all={ctx.showAllStates} />
      </div>
      {children}
      {input && (
        <Handle
          type="target"
          position={Position.Left}
          className={cx(s.handle, ctx.readOnly && s.handleStatic)}
          isConnectable={!ctx.readOnly}
          title={ctx.readOnly ? undefined : "Input — drag a connection here"}
        />
      )}
      {output && (
        <Handle
          type="source"
          position={Position.Right}
          className={cx(s.handle, ctx.readOnly && s.handleStatic)}
          isConnectable={!ctx.readOnly}
          title={ctx.readOnly ? undefined : "Output — drag to connect it to the next step"}
        />
      )}
    </div>
  );
}

function StatusBadge({ state, all }: { state?: NodeState; all: boolean }) {
  if (!state) return null;
  if (state.status === "running") {
    const sampling = state.steps > 0 && state.step < state.steps;
    return (
      <span className={s.badgeRunning} title={stepLabel(state.step, state.steps)}>
        <ProgressRing size={16} stroke={2.5} value={sampling ? state.step / state.steps : undefined} />
      </span>
    );
  }
  if (state.status === "failed")
    return (
      <span className={s.badgeFailed} title={state.error ?? "Failed"}>
        <AlertCircle size={15} />
      </span>
    );
  if (!all) return null;
  if (state.status === "done")
    return (
      <span className={s.badgeDone} title="Done">
        <Check size={14} />
      </span>
    );
  if (state.status === "queued" || state.status === "waiting")
    return (
      <span className={s.badgeQueued} title={state.status === "queued" ? "In queue" : "Waiting for inputs"}>
        <Clock size={14} />
      </span>
    );
  return null;
}

/**
 * The fixed-size result area of a node that makes images: placeholder, queue state,
 * live preview with its step, error, or the last result. It never changes the card's size.
 */
function Result({
  id,
  state,
  preview,
  emptyHint,
  transparent = false,
}: {
  id: string;
  state?: NodeState;
  preview?: string;
  emptyHint: ReactNode;
  transparent?: boolean;
}) {
  const { ctx } = useNodeRun(id);
  // The thumbnail of a result that was moved or deleted outside the app no longer loads.
  const [missing, setMissing] = useState<string | null>(null);
  const outputs = (state?.outputs ?? []).filter((o) => o.thumb !== missing);
  const surfaceClass = transparent ? "checker" : s.resultOpaque;
  if (state?.status === "running")
    return (
      <div className={cx(s.result, surfaceClass)}>
        {preview ? (
          <img src={preview} alt="" className={s.previewImg} />
        ) : (
          <div className={s.resultHint}>
            <ProgressRing size={18} stroke={2.5} value={state.steps && state.step < state.steps ? state.step / state.steps : undefined} />
            {stepLabel(state.step, state.steps)}
          </div>
        )}
        {preview && <span className={s.stepPill}>{stepLabel(state.step, state.steps)}</span>}
      </div>
    );
  if (state?.status === "failed")
    return (
      <div className={cx(s.result, s.resultError)} title={state.error ?? undefined}>
        <AlertCircle size={16} />
        <span>{state.error || "This step failed."}</span>
      </div>
    );
  if (outputs.length)
    return (
      <button type="button" className={cx(s.result, s.resultButton, surfaceClass, "nodrag")} onClick={() => ctx.onOpenOutputs?.(id)} title="Open result (arrows switch between all outputs)">
        <img src={outputs[0].thumb} alt="Result" onError={() => setMissing(outputs[0].thumb)} />
        {outputs.length > 1 && <span className={s.morePill}>+{outputs.length - 1}</span>}
      </button>
    );
  const text =
    state?.status === "skipped"
      ? "Skipped — an input failed"
      : state?.status === "canceled"
        ? "Canceled"
        : state?.status === "queued"
          ? "In queue"
          : state?.status === "waiting"
            ? "Waiting for inputs"
            : state?.status === "done"
              ? "The result was moved or deleted"
              : emptyHint;
  return (
    <div className={cx(s.result, s.resultEmpty)}>
      {(state?.status === "queued" || state?.status === "waiting") && <Clock size={15} />}
      <span>{text}</span>
    </div>
  );
}

// ---------- Image ----------
export const ImageNode = memo(function ImageNode({ id, data, selected }: NodeProps<ImageFlowNode>) {
  const { ctx, state } = useNodeRun(id);
  const asset = useAsset(data.asset);
  const fileInput = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [viewing, setViewing] = useState(false);
  const editable = !ctx.readOnly && !!ctx.onImageAsset;
  const box = asset ? imageBoxSize(asset.width, asset.height) : null;

  async function accept(files: FileList | File[]) {
    setBusy(true);
    try {
      const [first] = await uploadImages(files);
      if (first) {
        rememberAsset(first);
        ctx.onImageAsset?.(id, first);
      } else toast("That file isn't an image", { tone: "error" });
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  const dropProps = editable
    ? {
        onDragOver: (e: DragEvent) => {
          if (!e.dataTransfer.types.includes("Files")) return;
          e.preventDefault();
          e.stopPropagation();
          setOver(true);
        },
        onDragLeave: () => setOver(false),
        onDrop: (e: DragEvent) => {
          if (!e.dataTransfer.files.length) return;
          e.preventDefault();
          e.stopPropagation();
          setOver(false);
          void accept(e.dataTransfer.files);
        },
      }
    : {};

  return (
    <NodeCard id={id} type="image" selected={selected} icon={<ImagePlus size={15} />} output state={state} width={box ? box.width + IMAGE_CHROME.width : undefined}>
      <div className={cx(s.imageBox, "checker", over && s.dropOver)} style={box ?? undefined} {...dropProps}>
        {busy ? (
          <div className={s.resultHint}>
            <Spinner /> Uploading…
          </div>
        ) : asset ? (
          <button
            type="button"
            className={cx(s.imageOpen, "nodrag")}
            onClick={(e) => {
              // Focus leaves the card, so arrow keys and Delete can't move or remove it behind the lightbox.
              e.currentTarget.blur();
              setViewing(true);
            }}
            title="View full image"
          >
            <img src={asset.thumb} alt={asset.name} draggable={false} />
          </button>
        ) : data.asset ? (
          <div className={s.resultHint}>
            <Spinner />
          </div>
        ) : editable ? (
          <button type="button" className={cx(s.dropHint, "nodrag")} onClick={() => fileInput.current?.click()}>
            <ImagePlus size={22} />
            <span>Drop an image</span>
            <span className={s.dropSub}>or click to choose</span>
          </button>
        ) : (
          <div className={s.resultHint}>No image</div>
        )}
      </div>
      <div className={s.imageMeta}>
        <span className={s.ellipsis}>{asset ? asset.name : " "}</span>
        {asset && (
          <span>
            {asset.width}×{asset.height}
          </span>
        )}
      </div>
      <input
        ref={fileInput}
        type="file"
        accept="image/*"
        hidden
        onChange={(e) => {
          if (e.target.files?.length) void accept(e.target.files);
          e.target.value = "";
        }}
      />
      {asset && viewing && (
        <Lightbox
          items={[{ url: asset.url, path: asset.path, name: asset.name }]}
          index={0}
          onIndex={(index) => setViewing(index !== null)}
        />
      )}
    </NodeCard>
  );
});

// ---------- Multi-reference (KOL / Product) ----------
function MultiRefTile({
  assetId,
  editable,
  onRemove,
  onView,
}: {
  assetId: string;
  editable: boolean;
  onRemove: () => void;
  onView: (asset: Asset) => void;
}) {
  const asset = useAsset(assetId);
  return (
    <div className={s.multiRefTile}>
      {asset ? (
        <button
          type="button"
          className={cx(s.multiRefThumbBtn, "nodrag")}
          onClick={(e) => {
            e.currentTarget.blur();
            onView(asset);
          }}
          title={asset.name}
        >
          <img src={asset.thumb} alt={asset.name} draggable={false} />
        </button>
      ) : (
        <div className={s.resultHint}>
          <Spinner size={14} />
        </div>
      )}
      {editable && (
        <button
          type="button"
          className={cx(s.multiRefRemove, "nodrag")}
          aria-label="Remove photo"
          onClick={(e) => {
            e.stopPropagation();
            onRemove();
          }}
        >
          <X size={11} />
        </button>
      )}
    </div>
  );
}

function MultiRefNode({
  id,
  type,
  selected,
  data,
  maxCount,
  roleLabel,
  emptyTitle,
  icon,
}: {
  id: string;
  type: "kol" | "product";
  selected: boolean;
  data: { assets: string[]; notes?: string };
  maxCount: number;
  roleLabel: string;
  emptyTitle: string;
  icon: ReactNode;
}) {
  const { ctx, state } = useNodeRun(id);
  const fileInput = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [viewing, setViewing] = useState<Asset | null>(null);
  const assets = (data.assets ?? []).filter(Boolean);
  const editable = !ctx.readOnly && !!ctx.onMultiRefAssets;

  async function accept(files: FileList | File[]) {
    const remaining = maxCount - assets.length;
    if (remaining <= 0) {
      toast(`${roleLabel} accepts up to ${maxCount} photos`, { tone: "error" });
      return;
    }
    setBusy(true);
    try {
      const uploaded = await uploadImages(files);
      if (!uploaded.length) {
        toast("No valid image files found", { tone: "error" });
        return;
      }
      uploaded.forEach(rememberAsset);
      const added = uploaded.slice(0, remaining).map((a) => a.id);
      if (uploaded.length > remaining) toast(`Kept first ${remaining} photo(s) (limit ${maxCount})`);
      ctx.onMultiRefAssets?.(id, [...assets, ...added]);
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  const dropProps = editable
    ? {
        onDragOver: (e: DragEvent) => {
          if (!e.dataTransfer.types.includes("Files")) return;
          e.preventDefault();
          e.stopPropagation();
          setOver(true);
        },
        onDragLeave: () => setOver(false),
        onDrop: (e: DragEvent) => {
          if (!e.dataTransfer.files.length) return;
          e.preventDefault();
          e.stopPropagation();
          setOver(false);
          void accept(e.dataTransfer.files);
        },
      }
    : {};

  return (
    <NodeCard id={id} type={type} selected={selected} icon={icon} output state={state} width={248}>
      <div className={cx(s.multiRefBox, over && s.dropOver)} {...dropProps}>
        {busy ? (
          <div className={s.resultHint}>
            <Spinner /> Uploading…
          </div>
        ) : assets.length ? (
          <div className={s.multiRefGrid}>
            {assets.map((aid, idx) => (
              <MultiRefTile
                key={`${aid}-${idx}`}
                assetId={aid}
                editable={editable}
                onRemove={() => ctx.onMultiRefAssets?.(id, assets.filter((_, i) => i !== idx))}
                onView={(asset) => setViewing(asset)}
              />
            ))}
            {editable && assets.length < maxCount && (
              <button type="button" className={cx(s.multiRefAddTile, "nodrag")} onClick={() => fileInput.current?.click()} title="Add more photos">
                <Plus size={16} />
                <span>Add</span>
              </button>
            )}
          </div>
        ) : editable ? (
          <button type="button" className={cx(s.dropHint, "nodrag")} onClick={() => fileInput.current?.click()}>
            {icon}
            <span>{emptyTitle}</span>
            <span className={s.dropSub}>Optional · click or drag</span>
          </button>
        ) : (
          <div className={s.resultHint}>No photos</div>
        )}
      </div>
      <div className={s.miniChips}>
        <span className={cx(s.mini, assets.length > 0 && s.miniAccent)}>
          {assets.length}/{maxCount} photos
        </span>
      </div>
      {data.notes?.trim() && <p className={s.multiRefNotes}>{data.notes}</p>}
      <input
        ref={fileInput}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={(e) => {
          if (e.target.files?.length) void accept(e.target.files);
          e.target.value = "";
        }}
      />
      {viewing && (
        <Lightbox items={[{ url: viewing.url, path: viewing.path, name: viewing.name }]} index={0} onIndex={(index) => index === null && setViewing(null)} />
      )}
    </NodeCard>
  );
}

export const KolNode = memo(function KolNode({ id, data, selected }: NodeProps<KolFlowNode>) {
  return (
    <MultiRefNode
      id={id}
      type="kol"
      selected={selected}
      data={data}
      maxCount={MAX_KOL_ASSETS}
      roleLabel="KOL"
      emptyTitle={`Drop KOL photos (1–${MAX_KOL_ASSETS})`}
      icon={<UserRound size={15} />}
    />
  );
});

export const ProductNode = memo(function ProductNode({ id, data, selected }: NodeProps<ProductFlowNode>) {
  return (
    <MultiRefNode
      id={id}
      type="product"
      selected={selected}
      data={data}
      maxCount={MAX_PRODUCT_ASSETS}
      roleLabel="Product"
      emptyTitle={`Drop product photos (1–${MAX_PRODUCT_ASSETS})`}
      icon={<Package size={15} />}
    />
  );
});

// ---------- Generate ----------
function aspectLabel(data: GenerateFlowNode["data"], hasAnyRef: boolean): string {
  switch (data.aspect) {
    case "auto":
      return hasAnyRef ? "Match 1" : "1:1";
    case "16:9":
      return "Banner 16:9";
    case "1:1":
      return "Square 1:1";
    case "9:16":
      return "Story 9:16";
    case "4:5":
      return "Portrait 4:5";
    case "3:4":
      return "Portrait 3:4";
    default:
      return data.aspect;
  }
}

export const GenerateNode = memo(function GenerateNode({ id, data, selected }: NodeProps<GenerateFlowNode>) {
  const { state, preview } = useNodeRun(id);
  const nodes = useNodes() as FlowNode[];
  const edges = useEdges();
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const promptEdge = edges.find((e) => e.target === id && byId.get(e.source)?.type === "promptPlan");
  const promptSlot = promptEdge ? /^p(\d+)$/i.exec((promptEdge.sourceHandle ?? "").trim())?.[1] : undefined;
  const hasPromptSource = !!promptEdge;
  const inherited = inheritedRefIds(id, nodes, edges);
  const allRefIds = Array.from(new Set([...inherited, ...data.inputs]));
  const refs = refBreakdown(allRefIds, byId);
  return (
    <NodeCard id={id} type="generate" selected={selected} icon={<Sparkles size={15} />} input output state={state}>
      {data.prompt.trim() ? (
        <p className={s.prompt}>{data.prompt}</p>
      ) : !hasPromptSource ? (
        <p className={cx(s.prompt, s.promptMissing)}>
          <AlertCircle size={14} /> Add a prompt
        </p>
      ) : null}
      <div className={cx(s.miniChips, !data.prompt.trim() && hasPromptSource && s.miniChipsCompact)}>
        {!data.prompt.trim() && hasPromptSource && (
          <span className={cx(s.mini, s.miniAccent)} title="Receives prompt from Prompt node">
            <MessageSquareText size={11} /> {promptSlot ? `Prompt ${promptSlot}` : "Prompt"}
          </span>
        )}
        <span className={s.mini}>{aspectLabel(data, allRefIds.length > 0)}</span>
        <span className={s.mini}>{data.size === "2k" ? "2K" : "1K"}</span>
        {data.count > 1 && <span className={s.mini}>×{data.count}</span>}
        {data.transparent && <span className={s.mini}>Transparent</span>}
        {data.autoImprove && (
          <span className={cx(s.mini, s.miniAccent)}>
            <Wand2 size={11} /> Auto
          </span>
        )}
        {refs.kol > 0 && <span className={cx(s.mini, s.miniKol)}>{refs.kol} KOL</span>}
        {refs.product > 0 && <span className={cx(s.mini, s.miniProduct)}>{refs.product} Product</span>}
        {refs.other > 0 && <span className={cx(s.mini, s.miniAccent)}>{refs.other === 1 ? "1 ref" : `${refs.other} refs`}</span>}
      </div>
      <Result id={id} state={state} preview={preview} emptyHint="The result appears here" transparent={data.transparent} />
    </NodeCard>
  );
});

// ---------- LLM Prompt ----------
function promptCountFromResult(raw: string | null | undefined): number {
  if (!raw) return 0;
  try {
    const parsed = JSON.parse(raw) as { prompts?: unknown };
    return Array.isArray(parsed.prompts) ? parsed.prompts.length : 0;
  } catch {
    return 0;
  }
}

export const PromptPlanNode = memo(function PromptPlanNode({ id, data, selected }: NodeProps<PromptPlanFlowNode>) {
  const { ctx, state } = useNodeRun(id);
  const nodes = useNodes() as FlowNode[];
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const refs = refBreakdown(data.inputs, byId);
  const count = Math.max(1, Math.min(6, Number(data.count) || 5));
  const readyCount = promptCountFromResult(state?.result);
  const slots = Array.from({ length: count }, (_, idx) => idx + 1);
  const editable = !ctx.readOnly && !!ctx.onPromptChange;
  return (
    <NodeCard id={id} type="promptPlan" selected={selected} icon={<MessageSquareText size={15} />} input state={state} width={284}>
      {editable ? (
        <textarea
          className={cx(s.inlinePrompt, "nodrag", "nowheel")}
          rows={3}
          value={data.prompt}
          placeholder="Enter master prompt / blueprint…"
          aria-label="Master prompt"
          onChange={(e) => ctx.onPromptChange?.(id, e.target.value)}
        />
      ) : data.prompt.trim() ? (
        <p className={s.prompt}>{data.prompt}</p>
      ) : (
        <p className={cx(s.prompt, s.promptMissing)}>
          <AlertCircle size={14} /> Add master prompt
        </p>
      )}
      <div className={s.miniChips}>
        <span className={cx(s.mini, s.miniAccent)}>{count === 1 ? "×1 prompt" : `×${count} prompts`}</span>
        {refs.kol > 0 && <span className={cx(s.mini, s.miniKol)}>{refs.kol} KOL</span>}
        {refs.product > 0 && <span className={cx(s.mini, s.miniProduct)}>{refs.product} Product</span>}
        {refs.other > 0 && <span className={cx(s.mini, s.miniAccent)}>{refs.other === 1 ? "1 ref" : `${refs.other} refs`}</span>}
        {readyCount > 0 && <span className={cx(s.mini, s.miniDone)}>{readyCount} ready</span>}
      </div>
      <div className={s.promptSlots}>
        {slots.map((slot) => (
          <div key={slot} className={s.promptSlotRow}>
            <span>Prompt {slot}</span>
            <Handle
              id={`p${slot}`}
              type="source"
              position={Position.Right}
              className={cx(s.handle, s.handlePrompt, ctx.readOnly && s.handleStatic)}
              isConnectable={!ctx.readOnly}
              title={ctx.readOnly ? undefined : `Connect Prompt ${slot} to a Generate node`}
            />
          </div>
        ))}
      </div>
      {state?.status === "failed" && state.error && (
        <div className={s.promptPlanError} title={state.error}>
          <AlertCircle size={14} />
          <span>{state.error}</span>
        </div>
      )}
    </NodeCard>
  );
});

// ---------- Remove background ----------
export const RemoveBackgroundNode = memo(function RemoveBackgroundNode({ id, selected }: NodeProps<RemoveBgFlowNode>) {
  const { state, preview } = useNodeRun(id);
  return (
    <NodeCard id={id} type="removeBackground" selected={selected} icon={<Scissors size={15} />} input output state={state}>
      <Result id={id} state={state} preview={preview} emptyHint="Cuts out the subject into a transparent PNG" transparent />
    </NodeCard>
  );
});

// ---------- Note ----------
const NOTE_LABEL: Record<NoteColor, string> = { yellow: "Yellow", blue: "Blue", green: "Green", pink: "Pink", gray: "Gray" };

/** A sticky note: never runs, no connections. Type in it, pick a colour, drag a corner to resize. */
export const NoteNode = memo(function NoteNode({ id, data, selected }: NodeProps<NoteFlowNode>) {
  const ctx = useContext(FlowContext);
  const editable = !ctx.readOnly && !!ctx.onNoteChange;
  return (
    <div className={cx(s.note, s[`note_${data.color}`], selected && editable && s.noteSelected)} data-type="note">
      {editable && (
        <NodeResizer
          isVisible={selected}
          minWidth={160}
          minHeight={96}
          lineClassName={s.resizeLine}
          handleClassName={s.resizeHandle}
        />
      )}
      <div className={s.noteHeader} title={editable ? "Drag to move" : undefined}>
        <StickyNote size={13} />
        <span className={s.noteLabel}>Note</span>
        {editable && selected && (
          <span className={cx(s.swatches, "nodrag")} role="radiogroup" aria-label="Note colour">
            {NOTE_COLORS.map((c) => (
              <button
                key={c}
                type="button"
                role="radio"
                aria-checked={data.color === c}
                aria-label={NOTE_LABEL[c]}
                title={NOTE_LABEL[c]}
                className={cx(s.swatch, s[`note_${c}`], data.color === c && s.swatchOn)}
                onClick={() => ctx.onNoteChange?.(id, { color: c })}
              />
            ))}
          </span>
        )}
      </div>
      {editable ? (
        <textarea
          className={cx(s.noteText, "nodrag", "nowheel")}
          value={data.text}
          placeholder="Write a note…"
          aria-label="Note text"
          onChange={(e) => ctx.onNoteChange?.(id, { text: e.target.value })}
        />
      ) : (
        <div className={cx(s.noteText, s.noteRead, "nowheel")}>{data.text || <span className={s.noteEmpty}>Empty note</span>}</div>
      )}
    </div>
  );
});

// ---------- 3D Studio Motion Video ----------
const VIDEO_STYLE_LABEL: Record<string, string> = {
  editorial: "3D Studio Motion",
  hybrid: "3D Studio Motion",
  stickman_light: "3D Studio Motion",
};

export const Video3DNode = memo(function Video3DNode({ id, data, selected }: NodeProps<Video3DFlowNode>) {
  const { ctx, state } = useNodeRun(id);
  const edges = useEdges();
  const refCount = edges.filter((e) => e.target === id).length;
  let parsedResult: { projectId?: string; videoUrl?: string; thumbUrl?: string } | null = null;
  if (state?.result) {
    try {
      parsedResult = JSON.parse(state.result);
    } catch {
      parsedResult = null;
    }
  }
  const videoUrl = parsedResult?.videoUrl ?? state?.outputs.find((o) => o.kind === "video")?.url ?? null;

  return (
    <NodeCard id={id} type="video3d" selected={selected} icon={<Clapperboard size={15} />} input state={state}>
      <div className={s.chips}>
        <span className={s.chip}>{VIDEO_STYLE_LABEL[data.style] ?? "3D Studio Motion"}</span>
        <span className={s.chip}>{data.aspect}</span>
        <span className={s.chip}>{data.duration}s</span>
        {refCount > 0 && <span className={s.chip}>{refCount} in</span>}
      </div>
      {data.prompt?.trim() && (
        <div className={s.muted} style={{ fontSize: 12, lineHeight: 1.35, marginTop: 6, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
          {data.prompt}
        </div>
      )}
      <div className={s.result} style={{ marginTop: 8, overflow: "hidden" }}>
        {videoUrl ? (
          <video src={videoUrl} controls muted loop style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }} />
        ) : state?.status === "running" ? (
          <div className={s.resultHint}>
            <ProgressRing size={20} stroke={2.5} value={state.progress || undefined} />
            <span>Rendering… {Math.round((state.progress || 0) * 100)}%</span>
          </div>
        ) : state?.status === "failed" ? (
          <div className={s.resultError}>
            <AlertCircle size={15} />
            <span>{state.error || "3D render failed"}</span>
          </div>
        ) : (
          <div className={s.resultHint}>
            <Clapperboard size={16} aria-hidden="true" />
            <span>{ctx.readOnly ? "No video" : "3D Canvas + FFmpeg"}</span>
          </div>
        )}
      </div>
      {parsedResult?.projectId && (
        <a
          href={`/video3d/${parsedResult.projectId}`}
          className="nodrag"
          style={{ display: "inline-block", marginTop: 6, fontSize: 11, fontWeight: 600, color: "var(--accent-soft-text)", textDecoration: "none" }}
        >
          Open in 3D Studio →
        </a>
      )}
    </NodeCard>
  );
});

/** Stable node-type map for <ReactFlow nodeTypes>. */
export const nodeTypes = {
  image: ImageNode,
  kol: KolNode,
  product: ProductNode,
  generate: GenerateNode,
  removeBackground: RemoveBackgroundNode,
  promptPlan: PromptPlanNode,
  video3d: Video3DNode,
  note: NoteNode,
};
