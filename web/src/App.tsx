import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'

type NodeId = 'idea' | 'research' | 'approval' | 'analysis' | 'content' | 'image'
type WorkflowAttempt = {
  step_id: string
  attempt: number
  status: string
  input: unknown
  output: unknown
  state: { error?: { code: string; message: string } | null }
  stale: boolean
}
type WorkflowNode = {
  id: NodeId
  dependencies: NodeId[]
  status: string
  latest_version: number | null
  available_versions: number[]
  attempts: WorkflowAttempt[]
}
type Workflow = { run_id: string; status: string; nodes: WorkflowNode[] }
type RunStep = {
  step_id: string
  attempt: number
  state: { status: string; output?: unknown; error?: { code: string; message: string } | null }
}
type RunSummary = {
  run_id: string
  run_kind: string
  status: string
  created_at: string
}
type PlatformProfile = {
  copy_config?: { max_chars?: number }
  image?: { aspect?: string; size?: string; style_hint?: string }
}
type PlatformData = {
  defaults?: { images_per_platform?: number }
  platforms: Record<string, PlatformProfile>
}
type ImageResolution = { value: string; label: string }
const imageResolutionOptions: Record<string, ImageResolution[]> = {
  '1:1': [
    { value: '2048x2048', label: '2K · 2048 × 2048' },
    { value: '1024x1024', label: 'Tiêu chuẩn · 1024 × 1024' },
  ],
  '9:16': [
    { value: '1440x2560', label: '1440p · 1440 × 2560' },
    { value: '1024x1536', label: 'Tiêu chuẩn · 1024 × 1536' },
  ],
  '16:9': [
    { value: '2560x1440', label: '1440p · 2560 × 1440' },
    { value: '1280x720', label: 'Tiêu chuẩn · 1280 × 720' },
  ],
}
function resolutionsFor(platform: PlatformProfile | undefined) {
  return imageResolutionOptions[platform?.image?.aspect ?? '1:1'] ?? imageResolutionOptions['1:1']
}
type RunDetail = {
  brief: string | null
  execution_mode: 'automatic' | 'manual'
  status: string
  steps: RunStep[]
  content_options?: {
    platforms: Array<{ platform: string; format: string; target_chars: number }>
    image_variants: Array<{
      variant_id: string
      width: number
      height: number
      platform: string | null
      layout: string
    }>
  } | null
}
type OutputMode = 'readable' | 'json'
type ImageVariant = {
  variant_id: string
  platform?: string | null
  status: string
  prompt?: string
  error?: { code: string; message: string } | null
}

const nodeInfo: Record<NodeId, { title: string; eyebrow: string; description: string }> = {
  idea: { title: 'Ý tưởng', eyebrow: '01 · ĐẦU VÀO', description: 'Brief và nền tảng xuất bản' },
  research: { title: 'Nghiên cứu', eyebrow: '02 · RESEARCH', description: 'Thu thập nguồn và thông tin liên quan' },
  approval: { title: 'Duyệt nghiên cứu', eyebrow: '03 · REVIEW', description: 'Xác nhận nghiên cứu trước khi tiếp tục' },
  analysis: { title: 'Phân tích', eyebrow: '04 · ANALYSIS', description: 'Chuẩn hóa và tối ưu brief' },
  content: { title: 'Nội dung', eyebrow: '05 · CONTENT', description: 'Tạo bài viết theo nền tảng' },
  image: { title: 'Hình ảnh', eyebrow: '06 · VISUALS', description: 'Tạo prompt và hình ảnh cho bài viết' },
}
const nodeOrder = Object.keys(nodeInfo) as NodeId[]
const manualStepOrder = [
  'input', 'research_web', 'approve_research', 'normalize_brief',
  'optimize_input', 'generate_posts', 'generate_image_prompts', 'generate_image',
]
const manualStepLabels: Record<string, string> = {
  input: 'Ý tưởng', research_web: 'Nghiên cứu', approve_research: 'Duyệt nghiên cứu',
  normalize_brief: 'Chuẩn hóa brief', optimize_input: 'Phân tích',
  generate_posts: 'Tạo nội dung', generate_image_prompts: 'Tạo prompt ảnh',
  generate_image: 'Tạo ảnh',
}
const statusLabels: Record<string, string> = {
  idle: 'Chưa bắt đầu', queued: 'Đang chờ', running: 'Đang chạy', ready: 'Sẵn sàng',
  awaiting_approval: 'Chờ duyệt', awaiting_review: 'Chờ bước tiếp', succeeded: 'Hoàn tất', stale: 'Cần chạy lại',
  failed: 'Thất bại', interrupted: 'Đã gián đoạn', skipped: 'Đã bỏ qua', locked: 'Đang khóa',
}
const errorMessages: Record<string, string> = {
  'Run not found': 'Không tìm thấy lần chạy này.',
  'Node cannot be regenerated': 'Không thể tạo lại bước này.',
  'Workflow node regeneration conflict': 'Trạng thái pipeline đã thay đổi. Hãy làm mới rồi thử lại.',
  'Research approval conflict': 'Không thể duyệt nghiên cứu ở trạng thái hiện tại.',
  'Research approval scheduling failed': 'Không thể tiếp tục pipeline sau khi duyệt. Hãy làm mới trạng thái.',
  'Conversation not found': 'Không tìm thấy cuộc trò chuyện.',
  'Conversation is being deleted': 'Cuộc trò chuyện đang được xóa.',
  'Prompt must not be empty': 'Vui lòng nhập nội dung mô tả.',
  'Image exceeds 10 MiB': 'Ảnh vượt quá giới hạn 10 MiB.',
  'Invalid or unsupported image': 'Ảnh không hợp lệ hoặc định dạng chưa được hỗ trợ.',
  'Image source storage failed': 'Không thể lưu ảnh nguồn.',
  'Image generation is unavailable': 'Dịch vụ tạo ảnh hiện không khả dụng.',
  'Image provider failed': 'Dịch vụ tạo ảnh gặp lỗi.',
  'Image provider returned invalid image': 'Dịch vụ tạo ảnh trả về tệp không hợp lệ.',
  'Image provider returned a lower-resolution image than requested; refusing to upscale': 'Ảnh trả về thấp hơn độ phân giải đã chọn; hệ thống không phóng ảnh để tránh giảm độ nét.',
  'Image provider rejected the requested size or quality.': 'Provider không chấp nhận kích thước hoặc chất lượng ảnh đã chọn.',
  'Image provider rejected the request. Check model access.': 'Provider từ chối yêu cầu; hãy kiểm tra quyền truy cập model ảnh.',
  'Image not found': 'Không tìm thấy ảnh.',
  'EXA_API_KEY must be configured': 'Thiếu Exa API key. Hãy thêm khóa vào tệp .env rồi khởi động lại API.',
  'web search returned no usable sources': 'Exa không trả về nguồn phù hợp. Hãy thử truy vấn khác.',
  'Public web search failed or was rate-limited': 'Tìm kiếm web thất bại hoặc bị giới hạn tần suất. Hãy thử lại sau.',
  'One or more image variants failed': 'Một hoặc nhiều ảnh chưa tạo được.',
  'One or more image variants still need retry': 'Một hoặc nhiều ảnh cần được tạo lại.',
  'One or more platform branches failed': 'Không thể tạo nội dung cho một hoặc nhiều nền tảng.',
  'One or more platform prompt branches failed': 'Không thể tạo prompt hình ảnh cho một hoặc nhiều nền tảng.',
}

function localizedError(message: string) {
  return errorMessages[message] ?? message
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
  })
  if (!response.ok) {
    let detail = 'Yêu cầu không thành công'
    try {
      const body = (await response.json()) as { detail?: string }
      if (body.detail) detail = localizedError(body.detail)
    } catch { /* response is not JSON */ }
    throw new Error(detail)
  }
  return response.json() as Promise<T>
}

function dateLabel(value: string) {
  return new Intl.DateTimeFormat('vi-VN', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}
function outputText(value: unknown, mode: OutputMode = 'json'): string {
  if (value === null || value === undefined) return 'Bước này chưa có dữ liệu đầu ra.'
  if (mode === 'json') {
    if (typeof value === 'string') {
      try { return JSON.stringify(JSON.parse(value), null, 2) } catch { return value }
    }
    return JSON.stringify(value, null, 2)
  }
  if (typeof value === 'string') return value
  if (Array.isArray(value)) {
    return value.map((item, index) => `Mục ${index + 1}\n${outputText(item, 'readable')}`).join('\n\n')
  }
  if (typeof value === 'object') {
    return Object.entries(value as Record<string, unknown>)
      .map(([key, item]) => `${key}\n${typeof item === 'string' ? item : JSON.stringify(item, null, 2)}`)
      .join('\n\n')
  }
  return String(value)
}
function latestFailedStep(steps: RunStep[]) {
  const latest = new Map<string, RunStep>()
  for (const step of steps) {
    if (!latest.has(step.step_id) || latest.get(step.step_id)!.attempt < step.attempt) {
      latest.set(step.step_id, step)
    }
  }
  return manualStepOrder.find((stepId) => latest.get(stepId)?.state.status === 'failed') ?? null
}
function findArtifacts(value: unknown): Array<{ artifact_id: string; media_type: string }> {
  if (Array.isArray(value)) return value.flatMap(findArtifacts)
  if (!value || typeof value !== 'object') return []
  const record = value as Record<string, unknown>
  const found = typeof record.artifact_id === 'string' && typeof record.media_type === 'string'
    ? [{ artifact_id: record.artifact_id, media_type: record.media_type }]
    : []
  return [...found, ...Object.values(record).flatMap(findArtifacts)]
}

export function App() {
  const [runs, setRuns] = useState<RunSummary[]>([])
  const [platforms, setPlatforms] = useState<string[]>([])
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null)
  const [runDetail, setRunDetail] = useState<RunDetail | null>(null)
  const [workflow, setWorkflow] = useState<Workflow | null>(null)
  const [selectedNodeId, setSelectedNodeId] = useState<NodeId>('idea')
  const [brief, setBrief] = useState('')
  const [executionMode, setExecutionMode] = useState<'automatic' | 'manual'>('automatic')
  const [outputMode, setOutputMode] = useState<OutputMode>('readable')
  const [selectedPlatforms, setSelectedPlatforms] = useState<string[]>([])
  const [platformProfiles, setPlatformProfiles] = useState<Record<string, PlatformProfile>>({})
  const [imageCount, setImageCount] = useState(1)
  const [imageSizes, setImageSizes] = useState<Record<string, string[]>>({})
  const [loading, setLoading] = useState(true)
  const [pending, setPending] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const historyButton = useRef<HTMLButtonElement>(null)
  const drawerCloseButton = useRef<HTMLButtonElement>(null)
  const historyWasOpen = useRef(false)

  const refreshRuns = useCallback(async () => {
    const page = await request<{ items: RunSummary[] }>('/studio/runs?limit=50')
    setRuns(page.items)
  }, [])

  const loadRun = useCallback(async (runId: string) => {
    const [nextWorkflow, detail] = await Promise.all([
      request<Workflow>(`/studio/runs/${encodeURIComponent(runId)}/workflow`),
      request<RunDetail>(`/studio/runs/${encodeURIComponent(runId)}`),
    ])
    setWorkflow(nextWorkflow)
    setRunDetail(detail)
    setSelectedRunId(runId)
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      request<{ items: RunSummary[] }>('/studio/runs?limit=50'),
      request<PlatformData>('/studio/platforms'),
    ]).then(([runPage, platformData]) => {
      if (!active) return
      setRuns(runPage.items)
      const names = Object.keys(platformData.platforms)
      setPlatforms(names)
      setPlatformProfiles(platformData.platforms)
      const defaultImageCount = platformData.defaults?.images_per_platform ?? 1
      setImageCount(defaultImageCount >= 1 && defaultImageCount <= 10 ? defaultImageCount : 1)
      setSelectedPlatforms(names.slice(0, 1))
      const activeRun = runPage.items.find((run) =>
        ['queued', 'running', 'ready', 'awaiting_approval', 'awaiting_review', 'failed', 'interrupted'].includes(run.status),
      )
      if (activeRun) void loadRun(activeRun.run_id)
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : 'Không tải được Studio')
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [loadRun])

  useEffect(() => {
    if (!historyOpen) {
      if (historyWasOpen.current) historyButton.current?.focus()
      historyWasOpen.current = false
      return
    }
    historyWasOpen.current = true
    drawerCloseButton.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setHistoryOpen(false)
        return
      }
      if (event.key !== 'Tab') return
      const drawer = document.getElementById('run-history')
      const focusable = drawer?.querySelectorAll<HTMLElement>(
        'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled])',
      )
      if (!focusable?.length) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [historyOpen])

  useEffect(() => {
    if (!selectedRunId || !workflow || !['queued', 'running'].includes(workflow.status)) return
    const timer = window.setInterval(() => {
      void loadRun(selectedRunId).catch((cause: unknown) => setError(cause instanceof Error ? cause.message : 'Không cập nhật được run'))
      void refreshRuns().catch(() => undefined)
    }, 2500)
    return () => window.clearInterval(timer)
  }, [loadRun, refreshRuns, selectedRunId, workflow])

  const selectedNode = useMemo(
    () => workflow?.nodes.find((node) => node.id === selectedNodeId),
    [selectedNodeId, workflow],
  )
  const nodeArtifacts = useMemo(() => {
    const seen = new Set<string>()
    return (selectedNode?.attempts ?? []).flatMap((attempt) => findArtifacts(attempt.output)).filter((artifact) => {
      if (seen.has(artifact.artifact_id)) return false
      seen.add(artifact.artifact_id)
      return true
    })
  }, [selectedNode])
  const nextManualStep = useMemo(() => {
    const latest = new Map<string, RunStep>()
    for (const step of runDetail?.steps ?? []) {
      if (!latest.has(step.step_id) || latest.get(step.step_id)!.attempt < step.attempt) {
        latest.set(step.step_id, step)
      }
    }
    return manualStepOrder.find((stepId) => latest.get(stepId)?.state.status !== 'succeeded') ?? null
  }, [runDetail])
  const failedStep = latestFailedStep(runDetail?.steps ?? [])
  const researchAttempt = [...(workflow?.nodes.find((node) => node.id === 'research')?.attempts ?? [])]
    .reverse()
    .find((attempt) => attempt.output && typeof attempt.output === 'object' && Array.isArray((attempt.output as Record<string, unknown>).sources))
  const approvalAttempt = [...(workflow?.nodes.find((node) => node.id === 'approval')?.attempts ?? [])]
    .reverse()
    .find((attempt) => attempt.output && typeof attempt.output === 'object')
  const resourceArtifact = (approvalAttempt?.output as {
    resource_artifact?: { artifact_id: string; media_type: string } | null
  } | undefined)?.resource_artifact
  const researchResult = researchAttempt?.output as {
    sources: Array<{ source_id: string; title: string; url: string; excerpt: string }>
  } | undefined
  const failedImageVariants = useMemo(() => {
    if (selectedNodeId !== 'image') return []
    const imageAttempt = [...(selectedNode?.attempts ?? [])].reverse().find((attempt) => attempt.step_id === 'generate_image')
    const output = imageAttempt?.output
    if (!output || typeof output !== 'object' || !Array.isArray((output as Record<string, unknown>).variants)) return []
    return ((output as { variants: unknown[] }).variants).filter((item): item is ImageVariant => Boolean(
      item && typeof item === 'object' &&
      typeof (item as ImageVariant).variant_id === 'string' &&
      (item as ImageVariant).status === 'failed'
    ))
  }, [selectedNode, selectedNodeId])
  const createNew = () => {
    setSelectedRunId(null)
    setRunDetail(null)
    setWorkflow(null)
    setSelectedNodeId('idea')
    setBrief('')
    setExecutionMode('automatic')
    setError(null)
    setHistoryOpen(false)
  }

  async function createRun(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!brief.trim() || selectedPlatforms.length === 0 || pending) return
    setPending(true)
    setError(null)
    try {
      const contentOptions = {
        platforms: selectedPlatforms.map((platform) => ({
          platform,
          format: 'feed',
          target_chars: platformProfiles[platform]?.copy_config?.max_chars ?? 1200,
        })),
        image_variants: selectedPlatforms.flatMap((platform) => {
          const profile = platformProfiles[platform]
          const options = resolutionsFor(profile)
          return Array.from({ length: imageCount }, (_, index) => {
            const size = imageSizes[platform]?.[index] ?? options[0].value
            const [width, height] = size.split('x').map(Number)
            return {
              variant_id: `${platform}-${index + 1}`,
              width,
              height,
              layout: profile?.image?.style_hint ?? `Social image for ${platform}`,
              platform,
            }
          })
        }),
      }
      const accepted = await request<{ run_id: string }>('/studio/runs', {
        method: 'POST',
        body: JSON.stringify({ brief: brief.trim(), content_options: contentOptions, execution_mode: executionMode }),
      })
      await loadRun(accepted.run_id)
      setSelectedNodeId('idea')
      await refreshRuns()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không tạo được run')
    } finally { setPending(false) }
  }

  async function advanceManualStep() {
    if (!selectedRunId || !nextManualStep || pending) return
    setPending(true)
    setError(null)
    const path = `/studio/runs/${encodeURIComponent(selectedRunId)}/steps/next`
    const targetStep = nextManualStep === 'input' ? 'research_web' : nextManualStep
    try {
      if (nextManualStep === 'input') {
        await request(path, { method: 'POST', body: JSON.stringify({ expected_step_id: 'input' }) })
        await loadRun(selectedRunId)
      }
      await request(path, { method: 'POST', body: JSON.stringify({ expected_step_id: targetStep }) })
      await loadRun(selectedRunId)
      await refreshRuns()
      if (nextManualStep === 'input') setSelectedNodeId('research')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Thao tác không thành công')
      await loadRun(selectedRunId).catch(() => undefined)
      await refreshRuns().catch(() => undefined)
    } finally { setPending(false) }
  }

  async function nodeAction(path: string, body?: Record<string, unknown>) {
    if (!selectedRunId || pending) return
    setPending(true)
    setError(null)
    try {
      await request(path, { method: 'POST', ...(body ? { body: JSON.stringify(body) } : {}) })
      await loadRun(selectedRunId)
      await refreshRuns()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Thao tác không thành công')
    } finally { setPending(false) }
  }

  function selectRun(runId: string) {
    setHistoryOpen(false)
    setError(null)
    setSelectedNodeId('idea')
    void loadRun(runId).catch((cause: unknown) => setError(cause instanceof Error ? cause.message : 'Không tải được run'))
  }

  if (loading) return <main className="loading-screen" role="status">Đang tải wiseAI Studio…</main>

  return (
    <div className="app-shell">
      <header className="topbar" inert={historyOpen}>
        <a className="brand" href="/" aria-label="wiseAI Studio trang chủ"><span className="brand-mark">w</span><span>wiseAI <b>STUDIO</b></span></a>
        <div className="topbar-actions">
          <button ref={historyButton} className="quiet-button" type="button" aria-expanded={historyOpen} aria-controls="run-history" onClick={() => setHistoryOpen((open) => !open)}>Lịch sử <span className="count-pill">{runs.length}</span></button>
          <button className="primary-button compact" type="button" onClick={createNew}><span aria-hidden="true">＋</span> Luồng mới</button>
        </div>
      </header>

      {historyOpen && <button className="scrim" type="button" aria-label="Đóng lịch sử" onClick={() => setHistoryOpen(false)} />}
      <aside id="run-history" className={`history-drawer${historyOpen ? ' is-open' : ''}`} role={historyOpen ? 'dialog' : undefined} aria-modal={historyOpen || undefined} aria-labelledby="history-title" aria-hidden={!historyOpen} inert={!historyOpen}>
        <div className="drawer-heading"><div><p className="eyebrow">WORKSPACE</p><h2 id="history-title">Lịch sử</h2></div><button ref={drawerCloseButton} className="quiet-button" type="button" onClick={() => setHistoryOpen(false)}>Đóng</button></div>
        <button className="new-run-card" type="button" onClick={createNew}><span className="plus-mark">＋</span><span><b>Tạo luồng mới</b><small>Bắt đầu từ một brief</small></span></button>
        <div className="history-list" aria-label="Các lần chạy">
          {runs.length === 0 ? <p className="empty-copy">Chưa có run nào. Tạo luồng đầu tiên để bắt đầu.</p> : runs.map((run) => (
            <button className={`history-item${run.run_id === selectedRunId ? ' is-active' : ''}`} type="button" key={run.run_id} onClick={() => selectRun(run.run_id)}>
              <span className={`status-dot status-${run.status}`} aria-hidden="true" />
              <span className="history-item-copy"><b>{run.run_id.slice(0, 12)}</b><small>{dateLabel(run.created_at)}</small></span>
              <span className="history-status">{statusLabels[run.status] ?? run.status}</span>
            </button>
          ))}
        </div>
        <div className="drawer-footer"><span className="online-dot" /> API backend</div>
      </aside>

      <main className="main-content" inert={historyOpen}>
        <div className="page-heading">
          <div><p className="eyebrow">WISEAI · WORKFLOW STUDIO</p><h1>{selectedRunId ? 'Studio pipeline' : 'Từ brief đến nội dung'}</h1><p className="page-intro">Tạo, theo dõi và kiểm soát từng bước trong pipeline nội dung.</p></div>
          {selectedRunId && <div className="page-controls">
            {runDetail?.execution_mode === 'manual' && nextManualStep && ['ready', 'awaiting_review', 'failed'].includes(runDetail.status) && (nextManualStep !== 'generate_image' || runDetail.status !== 'failed') && <><button className="primary-button" type="button" disabled={pending} onClick={() => void advanceManualStep()}>{pending ? 'Đang chạy…' : runDetail.status === 'failed' ? `Thử lại: ${manualStepLabels[nextManualStep]}` : `Chạy bước tiếp: ${manualStepLabels[nextManualStep === 'input' ? 'research_web' : nextManualStep]}`}</button>{nextManualStep === 'input' && <small className="brief-disclosure">Bước Nghiên cứu gửi brief tới Exa và dùng credit theo gói.</small>}</>}
            {runDetail?.execution_mode === 'automatic' && workflow?.status === 'failed' && failedStep && failedStep !== 'generate_image' && <button className="primary-button" type="button" disabled={pending} onClick={() => void nodeAction(`/studio/runs/${encodeURIComponent(selectedRunId)}/resume`)}>{pending ? 'Đang thử lại…' : 'Thử lại bước lỗi'}</button>}
            {failedStep === 'generate_image' && workflow?.status === 'failed' && <button className="secondary-button" type="button" onClick={() => setSelectedNodeId('image')}>Xem ảnh lỗi</button>}
            <span className={`run-badge status-${workflow?.status ?? 'idle'}`}><span className="status-dot" />{statusLabels[workflow?.status ?? ''] ?? workflow?.status ?? 'Đang tải'}</span>
          </div>}
        </div>
        {error && <div className="error-banner" role="alert"><span>{error}</span><button type="button" onClick={() => setError(null)} aria-label="Đóng thông báo">Đóng</button></div>}
        {selectedRunId && runDetail && <section className="run-input-panel" aria-labelledby="run-input-title">
          <div className="run-input-heading"><div><p className="eyebrow">ĐẦU VÀO ĐÃ LƯU</p><h2 id="run-input-title">Nội dung của luồng</h2></div><span>{runDetail.execution_mode === 'manual' ? 'Từng bước' : 'Tự động'}</span></div>
          <p className="saved-brief">{runDetail.brief || 'Run này không có brief lưu trữ.'}</p>
          <div className="run-input-meta">
            <div><b>Nền tảng</b><span>{runDetail.content_options?.platforms.map((item) => item.platform).join(', ') || 'Không có dữ liệu'}</span></div>
            <div><b>Ảnh</b><span>{runDetail.content_options?.image_variants.length ? `${runDetail.content_options.image_variants.length} ảnh` : 'Không có cấu hình ảnh'}</span>
              {runDetail.content_options?.image_variants.map((variant) => <small key={variant.variant_id}>{variant.platform ? `${variant.platform}: ` : ''}{variant.width} × {variant.height}</small>)}
            </div>
          </div>
        </section>}
        {!selectedRunId && <form className="start-panel" onSubmit={(event) => void createRun(event)}>
          <label htmlFor="brief">Bạn muốn tạo nội dung gì?</label>
          <textarea id="brief" value={brief} onChange={(event) => setBrief(event.target.value)} maxLength={20000} rows={4} placeholder="Mô tả chủ đề, người đọc và điều bạn muốn truyền tải…" required />
          <div className="start-options">
            <fieldset><legend>Nền tảng</legend><div className="platform-list">{platforms.map((platform) => <label key={platform}><input type="checkbox" checked={selectedPlatforms.includes(platform)} onChange={() => setSelectedPlatforms((current) => current.includes(platform) ? current.filter((item) => item !== platform) : [...current, platform])} />{platform}</label>)}</div></fieldset>
            <fieldset className="image-settings-fieldset">
              <legend>Ảnh cho mỗi bài viết</legend>
              <label className="image-count-control" htmlFor="image-count">Số ảnh mỗi nền tảng
                <select id="image-count" value={imageCount} onChange={(event) => setImageCount(Number(event.target.value))}>
                  {Array.from({ length: 10 }, (_, index) => <option key={index + 1} value={index + 1}>{index + 1}</option>)}
                </select>
              </label>
              {selectedPlatforms.length > 0 && <div className="platform-image-settings">
                {selectedPlatforms.map((platform) => <section className="platform-image-card" key={platform} aria-label={`Cấu hình ảnh ${platform}`}>
                  <h3>{platform} <span>{imageCount} ảnh</span></h3>
                  <div className="image-size-list">{Array.from({ length: imageCount }, (_, index) => {
                    const options = resolutionsFor(platformProfiles[platform])
                    const selectedSize = imageSizes[platform]?.[index] ?? options[0].value
                    return <label className="image-size-control" key={index}><span>Ảnh {index + 1}</span>
                      <select aria-label={`Kích thước ảnh ${index + 1} · ${platform}`} value={selectedSize} onChange={(event) => setImageSizes((current) => ({
                        ...current,
                        [platform]: Array.from({ length: imageCount }, (_, item) => item === index ? event.target.value : current[platform]?.[item] ?? options[0].value),
                      }))}>{options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select>
                    </label>
                  })}</div>
                </section>)}
              </div>}
              <p className="image-quality-note">Yêu cầu tạo ảnh chất lượng cao. Ảnh nhỏ hơn kích thước chọn sẽ không bị phóng mờ. Tổng: {imageCount * selectedPlatforms.length} ảnh.</p>
            </fieldset>
            <fieldset className="mode-fieldset"><legend>Chế độ chạy</legend><div className="mode-options">
              <label className={`mode-choice${executionMode === 'automatic' ? ' is-selected' : ''}`}><input type="radio" name="execution-mode" checked={executionMode === 'automatic'} onChange={() => setExecutionMode('automatic')} /><span><b>Tự động</b><small>Chạy liên tục, dừng tại bước duyệt</small></span></label>
              <label className={`mode-choice${executionMode === 'manual' ? ' is-selected' : ''}`}><input type="radio" name="execution-mode" checked={executionMode === 'manual'} onChange={() => setExecutionMode('manual')} /><span><b>Từng bước</b><small>Bạn chủ động kích hoạt từng bước</small></span></label>
            </div></fieldset>
            <button className="primary-button create-button" type="submit" disabled={pending || !brief.trim() || selectedPlatforms.length === 0}>{pending ? 'Đang tạo…' : 'Bắt đầu pipeline'} <span aria-hidden="true">→</span></button>
          </div>
        </form>}

        <section className="canvas-panel" aria-labelledby="canvas-title">
          <div className="canvas-toolbar"><div><h2 id="canvas-title">Canvas quy trình</h2><p>{selectedRunId ? `Run ${selectedRunId.slice(0, 12)}` : 'Bắt đầu bằng brief, các bước sau sẽ được điều phối bởi backend.'}</p></div><button type="button" className="quiet-button" onClick={() => { void refreshRuns().catch((cause: unknown) => setError(cause instanceof Error ? cause.message : 'Không tải được lịch sử')); if (selectedRunId) void loadRun(selectedRunId).catch((cause: unknown) => setError(cause instanceof Error ? cause.message : 'Không tải được run')) }}>Làm mới</button></div>
          <div className="workflow-scroll" tabIndex={0} aria-label="Các bước trong pipeline">
            <ol className="workflow-track">
              {nodeOrder.map((id, index) => {
                const node = workflow?.nodes.find((item) => item.id === id)
                const status = node?.status ?? (selectedRunId ? 'locked' : 'idle')
                return <li className="workflow-slot" key={id}>
                  {index > 0 && <span className={`connector${status === 'locked' ? ' is-muted' : ''}`} aria-hidden="true" />}
                  <article className={`workflow-node${selectedNodeId === id ? ' is-selected' : ''} status-${status}`}>
                    <button type="button" className="node-select" onClick={() => setSelectedNodeId(id)} aria-pressed={selectedNodeId === id}>
                      <span className="node-topline"><span className="node-index">{String(index + 1).padStart(2, '0')}</span><span className={`node-state status-${status}`}><span className="status-dot" />{statusLabels[status] ?? status}</span></span>
                      <span className="node-title">{nodeInfo[id].title}</span><span className="node-description">{nodeInfo[id].description}</span>
                    </button>
                    {id === 'idea' && selectedRunId ? <div className="node-summary"><b>Brief</b><p>{runDetail?.brief || 'Không có brief'}</p><small>{runDetail?.execution_mode === 'manual' ? 'Từng bước' : 'Tự động'}</small></div> : <div className="node-summary"><span>{node?.attempts.length ? `${node.attempts.length} bước xử lý` : node?.dependencies.length ? 'Chờ bước phụ thuộc' : selectedRunId ? 'Sẵn sàng nhận dữ liệu' : 'Bắt đầu bằng brief'}</span>{node?.latest_version && <small>Phiên bản {node.latest_version}</small>}</div>}
                  </article>
                </li>
              })}
            </ol>
          </div>
          <div className="canvas-legend"><span><i className="legend-dot done" />Hoàn tất</span><span><i className="legend-dot active" />Đang xử lý</span><span><i className="legend-dot waiting" />Đang chờ</span></div>
        </section>

        <section className="details-panel" id="details-panel" aria-labelledby="details-title">
          <div className="details-heading"><div><p className="eyebrow">CHI TIẾT BƯỚC</p><h2 id="details-title">{nodeInfo[selectedNodeId].title}</h2><p>{nodeInfo[selectedNodeId].description}</p></div>{selectedNode && <span className={`run-badge status-${selectedNode.status}`}><span className="status-dot" />{statusLabels[selectedNode.status] ?? selectedNode.status}</span>}</div>
          {!selectedRunId ? <div className="inspector-empty">Chọn một bước để xem trạng thái và kết quả.</div> : <>
            {selectedNodeId === 'approval' && selectedNode?.status === 'awaiting_approval' && <div className="action-row"><p>Kiểm tra nghiên cứu rồi cho phép pipeline tiếp tục.</p><button className="primary-button" type="button" disabled={pending || !workflow?.nodes.find((node) => node.id === 'research')?.latest_version} onClick={() => { const version = workflow?.nodes.find((node) => node.id === 'research')?.latest_version; if (version) void nodeAction(`/studio/runs/${encodeURIComponent(selectedRunId)}/research/approve`, { research_version: version }) }}>{pending ? 'Đang duyệt…' : 'Duyệt nghiên cứu'}</button></div>}
            {runDetail?.execution_mode === 'automatic' && selectedNode && ['succeeded', 'stale'].includes(selectedNode.status) && ['research', 'analysis', 'content', 'image'].includes(selectedNodeId) && <div className="action-row"><p>{selectedNode.status === 'stale' ? 'Kết quả phụ thuộc đã thay đổi.' : 'Tạo phiên bản mới cho bước này và các bước phụ thuộc.'}</p><button className="secondary-button" type="button" disabled={pending} onClick={() => void nodeAction(`/studio/runs/${encodeURIComponent(selectedRunId)}/nodes/${selectedNodeId}/regenerate`)}>{pending ? 'Đang chạy…' : 'Tạo lại bước này'}</button></div>}
            {failedImageVariants.length > 0 && <div className="retry-list"><div><h3>Ảnh chưa tạo được</h3><p>Thử lại từng ảnh lỗi, các ảnh đã hoàn tất sẽ được giữ nguyên.</p></div>{failedImageVariants.map((variant) => <div className="retry-item" key={variant.variant_id}><span><b>{variant.variant_id}</b>{variant.platform && <small>{variant.platform}</small>}{variant.error?.message && <small>{localizedError(variant.error.message)}</small>}</span><button className="secondary-button compact" type="button" disabled={pending} onClick={() => { const platform = variant.platform ? `?platform=${encodeURIComponent(variant.platform)}` : ''; void nodeAction(`/studio/runs/${encodeURIComponent(selectedRunId)}/image-variants/${encodeURIComponent(variant.variant_id)}/retry${platform}`) }}>{pending ? 'Đang thử…' : 'Thử lại ảnh'}</button></div>)}</div>}
            {selectedNodeId === 'research' && researchResult && <section className="research-resources" aria-labelledby="research-resources-title">
              <div className="research-resources-heading"><h3 id="research-resources-title">Tài nguyên để duyệt</h3>{resourceArtifact && <a href={`/studio/artifacts/${encodeURIComponent(resourceArtifact.artifact_id)}`} download={`research-${selectedRunId}.json`}>Tải danh sách nguồn đã duyệt</a>}</div>
              {researchResult.sources.length === 0 ? <p>Không tìm thấy nguồn.</p> : <ul>{researchResult.sources.map((source) => {
                let safeUrl = false
                try { safeUrl = ['http:', 'https:'].includes(new URL(source.url).protocol) } catch { /* malformed legacy source */ }
                return safeUrl ? <li key={source.source_id}><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a><p>{source.excerpt}</p></li> : null
              })}</ul>}
            </section>}
            <div className="output-card">
              <div className="output-heading"><div><b>Kết quả</b><span>{selectedNode?.attempts.length ? `${selectedNode.attempts.length} phiên bản` : 'Chưa có kết quả'}</span></div><div className="output-controls">
                {selectedNode?.attempts.some((attempt) => attempt.stale) && <span className="stale-label">Có phiên bản cũ</span>}
                <div className="format-toggle" role="group" aria-label="Định dạng kết quả"><button type="button" aria-pressed={outputMode === 'readable'} onClick={() => setOutputMode('readable')}>Dễ đọc</button><button type="button" aria-pressed={outputMode === 'json'} onClick={() => setOutputMode('json')}>JSON</button></div>
              </div></div>
              {selectedNode?.attempts.length ? <div className="attempt-list">{[...selectedNode.attempts].reverse().map((attempt, index) => <details className="attempt-card" key={`${attempt.step_id}-${attempt.attempt}`} open={index === 0}>
                <summary><span><b>{manualStepLabels[attempt.step_id] ?? attempt.step_id}</b><small>Lần {attempt.attempt}{attempt.stale ? ' · phiên bản cũ' : ''}</small></span><span className={`run-badge status-${attempt.status}`}><span className="status-dot" />{statusLabels[attempt.status] ?? attempt.status}</span></summary>
                {attempt.state.error && <div className="attempt-error"><b>{localizedError(attempt.state.error.message)}</b><small>Mã lỗi: {attempt.state.error.code}</small></div>}
                <pre>{outputText(attempt.output, outputMode)}</pre>
              </details>)}</div> : <div className="inspector-empty">Bước này chưa có dữ liệu đầu ra.</div>}
            </div>
            {nodeArtifacts.length > 0 && <div className="artifact-grid" aria-label="Tệp đầu ra của node">{nodeArtifacts.map((artifact) => artifact.media_type.startsWith('image/') ? <a className="artifact-preview" href={`/studio/artifacts/${encodeURIComponent(artifact.artifact_id)}`} target="_blank" rel="noreferrer" key={artifact.artifact_id}><img src={`/studio/artifacts/${encodeURIComponent(artifact.artifact_id)}`} alt={`Ảnh đầu ra ${artifact.artifact_id.slice(0, 8)}`} loading="lazy" /><span>Mở ảnh</span></a> : <a className="artifact-link" href={`/studio/artifacts/${encodeURIComponent(artifact.artifact_id)}`} key={artifact.artifact_id}>Tải tệp · {artifact.media_type}</a>)}</div>}
          </>}
        </section>
        <footer className="page-footer">wiseAI Studio <span>·</span> Nội dung được xử lý bởi pipeline FastAPI hiện có.</footer>
      </main>
    </div>
  )
}
