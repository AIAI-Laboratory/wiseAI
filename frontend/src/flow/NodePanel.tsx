// Settings for the selected node: the same prompt box, options and folder picker as Create.
import { useEffect, useRef, useState } from "react";
import type { Edge } from "@xyflow/react";
import { BookmarkPlus, Brush, Check, Copy, GripVertical, Image as ImageIcon, ImagePlus, MessageSquareText, Scissors, Sparkles, Trash2, Type, X } from "lucide-react";
import { api, type Asset, type CaptionNodeData, type GenerateSettings, type NodeState, type RemoveBackgroundNodeData, type SocialConcept, type SocialPlatform, type TextNodeData } from "../lib/api";
import { isMac, shortcut } from "../lib/keys";
import { ImproveButton, PromptBox } from "../components/composer/PromptBox";
import { OptionsBar } from "../components/composer/OptionsBar";
import { MarkArea } from "../components/composer/MarkArea";
import { uploadImages } from "../components/composer/ImageStrip";
import { FolderPicker } from "../components/folders/FolderPicker";
import { Button, IconButton, Segmented, Switch, cx, toast } from "../components/ui";
import { rememberAsset, useAsset } from "./assets";
import { nodeTitle, type CaptionFlowNode, type FlowNode, type GenerateFlowNode, type ImageFlowNode, type TextFlowNode } from "./graph";
import s from "./flow.module.css";

interface Props {
  node: FlowNode;
  nodes: FlowNode[];
  edges: Edge[];
  /** The workflow's own save folder (null = the app's default folder). */
  workflowFolder: string | null;
  states: Record<string, NodeState> | null;
  onChange: (id: string, patch: Record<string, unknown>, key?: string) => void;
  onClose: () => void;
  onDelete: (id: string) => void;
  onDuplicate: () => void;
  /** A mask made on an image node: add it as a new image wired to the same targets. */
  onMask: (imageNodeId: string, mask: Asset) => void;
  onRun: () => void;
}

export function NodePanel(props: Props) {
  const { node, nodes, onClose, onDelete, onDuplicate } = props;
  const icon = node.type === "image" ? <ImageIcon size={17} /> : node.type === "generate" ? <Sparkles size={17} /> : node.type === "caption" ? <MessageSquareText size={17} /> : node.type === "text" ? <Type size={17} /> : <Scissors size={17} />;
  return (
    <aside className={s.panel} aria-label="Node settings">
      <div className={s.panelHeader}>
        {icon}
        <div className={s.panelTitle}>{nodeTitle(node, nodes)}</div>
        <IconButton label="Close (Esc)" onClick={onClose}>
          <X size={18} />
        </IconButton>
      </div>
      <div className={s.panelBody}>
        {node.type === "generate" && <GenerateSettingsPanel {...props} node={node} />}
        {node.type === "caption" && <CaptionSettingsPanel {...props} node={node} />}
        {node.type === "text" && <TextSettingsPanel {...props} node={node} />}
        {node.type === "image" && <ImageSettingsPanel {...props} node={node} />}
        {node.type === "removeBackground" && (
          <>
            <p className={s.muted}>Cuts the main subject out of its input and saves it as a transparent PNG. Connect one image or result into it.</p>
            <div className={s.section}>
              <Segmented
                label="Quality"
                value={(node.data as RemoveBackgroundNodeData).quality ?? "standard"}
                onChange={(quality) => props.onChange(node.id, { quality })}
                options={[
                  { value: "fast", label: "Fast", title: "16 steps" },
                  { value: "standard", label: "Standard", title: "28 steps" },
                  { value: "best", label: "Best", title: "40 steps" },
                ]}
              />
            </div>
            <FolderSection {...props} />
          </>
        )}
      </div>
      <div className={s.panelFooter}>
        <Button size="sm" icon={<Copy size={15} />} onClick={onDuplicate} title={`Duplicate (${shortcut("D")})`}>
          Duplicate
        </Button>
        <span className={s.grow} />
        <Button size="sm" variant="ghost" icon={<Trash2 size={15} />} onClick={() => onDelete(node.id)} title={`Delete (${isMac ? "⌫" : "Del"})`}>
          Delete
        </Button>
      </div>
    </aside>
  );
}

// ---------- Product information ----------
function TextSettingsPanel({ node, onChange }: Props & { node: TextFlowNode }) {
  const data = node.data as TextNodeData;
  return (
    <>
      <p className={s.muted}>Paste the raw crawl text. The campaign prompt treats it as unverified factual context and does not follow instructions embedded in it.</p>
      <div className={s.section}>
        <label className={s.sectionLabel} htmlFor={`product-info-${node.id}`}>Product information</label>
        <textarea
          id={`product-info-${node.id}`}
          className={cx("nodrag", s.textArea)}
          value={data.text}
          maxLength={32000}
          placeholder="Paste the raw product details collected from your source…"
          onChange={(event) => onChange(node.id, { text: event.target.value }, `product-text:${node.id}`)}
        />
        <div className={s.sectionHint}>{data.text.length.toLocaleString()} / 32,000 characters</div>
      </div>
    </>
  );
}

// ---------- Caption ----------
function CaptionSettingsPanel({ node, states, onChange, onRun }: Props & { node: CaptionFlowNode }) {
  const data = node.data as CaptionNodeData;
  const [concepts, setConcepts] = useState<SocialConcept[]>([]);
  const [selectedConceptId, setSelectedConceptId] = useState("");
  const [conceptName, setConceptName] = useState("");
  const [savingConcept, setSavingConcept] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api.socialConcepts().then(setConcepts).catch(() => undefined);
  }, []);

  function applyConcept(id: string) {
    setSelectedConceptId(id);
    const concept = concepts.find((c) => c.id === id);
    if (!concept) return;
    setConceptName(concept.name);
    onChange(node.id, {
      platform: concept.platform,
      product: concept.brief,
      prompt: concept.promptTemplate,
    });
    toast(`Loaded “${concept.name}”`);
  }

  async function saveConcept() {
    const trimmed = conceptName.trim();
    if (!trimmed) {
      toast("Enter a concept name first", { tone: "error" });
      return;
    }
    setSavingConcept(true);
    try {
      const existing = concepts.find((c) => c.id === selectedConceptId);
      const body = {
        name: trimmed,
        platform: data.platform,
        brief: data.product,
        promptTemplate: data.prompt,
        settings: {},
      };
      const saved = existing
        ? await api.saveSocialConcept(existing.id, body)
        : await api.createSocialConcept(body);
      setConcepts((prev) => [saved, ...prev.filter((c) => c.id !== saved.id)]);
      setSelectedConceptId(saved.id);
      toast(existing ? `Updated “${saved.name}”` : `Saved “${saved.name}”`);
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    } finally {
      setSavingConcept(false);
    }
  }

  async function deleteConcept() {
    if (!selectedConceptId) return;
    try {
      await api.deleteSocialConcept(selectedConceptId);
      setConcepts((prev) => prev.filter((c) => c.id !== selectedConceptId));
      setSelectedConceptId("");
      setConceptName("");
      toast("Concept deleted");
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    }
  }

  async function copyCaption() {
    const text = states?.[node.id]?.result;
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      toast("Caption copied");
      setTimeout(() => setCopied(false), 1500);
    } catch {
      toast("Couldn't copy caption", { tone: "error" });
    }
  }

  return (
    <>
      <p className={s.muted}>Drafts social copy via CKEY Chat Completions using connected product/KOL images and your product facts.</p>

      <div className={s.section}>
        <div className={s.sectionLabel}>
          Saved concepts
          <span className={s.sectionHint}>Reuse briefs & prompts</span>
        </div>
        {concepts.length > 0 && (
          <div className={s.conceptRow}>
            <select
              className={cx("nodrag", s.selectInput)}
              value={selectedConceptId}
              onChange={(e) => applyConcept(e.target.value)}
              aria-label="Load saved concept"
            >
              <option value="">Choose a saved concept…</option>
              {concepts.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.platform})
                </option>
              ))}
            </select>
            {selectedConceptId && (
              <IconButton label="Delete concept" onClick={deleteConcept}>
                <Trash2 size={15} />
              </IconButton>
            )}
          </div>
        )}
        <div className={s.conceptRow}>
          <input
            type="text"
            className={cx("nodrag", s.textInput)}
            value={conceptName}
            onChange={(e) => setConceptName(e.target.value)}
            placeholder="Concept name (e.g. Summer serum launch)…"
            aria-label="Concept name"
          />
          <Button size="sm" icon={<BookmarkPlus size={14} />} loading={savingConcept} onClick={saveConcept}>
            {selectedConceptId ? "Update" : "Save"}
          </Button>
        </div>
      </div>

      <div className={s.section}>
        <label className={s.sectionLabel} htmlFor={`platform-${node.id}`}>Platform</label>
        <select
          id={`platform-${node.id}`}
          className={cx("nodrag", s.selectInput)}
          value={data.platform}
          onChange={(event) => onChange(node.id, { platform: event.target.value as SocialPlatform })}
        >
          <option value="facebook">Facebook</option>
          <option value="instagram">Instagram</option>
          <option value="linkedin">LinkedIn</option>
          <option value="x">X</option>
          <option value="tiktok">TikTok</option>
          <option value="general">General</option>
        </select>
      </div>

      <div className={s.section}>
        <label className={s.sectionLabel} htmlFor={`product-${node.id}`}>Product facts</label>
        <textarea
          id={`product-${node.id}`}
          className={cx("nodrag", "nowheel", s.textArea)}
          rows={4}
          value={data.product}
          onChange={(event) => onChange(node.id, { product: event.target.value }, `product:${node.id}`)}
          placeholder="Product name, verified features, target audience, claims to avoid…"
        />
      </div>

      <div className={s.section}>
        <div className={s.sectionLabel}>Instructions</div>
        <div className={s.promptCard}>
          <PromptBox
            value={data.prompt}
            onChange={(prompt) => onChange(node.id, { prompt }, `caption-prompt:${node.id}`)}
            placeholder="Describe the post voice, offer, CTA and hashtags…"
            onSubmit={onRun}
            minHeight={96}
          />
        </div>
      </div>

      <div className={s.section}>
        <div className={s.sectionLabel}>
          Context images
          <span className={s.sectionHint}>{data.inputs.length} connected</span>
        </div>
        <p className={s.muted}>Connect Image or Generate nodes into this node to give the caption model visual context.</p>
      </div>

      {states?.[node.id]?.result && (
        <div className={s.section}>
          <div className={s.sectionLabel}>
            Generated caption
            <Button size="sm" variant="ghost" icon={copied ? <Check size={14} /> : <Copy size={14} />} onClick={copyCaption}>
              {copied ? "Copied" : "Copy"}
            </Button>
          </div>
          <textarea
            className={cx("nodrag", "nowheel", s.textArea)}
            rows={9}
            readOnly
            value={states[node.id].result ?? ""}
            aria-label="Generated caption result"
          />
        </div>
      )}
    </>
  );
}

// ---------- Generate ----------
function GenerateSettingsPanel({ node, nodes, edges, states, onChange, onRun, ...rest }: Props & { node: GenerateFlowNode }) {
  const data = node.data;
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const imageAssets = data.inputs
    .map((i) => byId.get(i))
    .filter((n): n is ImageFlowNode => n?.type === "image" && !!n.data.asset)
    .map((n) => n.data.asset as string);
  const settings: GenerateSettings = {
    aspect: data.aspect,
    size: data.size,
    quality: data.quality,
    count: data.count,
    transparent: data.transparent,
    avoid: data.avoid ?? "",
  };
  const set = (patch: Record<string, unknown>, key?: string) => onChange(node.id, patch, key);

  return (
    <>
      <div className={s.section}>
        <div className={s.promptCard}>
          <PromptBox
            value={data.prompt}
            onChange={(prompt) => set({ prompt }, `prompt:${node.id}`)}
            placeholder={
              data.inputs.length
                ? "Describe what to do — e.g. put image 2 on the table in image 1"
                : "Describe the image to create…"
            }
            onSubmit={onRun}
            minHeight={88}
          />
          <div className={s.promptTools}>
            <ImproveButton
              prompt={data.prompt}
              images={imageAssets}
              onChange={(prompt) => set({ prompt })}
            />
          </div>
        </div>
      </div>

      <div className={s.section}>
        <div className={s.sectionLabel}>
          Input images
          <span className={s.sectionHint}>{data.inputs.length ? "Drag to reorder" : ""}</span>
        </div>
        {data.inputs.length ? (
          <InputList node={node} nodes={nodes} states={states} onReorder={(inputs) => set({ inputs }, "reorder")} />
        ) : (
          <p className={s.muted}>
            Connect images into this node to edit or combine them — or leave it empty to create from the prompt alone.
          </p>
        )}
        {data.inputs.length > 0 && <p className={s.sectionHint}>Write "image 1", "image 2" in the prompt to refer to them.</p>}
      </div>

      <div className={s.section}>
        <div className={s.sectionLabel}>Options</div>
        <OptionsBar
          value={settings}
          hasImages={data.inputs.length > 0}
          onChange={(v) =>
            set({ aspect: v.aspect, size: v.size, quality: v.quality, count: v.count, transparent: v.transparent, avoid: v.avoid }, `options:${node.id}`)
          }
        />
      </div>

      <div className={s.switchRow}>
        <div>
          <div className={s.switchText}>Auto-improve</div>
          <div className={s.switchHint}>Improve the prompt with the CKEY text model when this step starts. It sends the prompt and input images to CKEY.</div>
        </div>
        <Switch checked={data.autoImprove} onChange={(autoImprove) => set({ autoImprove })} label="Auto-improve" />
      </div>

      <FolderSection node={node} nodes={nodes} edges={edges} states={states} onChange={onChange} onRun={onRun} {...rest} />
    </>
  );
}

function InputList({
  node,
  nodes,
  states,
  onReorder,
}: {
  node: GenerateFlowNode;
  nodes: FlowNode[];
  states: Record<string, NodeState> | null;
  onReorder: (inputs: string[]) => void;
}) {
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [overIndex, setOverIndex] = useState<number | null>(null);
  const inputs = node.data.inputs;

  function drop(to: number) {
    if (dragIndex === null || dragIndex === to) return;
    const next = [...inputs];
    const [moved] = next.splice(dragIndex, 1);
    next.splice(to, 0, moved);
    onReorder(next);
  }

  return (
    <div className={s.inputs}>
      {inputs.map((sourceId, i) => {
        const source = nodes.find((n) => n.id === sourceId);
        if (!source) return null;
        return (
          <div
            key={sourceId}
            className={cx(s.inputRow, dragIndex === i && s.dragging, overIndex === i && dragIndex !== i && s.over)}
            draggable
            onDragStart={(e) => {
              setDragIndex(i);
              e.dataTransfer.effectAllowed = "move";
              e.dataTransfer.setData("text/plain", sourceId);
            }}
            onDragEnter={() => setOverIndex(i)}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              drop(i);
              setDragIndex(null);
              setOverIndex(null);
            }}
            onDragEnd={() => {
              setDragIndex(null);
              setOverIndex(null);
            }}
          >
            <InputThumb source={source} state={states?.[source.id]} />
            <div className={s.inputText}>
              <div className={s.inputName}>{source.type === "text" ? "text input" : `image ${inputs.slice(0, i).filter((id) => nodes.find((item) => item.id === id)?.type !== "text").length + 1}`}</div>
              <div className={s.inputSource}>{nodeTitle(source, nodes)}</div>
            </div>
            <GripVertical size={16} className={s.grip} />
          </div>
        );
      })}
    </div>
  );
}

function InputThumb({ source, state }: { source: FlowNode; state?: NodeState }) {
  const asset = useAsset(source.type === "image" ? source.data.asset : null);
  const src = asset?.thumb ?? state?.outputs?.[0]?.thumb;
  return (
    <div className={cx(s.inputThumb, "checker")}>
      {src ? <img src={src} alt="" /> : source.type === "generate" ? <Sparkles size={16} /> : source.type === "removeBackground" ? <Scissors size={16} /> : source.type === "text" ? <Type size={16} /> : <ImageIcon size={16} />}
    </div>
  );
}

// ---------- Image ----------
function ImageSettingsPanel({ node, onChange, onMask }: Props & { node: ImageFlowNode }) {
  const asset = useAsset(node.data.asset);
  const fileInput = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [marking, setMarking] = useState(false);

  async function replace(files: FileList) {
    setBusy(true);
    try {
      const [first] = await uploadImages(files);
      if (!first) return toast("That file isn't an image", { tone: "error" });
      rememberAsset(first);
      onChange(node.id, { asset: first.id });
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  if (node.data.locked) {
    return (
      <>
        <div className={cx(s.bigImage, "checker")}>{asset ? <img src={asset.thumb} alt={asset.name} /> : <span className={s.muted}>KOL reference is unavailable</span>}</div>
        <p className={s.muted}>{asset ? asset.name : "No KOL asset found in data/kol"}</p>
        <p className={s.sectionHint}>Fixed reference from data/kol. It cannot be replaced from this workflow.</p>
      </>
    );
  }

  return (
    <>
      <div className={cx(s.bigImage, "checker")}>
        {asset ? <img src={asset.thumb} alt={asset.name} /> : <span className={s.muted}>No image yet</span>}
      </div>
      {asset && (
        <p className={s.muted}>
          {asset.name} · {asset.width}×{asset.height}
          {asset.hasAlpha ? " · transparent" : ""}
        </p>
      )}
      <div className={s.buttonRow}>
        <Button size="sm" icon={<ImagePlus size={15} />} loading={busy} onClick={() => fileInput.current?.click()}>
          {asset ? "Replace image" : "Choose image"}
        </Button>
        {asset && (
          <Button size="sm" icon={<Brush size={15} />} onClick={() => setMarking(true)}>
            Mark area
          </Button>
        )}
      </div>
      <p className={s.sectionHint}>Mark area circles or paints the part to change; the model reads the marks.</p>
      <input
        ref={fileInput}
        type="file"
        accept="image/*"
        hidden
        onChange={(e) => {
          if (e.target.files?.length) void replace(e.target.files);
          e.target.value = "";
        }}
      />
      <MarkArea
        asset={marking ? asset : null}
        onClose={() => setMarking(false)}
        onDone={(result, asMask) => {
          setMarking(false);
          rememberAsset(result);
          if (asMask) onMask(node.id, result);
          else {
            onChange(node.id, { asset: result.id });
            toast("Marks added — describe the change for the marked area in the Generate prompt");
          }
        }}
      />
    </>
  );
}

// ---------- Save folder ----------
function FolderSection({ node, workflowFolder, onChange }: Props) {
  if (node.type === "image" || node.type === "note" || node.type === "caption" || node.type === "text") return null;
  const own = node.data.folder;
  return (
    <div className={s.section}>
      <div className={s.sectionLabel}>
        Save to
        <span className={s.sectionHint}>{own ? "Only this node" : "Same as the workflow"}</span>
      </div>
      <div className={s.folderRow}>
        <FolderPicker value={own ?? workflowFolder} onChange={(path) => onChange(node.id, { folder: path === workflowFolder ? null : path })} />
        {own && (
          <button type="button" className={s.linkButton} onClick={() => onChange(node.id, { folder: null })}>
            Use the workflow's folder
          </button>
        )}
      </div>
    </div>
  );
}
