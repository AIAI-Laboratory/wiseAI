import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  ChevronDown,
  ChevronRight,
  Clapperboard,
  Code2,
  Download,
  Film,
  KeyRound,
  LayoutList,
  Music2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Volume2,
  Wand2,
} from "lucide-react";
import {
  api,
  type Video3DAspect,
  type Video3DBgm,
  type Video3DProject,
  type Video3DScene,
  type Video3DStyle,
  type Video3DVoiceOption,
} from "../lib/api";
import { useLive, useVideo3DLive } from "../lib/events";
import { FolderPicker } from "../components/folders/FolderPicker";
import { Button, IconButton, Segmented, Spinner, cx, selectClass, textareaClass, toast } from "../components/ui";
import s from "./Video3D.module.css";

type StageTab = "video" | "preview" | "storyboard" | "code";
type PipelineStep = "script" | "build" | "render" | null;

const STATUS_LABEL: Record<Video3DProject["status"], string> = {
  draft: "Draft",
  scripting: "Writing script…",
  scripted: "Script ready",
  generating: "Building scenes…",
  ready: "Ready to render",
  rendering: "Rendering MP4…",
  done: "Ready",
  failed: "Failed",
};

const DEFAULT_VOICES: Video3DVoiceOption[] = [
  { id: "en-US-AndrewMultilingualNeural", label: "Adam Style · Nam trầm HD (Việt/Anh)", lang: "multi" },
  { id: "en-US-BrianMultilingualNeural", label: "Brian · Nam quảng cáo HD (Việt/Anh)", lang: "multi" },
  { id: "en-US-AvaMultilingualNeural", label: "Ava · Nữ TikTok HD (Việt/Anh)", lang: "multi" },
  { id: "en-US-EmmaMultilingualNeural", label: "Emma · Nữ trẻ trung HD (Việt/Anh)", lang: "multi" },
  { id: "vieneu:default", label: "VieNeu · Giọng Việt Tự Nhiên (cần VIENEU_API_KEY)", lang: "vi" },
  { id: "elevenlabs:pNInz6obpgDQGcFmaJgB", label: "ElevenLabs · Adam (cần ELEVENLABS_API_KEY)", lang: "multi" },
  { id: "none", label: "No voiceover", lang: "" },
];

const STARTER_CHIPS: { label: string; aspect: Video3DAspect; name: string; idea: string }[] = [
  {
    label: "Affiliate · Review sản phẩm",
    aspect: "9:16",
    name: "Affiliate · Máy pha cà phê mini",
    idea: "Video affiliate 30 giây review Máy pha cà phê Espresso mini cầm tay áp suất 20 bar: mở đầu sốc tiết kiệm 15 triệu/năm, cấu tạo 3 tầng nhỏ gọn, 4 lõi công nghệ, 3 bước pha trong 30 giây, so sánh cà phê quán 50k vs tự pha 5k, biểu đồ tiết kiệm và CTA gắn giỏ hàng.",
  },
  {
    label: "Giới thiệu Repo GitHub",
    aspect: "9:16",
    name: "Google Harness² · AI Agent tự nâng cấp",
    idea: "Giới thiệu rõ ràng repo https://github.com/google-research/harness2 cho người mới hiểu: Harness là gì, vòng lặp đệ quy Propose → Probe → Compose hoạt động thế nào, so sánh với cách cũ, số liệu benchmark thật và 3 điểm áp dụng.",
  },
  {
    label: "Giải thích 1% = ×37",
    aspect: "9:16",
    name: "Tại sao 1% mỗi ngày = ×37",
    idea: "Giải thích trực quan quy luật cải thiện 1% mỗi ngày trong 1 năm: 1.01^365 = 37.78 lần, so sánh với người bỏ cuộc 0.99^365 = 0.03, kèm ví dụ thực tế và 3 bước áp dụng ngay.",
  },
  {
    label: "So sánh A vs B",
    aspect: "9:16",
    name: "So sánh A vs B",
    idea: "So sánh trực quan cách làm A (thủ công chậm, tốn chi phí) vs cách làm B (tự động hóa bằng AI, nhanh hơn gấp 10 lần), có bảng so sánh, số liệu minh họa và kết luận rõ ràng.",
  },
];

function isMacLike(): boolean {
  return typeof navigator !== "undefined" && /Mac|iPhone|iPad/i.test(navigator.platform);
}

export function Video3D() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [projects, setProjects] = useState<Video3DProject[]>([]);
  const [project, setProject] = useState<Video3DProject | null>(null);
  const [voices, setVoices] = useState<Video3DVoiceOption[]>(DEFAULT_VOICES);
  const ttsEndpoint = useLive((st) => st.provider?.endpoints?.tts);
  const openProviderModal = useLive((st) => st.openProviderModal);
  const ttsConfigured = ttsEndpoint?.configured === true;
  const [previewBusy, setPreviewBusy] = useState(false);
  const previewAudioRef = useRef<HTMLAudioElement | null>(null);
  const previewUrlRef = useRef<string | null>(null);
  const [caps, setCaps] = useState<{ playwright: boolean; ffmpeg: boolean; tts: boolean }>({
    playwright: true,
    ffmpeg: true,
    tts: true,
  });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<"pipeline" | "script" | "saveCode" | "audio" | null>(null);
  const [pipelineStep, setPipelineStep] = useState<PipelineStep>(null);
  const [stageTab, setStageTab] = useState<StageTab>("video");
  const [codeDraft, setCodeDraft] = useState("");
  const [sceneRev, setSceneRev] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [playTime, setPlayTime] = useState(0);
  const [advancedOpen, setAdvancedOpen] = useState(false);

  const iframeRef = useRef<HTMLIFrameElement>(null);
  const audioRef = useRef<HTMLInputElement>(null);
  const liveEvent = useVideo3DLive(project?.id);

  const modShortcut = useMemo(() => (isMacLike() ? "⌘↵" : "Ctrl+↵"), []);

  const syncProject = useCallback((next: Video3DProject) => {
    setProject(next);
    setProjects((prev) => (prev.some((p) => p.id === next.id) ? prev.map((p) => (p.id === next.id ? next : p)) : [next, ...prev]));
  }, []);

  const loadAll = useCallback(async () => {
    try {
      const [meta, list] = await Promise.all([api.video3d.presets(), api.video3d.list()]);
      if (meta.voices?.length) setVoices(meta.voices);
      setCaps({ playwright: meta.playwrightAvailable, ffmpeg: meta.ffmpegAvailable, tts: meta.ttsAvailable });
      setProjects(list);
      const target = id ? list.find((p) => p.id === id) ?? (await api.video3d.get(id).catch(() => null)) : list[0] ?? null;
      if (target) {
        setProject(target);
        setCodeDraft(target.sceneCode);
        if (target.videoUrl) setStageTab("video");
        else if (target.sceneUrl) setStageTab("preview");
        else if (target.script.length) setStageTab("storyboard");
        else setStageTab("video");
      } else {
        setProject(null);
      }
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!liveEvent || !project || liveEvent.id !== project.id) return;
    setProject((prev) => {
      if (!prev || prev.id !== liveEvent.id) return prev;
      const merged = { ...prev, ...liveEvent } as Video3DProject;
      if (liveEvent.sceneCode && liveEvent.sceneCode !== prev.sceneCode) {
        setCodeDraft(liveEvent.sceneCode);
        setSceneRev((n) => n + 1);
      }
      if (liveEvent.videoUrl && (!prev.videoUrl || (liveEvent.status === "done" && prev.status === "rendering"))) {
        setStageTab("video");
      }
      return merged;
    });
    setProjects((prev) => prev.map((p) => (p.id === liveEvent.id ? ({ ...p, ...liveEvent } as Video3DProject) : p)));
    if (liveEvent.status === "done" || liveEvent.status === "failed") {
      setPipelineStep(null);
    }
  }, [liveEvent, project?.id]);

  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      if (e.data?.type === "video3d:time" && typeof e.data.time === "number") {
        setPlayTime(e.data.time);
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);

  const ensureProject = useCallback(
    async (overrides?: Partial<{ name: string; idea: string; aspect: Video3DAspect; style: Video3DStyle }>): Promise<Video3DProject> => {
      if (project) return project;
      const created = await api.video3d.create({
        name: overrides?.name ?? `Video ${projects.length + 1}`,
        idea: overrides?.idea ?? "",
        style: overrides?.style ?? "editorial",
        aspect: overrides?.aspect ?? "9:16",
        duration: 45,
      });
      syncProject(created);
      navigate(`/video3d/${created.id}`, { replace: true });
      return created;
    },
    [project, projects.length, syncProject, navigate],
  );

  async function createNew() {
    try {
      const created = await api.video3d.create({
        name: `Video ${projects.length + 1}`,
        idea: "",
        style: "editorial",
        aspect: "9:16",
        duration: 45,
      });
      syncProject(created);
      setCodeDraft("");
      setPlayTime(0);
      setPlaying(false);
      setStageTab("video");
      navigate(`/video3d/${created.id}`);
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    }
  }

  async function removeProject() {
    if (!project) return;
    try {
      await api.video3d.delete(project.id, true);
      const next = projects.filter((p) => p.id !== project.id);
      setProjects(next);
      setProject(next[0] ?? null);
      setCodeDraft(next[0]?.sceneCode ?? "");
      setPlayTime(0);
      setPlaying(false);
      navigate(next[0] ? `/video3d/${next[0].id}` : "/video3d", { replace: true });
      toast("Deleted video project");
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    }
  }

  async function savePatch(patch: Parameters<typeof api.video3d.patch>[1]) {
    if (!project) return;
    const { assets: _assets, ...rest } = patch;
    void _assets;
    setProject((prev) => (prev ? { ...prev, ...rest } : prev));
    try {
      const updated = await api.video3d.patch(project.id, patch);
      syncProject(updated);
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    }
  }

  useEffect(() => {
    return () => {
      previewAudioRef.current?.pause();
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
    };
  }, []);

  // Keep voice dropdown synced whenever user saves TTS settings in the unified API modal.
  const ttsSyncKey = `${ttsEndpoint?.configured ? 1 : 0}|${ttsEndpoint?.model ?? ""}|${ttsEndpoint?.voice ?? ""}`;
  useEffect(() => {
    if (!ttsEndpoint) return;
    void api.video3d
      .presets()
      .then((meta) => {
        if (meta.voices?.length) setVoices(meta.voices);
      })
      .catch(() => {});
  }, [ttsSyncKey, ttsEndpoint]);

  async function handlePreviewVoice() {
    const voice = project?.voice ?? "en-US-AndrewMultilingualNeural";
    if (voice === "none") return;
    setPreviewBusy(true);
    try {
      const blob = await api.video3d.previewVoice({ voice, rate: project?.voiceRate ?? "+0%" });
      previewAudioRef.current?.pause();
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
      const url = URL.createObjectURL(blob);
      previewUrlRef.current = url;
      const audio = new Audio(url);
      previewAudioRef.current = audio;
      await audio.play();
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    } finally {
      setPreviewBusy(false);
    }
  }

  async function applyStarter(chip: (typeof STARTER_CHIPS)[number]) {
    try {
      if (!project) {
        const created = await ensureProject({ name: chip.name, idea: chip.idea, aspect: chip.aspect, style: "editorial" });
        const updated = await api.video3d.patch(created.id, {
          name: chip.name,
          idea: chip.idea,
          style: "editorial",
          aspect: chip.aspect,
        });
        syncProject(updated);
      } else {
        await savePatch({
          name: project.idea.trim() ? project.name : chip.name,
          idea: chip.idea,
          style: "editorial",
          aspect: chip.aspect,
        });
      }
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    }
  }

  async function handleAudioUpload(files: FileList | null) {
    const file = files?.[0];
    if (!file) return;
    setBusy("audio");
    try {
      const cur = await ensureProject();
      const updated = await api.video3d.uploadAudio(cur.id, file);
      syncProject(updated);
      toast(`Uploaded music: ${file.name}`);
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    } finally {
      setBusy(null);
    }
  }

  async function handleScriptOnly() {
    try {
      const cur = await ensureProject();
      if (!cur.idea.trim()) {
        toast("Enter a video topic first", { tone: "error" });
        return;
      }
      setBusy("script");
      setPipelineStep("script");
      await api.video3d.patch(cur.id, {
        name: cur.name,
        idea: cur.idea,
        style: "editorial",
        aspect: cur.aspect,
        duration: cur.duration,
      });
      const updated = await api.video3d.generateScript(cur.id);
      syncProject(updated);
      setStageTab("storyboard");
      toast(`Generated ${updated.script.length} editorial scenes`);
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    } finally {
      setBusy(null);
      setPipelineStep(null);
    }
  }

  const handleCreateVideo = useCallback(
    async (opts?: { forceRebuild?: boolean }) => {
      if (busy || (project && ["scripting", "generating", "rendering"].includes(project.status))) return;
      try {
        const cur = await ensureProject();
        if (!cur.idea.trim() && !cur.script.length) {
          toast("Describe your topic or pick a starter first", { tone: "error" });
          return;
        }
        if (!caps.playwright || !caps.ffmpeg) {
          toast("Chromium and FFmpeg are required to render MP4", { tone: "error" });
          return;
        }

        setBusy("pipeline");
        let latest = await api.video3d.patch(cur.id, {
          name: cur.name,
          idea: cur.idea,
          style: "editorial",
          aspect: cur.aspect,
          duration: cur.duration,
          fps: cur.fps,
          voice: cur.voice,
          voiceRate: cur.voiceRate,
          bgm: cur.bgm,
          hud: cur.hud,
          captions: cur.captions,
          folder: cur.folder,
          script: cur.script,
        });
        syncProject(latest);

        if (latest.script.length === 0) {
          setPipelineStep("script");
          latest = await api.video3d.generateScript(latest.id);
          syncProject(latest);
        }

        if (opts?.forceRebuild || !latest.sceneUrl || latest.script.length > 0) {
          setPipelineStep("build");
          latest = await api.video3d.generateScene(latest.id);
          syncProject(latest);
          setCodeDraft(latest.sceneCode);
          setSceneRev((n) => n + 1);
          setPlayTime(0);
          setPlaying(false);
        }

        setPipelineStep("render");
        latest = await api.video3d.render(latest.id);
        syncProject(latest);
        setStageTab("video");
        toast("Rendering 3D Studio Motion video with MC voice & SFX…");
      } catch (e) {
        toast((e as Error).message, { tone: "error" });
        setPipelineStep(null);
      } finally {
        setBusy(null);
      }
    },
    [busy, project, ensureProject, caps.playwright, caps.ffmpeg, syncProject],
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
        e.preventDefault();
        void handleCreateVideo();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [handleCreateVideo]);

  async function handleSaveCode() {
    if (!project || !codeDraft.trim()) return;
    setBusy("saveCode");
    try {
      const updated = await api.video3d.generateScene(project.id, codeDraft);
      syncProject(updated);
      setCodeDraft(updated.sceneCode);
      setSceneRev((n) => n + 1);
      setStageTab("preview");
      setPlayTime(0);
      setPlaying(false);
      toast("Saved & reloaded preview");
    } catch (e) {
      toast((e as Error).message, { tone: "error" });
    } finally {
      setBusy(null);
    }
  }

  function updateScene(idx: number, patch: Partial<Video3DScene>) {
    if (!project) return;
    const next = project.script.map((sc, i) => (i === idx ? { ...sc, ...patch } : sc));
    setProject({ ...project, script: next });
  }

  function addScene() {
    if (!project) return;
    const lastEnd = project.script.length ? project.script[project.script.length - 1].end : 0;
    const nextEnd = Math.min(Math.max(project.duration, lastEnd + 3), lastEnd + 4);
    const next: Video3DScene[] = [
      ...project.script,
      {
        index: project.script.length + 1,
        title: `Scene ${project.script.length + 1}`,
        start: Number(lastEnd.toFixed(1)),
        end: Number(nextEnd.toFixed(1)),
        camera: "Editorial push-in",
        visual: "Editorial motion card supporting the voiceover line",
        caption: "",
        voiceover: "",
        motion: "Staggered ease-out entrance",
      },
    ];
    void savePatch({ script: next });
  }

  function removeScene(idx: number) {
    if (!project) return;
    const next = project.script.filter((_, i) => i !== idx).map((sc, i) => ({ ...sc, index: i + 1 }));
    void savePatch({ script: next });
  }

  function postPreview(msg: { type: "play" | "pause" | "seek"; time?: number }) {
    iframeRef.current?.contentWindow?.postMessage(msg, "*");
  }

  function togglePlay() {
    const next = !playing;
    setPlaying(next);
    postPreview({ type: next ? "play" : "pause" });
  }

  function seekTo(t: number) {
    setPlaying(false);
    setPlayTime(t);
    postPreview({ type: "seek", time: t });
  }

  if (loading) {
    return (
      <div style={{ height: "100%", display: "grid", placeItems: "center" }}>
        <Spinner size={24} />
      </div>
    );
  }

  const isBusyStatus = project ? ["scripting", "generating", "rendering"].includes(project.status) : false;
  const isWorking = Boolean(busy === "pipeline" || busy === "script" || isBusyStatus);
  const maxDuration = Math.max(project?.duration ?? 8, project?.script.at(-1)?.end ?? 0, 1);

  const aspectOptions: { value: Video3DAspect; label: string }[] =
    project?.aspect === "4:5"
      ? [
          { value: "9:16", label: "9:16" },
          { value: "4:5", label: "4:5" },
          { value: "1:1", label: "1:1" },
          { value: "16:9", label: "16:9" },
        ]
      : [
          { value: "9:16", label: "9:16" },
          { value: "1:1", label: "1:1" },
          { value: "16:9", label: "16:9" },
        ];

  const statusClass = !project
    ? undefined
    : project.status === "failed"
      ? s.statusFailed
      : project.status === "done" || project.status === "ready"
        ? s.statusDone
        : isBusyStatus
          ? s.statusBusy
          : undefined;

  const activeStep: PipelineStep =
    pipelineStep ??
    (project?.status === "scripting"
      ? "script"
      : project?.status === "generating"
        ? "build"
        : project?.status === "rendering"
          ? "render"
          : null);

  const stepLabel =
    activeStep === "script"
      ? "1/3 Writing MC script…"
      : activeStep === "build"
        ? "2/3 Building 3D Studio Motion…"
        : activeStep === "render"
          ? `3/3 Rendering MP4 (${Math.round((project?.progress ?? 0) * 100)}%)…`
          : null;

  const stepPercent =
    activeStep === "script"
      ? 22
      : activeStep === "build"
        ? 48
        : activeStep === "render"
          ? Math.max(55, Math.round((project?.progress ?? 0) * 100))
          : 0;

  return (
    <div className={s.page}>
      <header className={s.topbar}>
        <div className={s.topLeft}>
          <div className={s.brandIcon}>
            <Clapperboard size={17} />
          </div>
          <select
            className={cx(selectClass, s.projectSelect)}
            aria-label="Select video project"
            value={project?.id ?? ""}
            onChange={(e) => {
              const next = projects.find((p) => p.id === e.target.value);
              if (next) {
                setProject(next);
                setCodeDraft(next.sceneCode);
                setPlayTime(0);
                setPlaying(false);
                setStageTab(next.videoUrl ? "video" : next.sceneUrl ? "preview" : next.script.length ? "storyboard" : "video");
                navigate(`/video3d/${next.id}`);
              }
            }}
          >
            {projects.length === 0 && <option value="">No videos yet</option>}
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <IconButton label="New Video" onClick={() => void createNew()}>
            <Plus size={17} />
          </IconButton>
          {project && (
            <>
              <input
                className={s.titleInput}
                aria-label="Video title"
                value={project.name}
                onChange={(e) => setProject({ ...project, name: e.target.value })}
                onBlur={() => void savePatch({ name: project.name })}
              />
              <IconButton label="Delete video" onClick={() => void removeProject()}>
                <Trash2 size={16} />
              </IconButton>
            </>
          )}
        </div>

        <div className={s.topRight}>
          {project && <span className={cx(s.statusPill, statusClass)}>{STATUS_LABEL[project.status]}</span>}
          {project?.videoUrl && (
            <a href={project.videoUrl} download={`${project.name}.mp4`}>
              <Button size="sm" icon={<Download size={14} />}>
                Download MP4
              </Button>
            </a>
          )}
        </div>
      </header>

      <div className={s.workspace}>
        <aside className={s.composer}>
          <div className={s.composerBody}>
            <div className={s.section}>
              <div className={s.sectionHead}>
                <span className={s.label}>Video Studio</span>
                <span className={s.hint}>Voice + SFX + BGM</span>
              </div>
              <textarea
                className={cx(textareaClass, s.ideaBox)}
                placeholder="Mô tả chủ đề hoặc dán link GitHub repo (ví dụ: https://github.com/google-research/harness2)…"
                value={project?.idea ?? ""}
                onChange={(e) => {
                  const value = e.target.value;
                  if (!project) {
                    void ensureProject({ idea: value }).then((created) => setProject({ ...created, idea: value }));
                  } else {
                    setProject({ ...project, idea: value });
                  }
                }}
                onBlur={() => project && void savePatch({ idea: project.idea })}
              />
              <div className={s.chipRow}>
                {STARTER_CHIPS.map((chip) => (
                  <button key={chip.label} type="button" className={s.starterChip} onClick={() => void applyStarter(chip)}>
                    {chip.label}
                  </button>
                ))}
              </div>
            </div>

            <div className={s.section}>
              <span className={s.label}>Quick Settings</span>
              <div className={s.quickRow}>
                <div className={s.quickAspect}>
                  <Segmented<Video3DAspect>
                    label="Aspect Ratio"
                    value={project?.aspect ?? "9:16"}
                    options={aspectOptions}
                    onChange={(aspect) => project && void savePatch({ aspect })}
                  />
                </div>
                <select
                  className={cx(selectClass, s.voiceSelect)}
                  aria-label="Voiceover"
                  value={project?.voice ?? "en-US-AndrewMultilingualNeural"}
                  onChange={(e) => project && void savePatch({ voice: e.target.value })}
                >
                  {voices.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className={s.voiceToolsRow}>
                <Button
                  size="sm"
                  icon={<Volume2 size={13} />}
                  loading={previewBusy}
                  disabled={(project?.voice ?? "") === "none"}
                  onClick={() => void handlePreviewVoice()}
                >
                  Preview
                </Button>
                <button
                  type="button"
                  className={cx(s.voiceApiBtn, ttsConfigured && s.voiceApiBtnOn)}
                  onClick={() => openProviderModal("tts")}
                >
                  <span className={cx(s.voiceApiDot, ttsConfigured && s.voiceApiDotOn)} />
                  <KeyRound size={12} />
                  <span>{ttsConfigured ? "Voice API · Ready" : "Voice API"}</span>
                </button>
              </div>
              <div className={s.quickRow}>
                <div className={s.quickBgm}>
                  <Segmented<Video3DBgm>
                    label="Background Music"
                    value={project?.bgm ?? "ambient"}
                    options={[
                      { value: "ambient", label: "Cinematic" },
                      { value: "upbeat", label: "Upbeat" },
                      { value: "none", label: "Off" },
                    ]}
                    onChange={(bgm) => project && void savePatch({ bgm })}
                  />
                </div>
                <Button size="sm" icon={<Music2 size={13} />} loading={busy === "audio"} onClick={() => audioRef.current?.click()}>
                  MP3
                </Button>
                <input
                  ref={audioRef}
                  type="file"
                  accept="audio/*"
                  hidden
                  onChange={(e) => {
                    void handleAudioUpload(e.target.files);
                    e.target.value = "";
                  }}
                />
              </div>
              {project?.bgm === "custom" && <span className={s.hint}>Using custom uploaded MP3 track.</span>}
            </div>

            <div className={s.section}>
              <button
                type="button"
                className={s.disclosureToggle}
                aria-expanded={advancedOpen}
                onClick={() => setAdvancedOpen((v) => !v)}
              >
                {advancedOpen ? <ChevronDown size={14} aria-hidden="true" /> : <ChevronRight size={14} aria-hidden="true" />}
                <SlidersHorizontal size={13} aria-hidden="true" />
                <span>Advanced settings</span>
              </button>

              {advancedOpen && (
                <div className={s.advancedBox}>
                  <div className={s.advField}>
                    <span className={s.advLabel}>Duration</span>
                    <Segmented<string>
                      label="Duration"
                      value={String(project?.duration ?? 45)}
                      options={[
                        { value: "15", label: "15s" },
                        { value: "30", label: "30s" },
                        { value: "45", label: "45s" },
                        { value: "60", label: "60s" },
                      ]}
                      onChange={(duration) => project && void savePatch({ duration: Number(duration) })}
                    />
                  </div>
                  <div className={s.advField}>
                    <span className={s.advLabel}>Frame Rate</span>
                    <Segmented<string>
                      label="Frame Rate"
                      value={String(project?.fps ?? 30)}
                      options={[
                        { value: "24", label: "24 fps" },
                        { value: "30", label: "30 fps" },
                      ]}
                      onChange={(fps) => project && void savePatch({ fps: Number(fps) })}
                    />
                  </div>
                  <div className={s.advField}>
                    <span className={s.advLabel}>Voice Speed</span>
                    <Segmented<string>
                      label="Voice Speed"
                      value={project?.voiceRate ?? "+0%"}
                      options={[
                        { value: "+0%", label: "1.0×" },
                        { value: "+6%", label: "1.06×" },
                        { value: "+12%", label: "1.12×" },
                      ]}
                      onChange={(voiceRate) => project && void savePatch({ voiceRate })}
                    />
                  </div>
                  <div className={s.advField}>
                    <span className={s.advLabel}>Output Folder</span>
                    <FolderPicker value={project?.folder ?? null} onChange={(folder) => project && void savePatch({ folder })} />
                  </div>
                  <div className={s.capRow}>
                    <span className={cx(s.capBadge, caps.playwright ? s.capOk : s.capWarn)}>
                      Chromium {caps.playwright ? "Ready" : "Missing"}
                    </span>
                    <span className={cx(s.capBadge, caps.ffmpeg ? s.capOk : s.capWarn)}>
                      FFmpeg {caps.ffmpeg ? "Ready" : "Missing"}
                    </span>
                    <span className={cx(s.capBadge, caps.tts ? s.capOk : s.capWarn)}>
                      TTS {caps.tts ? "Ready" : "Missing"}
                    </span>
                  </div>
                </div>
              )}
            </div>
          </div>

          <div className={s.composerFooter}>
            <Button
              variant="primary"
              className={s.createBtn}
              icon={<Sparkles size={15} />}
              loading={busy === "pipeline" || project?.status === "generating" || project?.status === "rendering"}
              disabled={isWorking || !caps.playwright || !caps.ffmpeg}
              shortcut={modShortcut}
              onClick={() => void handleCreateVideo()}
            >
              Create Video
            </Button>
            <Button icon={<Wand2 size={14} />} loading={busy === "script"} disabled={isWorking} onClick={() => void handleScriptOnly()}>
              Script only
            </Button>
          </div>
        </aside>

        <section className={s.stagePane}>
          <div className={s.stageBar}>
            <div className={s.tabGroup} role="tablist" aria-label="Video stage view">
              <button
                type="button"
                role="tab"
                aria-selected={stageTab === "video"}
                className={cx(s.tabBtn, stageTab === "video" && s.tabActive)}
                onClick={() => setStageTab("video")}
              >
                <Film size={14} aria-hidden="true" /> Video
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={stageTab === "preview"}
                className={cx(s.tabBtn, stageTab === "preview" && s.tabActive)}
                onClick={() => setStageTab("preview")}
              >
                <Play size={14} aria-hidden="true" /> Preview
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={stageTab === "storyboard"}
                className={cx(s.tabBtn, stageTab === "storyboard" && s.tabActive)}
                onClick={() => setStageTab("storyboard")}
              >
                <LayoutList size={14} aria-hidden="true" /> Storyboard{project?.script.length ? ` (${project.script.length})` : ""}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={stageTab === "code"}
                className={cx(s.tabBtn, stageTab === "code" && s.tabActive)}
                onClick={() => setStageTab("code")}
              >
                <Code2 size={14} aria-hidden="true" /> Code
              </button>
            </div>
            {project?.videoUrl && stageTab === "video" && (
              <span className={s.hint}>Saved to {project.folder ?? "./outputs"}</span>
            )}
          </div>

          {stepLabel && (
            <div className={s.progressBanner} aria-live="polite">
              <div className={s.progressTop}>
                <span className={s.progressText}>
                  <Spinner size={13} />
                  {stepLabel}
                </span>
                <span className={s.progressPct}>{stepPercent}%</span>
              </div>
              <div className={s.progressTrack}>
                <div className={s.progressFill} style={{ width: `${stepPercent}%` }} />
              </div>
            </div>
          )}

          {project?.error && (
            <div className={s.errorBox} role="alert">
              {project.error}
            </div>
          )}

          <div className={s.stageBox}>
            {stageTab === "video" &&
              (project?.videoUrl ? (
                <div className={s.stageVideoWrap}>
                  <video key={project.videoUrl} src={project.videoUrl} controls playsInline preload="metadata" className={s.stageVideo} />
                </div>
              ) : (
                <div className={s.emptyStage}>
                  <div className={s.emptyIcon}>
                    <Clapperboard size={26} />
                  </div>
                  <div className={s.emptyTitle}>Your 3D Studio Motion video appears here</div>
                  <p className={s.emptyDesc}>
                    Pick a starter chip, paste a GitHub repo URL, or describe your topic — then click <strong>Create Video</strong>. Pure-code{" "}
                    <strong>Light-Mode 3D Studio Motion + Stickman + MC Voice &amp; SFX ($0)</strong> runs automatically.
                  </p>
                </div>
              ))}

            {stageTab === "preview" &&
              (project?.sceneUrl ? (
                <iframe
                  key={`${project.id}-${sceneRev}`}
                  ref={iframeRef}
                  src={`${project.sceneUrl}?v=${sceneRev}`}
                  className={s.stageFrame}
                  title="Interactive 3D Studio Motion Preview"
                  sandbox="allow-scripts allow-same-origin"
                />
              ) : (
                <div className={s.emptyStage}>
                  <div className={s.emptyIcon}>
                    <Play size={24} aria-hidden="true" />
                  </div>
                  <div className={s.emptyTitle}>No preview built yet</div>
                  <p className={s.emptyDesc}>Click Create Video to generate your interactive 3D Studio Motion preview and MP4.</p>
                </div>
              ))}

            {stageTab === "storyboard" && (
              <div className={s.storyboardWrap}>
                <div className={s.storyboardHead}>
                  <div>
                    <div className={s.sbHeading}>Storyboard</div>
                    <div className={s.hint}>Fine-tune titles, captions or voiceover lines, then re-render.</div>
                  </div>
                  <div className={s.sbActions}>
                    <Button size="sm" icon={<Plus size={13} />} disabled={!project} onClick={addScene}>
                      Add scene
                    </Button>
                    <Button
                      size="sm"
                      variant="primary"
                      icon={<Film size={13} />}
                      loading={busy === "pipeline" || isBusyStatus}
                      disabled={!project?.script.length || isWorking || !caps.playwright || !caps.ffmpeg}
                      onClick={() => void handleCreateVideo({ forceRebuild: true })}
                    >
                      Apply &amp; Render
                    </Button>
                  </div>
                </div>

                {!project?.script.length ? (
                  <div className={s.sbEmpty}>
                    <Wand2 size={22} />
                    <span>No scenes yet. Click “Script only” to draft and edit scenes before rendering.</span>
                  </div>
                ) : (
                  <div className={s.sbList}>
                    {project.script.map((sc, idx) => (
                      <div key={`${sc.index}-${idx}`} className={s.sbCard}>
                        <div className={s.sbCardHead}>
                          <span className={s.sceneBadge}>
                            #{idx + 1} · {sc.start}–{sc.end}s
                          </span>
                          {sc.layout && <span className={s.layoutBadge}>{sc.layout}</span>}
                          <input
                            className={s.sbTitleInput}
                            aria-label={`Scene ${idx + 1} title`}
                            value={sc.title}
                            onChange={(e) => updateScene(idx, { title: e.target.value })}
                            onBlur={() => void savePatch({ script: project.script })}
                          />
                          <IconButton label="Remove scene" small onClick={() => removeScene(idx)}>
                            <Trash2 size={14} />
                          </IconButton>
                        </div>
                        <div className={s.sbFields}>
                          <label className={s.sbField}>
                            <span>Caption</span>
                            <input
                              className={s.sbInput}
                              placeholder="Short on-screen caption"
                              value={sc.caption}
                              onChange={(e) => updateScene(idx, { caption: e.target.value })}
                              onBlur={() => void savePatch({ script: project.script })}
                            />
                          </label>
                          <label className={s.sbField}>
                            <span>Voiceover</span>
                            <textarea
                              className={s.sbArea}
                              placeholder="MC narration line for TTS voiceover"
                              value={sc.voiceover ?? ""}
                              onChange={(e) => updateScene(idx, { voiceover: e.target.value })}
                              onBlur={() => void savePatch({ script: project.script })}
                            />
                          </label>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {stageTab === "code" && (
              <div className={s.codeWrap}>
                <div className={s.codeBar}>
                  <span>scene.js · zero-API reload</span>
                  <Button
                    size="sm"
                    icon={<RefreshCw size={13} />}
                    loading={busy === "saveCode"}
                    disabled={!project || !codeDraft.trim()}
                    onClick={() => void handleSaveCode()}
                  >
                    Save &amp; Reload
                  </Button>
                </div>
                <textarea
                  aria-label="Scene JavaScript code"
                  className={s.codeEditor}
                  spellCheck={false}
                  value={codeDraft}
                  placeholder="// Scene code will appear here…"
                  onChange={(e) => setCodeDraft(e.target.value)}
                />
              </div>
            )}
          </div>

          {stageTab === "preview" && project?.sceneUrl && (
            <div className={s.transport}>
              <div className={s.transportRow}>
                <IconButton label={playing ? "Pause preview" : "Play preview"} onClick={togglePlay}>
                  {playing ? <Pause size={16} /> : <Play size={16} />}
                </IconButton>
                <input
                  type="range"
                  aria-label="Preview timeline"
                  className={s.scrubber}
                  min={0}
                  max={maxDuration}
                  step={0.05}
                  value={Math.min(playTime, maxDuration)}
                  onChange={(e) => seekTo(Number(e.target.value))}
                />
                <span className={s.timeLabel}>
                  {playTime.toFixed(1)}s / {maxDuration.toFixed(1)}s
                </span>
              </div>
              {project.script.length > 0 && (
                <div className={s.sceneJumpRow}>
                  {project.script.map((sc, i) => {
                    const active = playTime >= sc.start && playTime <= sc.end;
                    return (
                      <button
                        key={`${sc.index}-${i}`}
                        type="button"
                        className={cx(s.sceneChip, active && s.sceneChipActive)}
                        onClick={() => seekTo(sc.start)}
                      >
                        #{i + 1} {sc.title} ({sc.start}s)
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
