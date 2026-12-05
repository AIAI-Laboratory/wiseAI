import { StudioApiError } from '../../api/client'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { StudioApi } from '../../api/client'
import type {
  Conversation,
  ConversationEvent,
  ConversationRunSummary,
  CreateRunRequest,
  CreateStepTestRequest,
  EventPage,
  HealthResponse,
  LlmHealthResponse,
  LlmModel,
  LlmProbeResponse,
  Message,
  PipelineConfigResponse,
  PipelineResponse,
  PlatformsResponse,
  RunDetail,
} from '../../api/types'

const PAGE_SIZE = 50
const ACTIVE_RUN_STATUSES = new Set(['queued', 'running'])

function requestId(): string {
  return crypto.randomUUID()
}

function messageFromError(cause: unknown, fallback: string): string {
  return cause instanceof Error ? cause.message : fallback
}

function mergeFirstPage<T, K extends string | number>(
  current: T[],
  page: T[],
  key: (item: T) => K
): T[] {
  const pageIds = new Set(page.map(key))
  return [...page, ...current.filter((item) => !pageIds.has(key(item)))]
}

function appendUnique<T, K extends string | number>(
  current: T[],
  page: T[],
  key: (item: T) => K
): T[] {
  const ids = new Set(current.map(key))
  return [...current, ...page.filter((item) => !ids.has(key(item)))]
}

function mergeMessages(
  current: Message[],
  incoming: Message[]
): Message[] {
  const byId = new Map(current.map((message) => [message.id, message]))
  for (const message of incoming) byId.set(message.id, message)
  return [...byId.values()].sort((left, right) => left.id - right.id)
}

function mergeEvents(
  current: ConversationEvent[],
  incoming: ConversationEvent[]
): ConversationEvent[] {
  const byId = new Map(current.map((event) => [event.id, event]))
  for (const event of incoming) byId.set(event.id, event)
  return [...byId.values()].sort((left, right) => left.id - right.id)
}

interface EventRead {
  items: ConversationEvent[]
  cursor: number
}

async function readEventPages(
  api: StudioApi,
  conversationId: string,
  afterId: number
): Promise<EventRead> {
  const items: ConversationEvent[] = []
  let cursor = afterId

  while (true) {
    const page: EventPage = await api.listEvents(
      conversationId,
      cursor,
      PAGE_SIZE
    )
    items.push(...page.items)
    const lastEventId = page.items.reduce(
      (lastId, event) => Math.max(lastId, event.id),
      cursor
    )
    const nextCursor = page.next_after_id
    if (
      nextCursor === null ||
      nextCursor <= cursor ||
      page.items.length === 0
    ) {
      return { items, cursor: lastEventId }
    }
    cursor = nextCursor
  }
}

export interface StudioState {
  conversations: Conversation[]
  selectedConversationId: string | null
  messages: Message[]
  events: ConversationEvent[]
  runs: ConversationRunSummary[]
  selectedRun: RunDetail | null
  platforms: PlatformsResponse | null
  pipeline: PipelineResponse | null
  pipelineConfig: PipelineConfigResponse | null
  health: HealthResponse | null
  llmHealth: LlmHealthResponse | null
  llmProbe: LlmProbeResponse | null
  conversationNextOffset: number | null
  runNextOffset: number | null
  loading: boolean
  conversationLoading: boolean
  loadingMoreConversations: boolean
  loadingMoreRuns: boolean
  actionPending: boolean
  healthPending: boolean
  probePending: boolean
  pipelineConfigPending: boolean
  syncing: boolean
  lastSyncedAt: string | null
  error: string | null
  deleteError: string | null
  syncError: string | null
  selectConversation: (id: string) => void
  createConversation: () => Promise<void>
  deleteConversation: (id: string) => Promise<boolean>
  sendMessage: (content: string) => Promise<boolean>
  createRun: (
    request: CreateRunRequest,
    inConversation: boolean
  ) => Promise<void>
  testStep: (request: CreateStepTestRequest) => Promise<void>
  savePipelineConfig: (
    steps: PipelineConfigResponse['steps']
  ) => Promise<void>
  openRun: (runId: string) => Promise<void>
  refreshRun: () => Promise<void>
  advanceRun: (
    stepId: string,
    approvedOutput?: Record<string, unknown>
  ) => Promise<void>
  resumeRun: () => Promise<void>
  retryVariant: (variantId: string, platform?: string) => Promise<void>
  clearRun: () => void
  refreshConversation: () => Promise<void>
  syncNow: () => Promise<void>
  refreshHealth: () => Promise<void>
  checkLlmModels: (models: LlmModel[]) => Promise<void>
  loadMoreConversations: () => Promise<void>
  loadMoreRuns: () => Promise<void>
}

export function useStudio(api: StudioApi): StudioState {
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [selectedConversationId, setSelectedConversationId] = useState<
    string | null
  >(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [events, setEvents] = useState<ConversationEvent[]>([])
  const [runs, setRuns] = useState<ConversationRunSummary[]>([])
  const [selectedRun, setSelectedRun] = useState<RunDetail | null>(null)
  const [platforms, setPlatforms] = useState<PlatformsResponse | null>(null)
  const [pipeline, setPipeline] = useState<PipelineResponse | null>(null)
  const [pipelineConfig, setPipelineConfig] =
    useState<PipelineConfigResponse | null>(null)
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [llmHealth, setLlmHealth] = useState<LlmHealthResponse | null>(null)
  const [llmProbe, setLlmProbe] = useState<LlmProbeResponse | null>(null)
  const [conversationNextOffset, setConversationNextOffset] = useState<
    number | null
  >(null)
  const [runNextOffset, setRunNextOffset] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [conversationLoading, setConversationLoading] = useState(false)
  const [loadingMoreConversations, setLoadingMoreConversations] =
    useState(false)
  const [loadingMoreRuns, setLoadingMoreRuns] = useState(false)
  const [actionPending, setActionPending] = useState(false)
  const [healthPending, setHealthPending] = useState(false)
  const [probePending, setProbePending] = useState(false)
  const [pipelineConfigPending, setPipelineConfigPending] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [syncError, setSyncError] = useState<string | null>(null)

  const selectedIdRef = useRef<string | null>(null)
  const selectedRunRef = useRef<RunDetail | null>(null)
  const eventCursorRef = useRef(new Map<string, number>())
  const eventCacheRef = useRef(new Map<string, ConversationEvent[]>())
  const messageCacheRef = useRef(new Map<string, Message[]>())
  const conversationLoadRef = useRef(0)
  const conversationEpochRef = useRef(0)
  const openRunRequestRef = useRef(0)
  const deleteInFlightRef = useRef(false)
  const syncPromiseRef = useRef<Promise<void> | null>(null)

  const rememberMessages = useCallback((id: string, incoming: Message[]) => {
    const merged = mergeMessages(messageCacheRef.current.get(id) ?? [], incoming)
    messageCacheRef.current.set(id, merged)
    if (selectedIdRef.current === id) setMessages(merged)
  }, [])

  const rememberEvents = useCallback(
    (id: string, incoming: ConversationEvent[]) => {
      const merged = mergeEvents(eventCacheRef.current.get(id) ?? [], incoming)
      eventCacheRef.current.set(id, merged)
      const lastId = merged.reduce(
        (cursor, event) => Math.max(cursor, event.id),
        eventCursorRef.current.get(id) ?? 0
      )
      eventCursorRef.current.set(id, lastId)
      if (selectedIdRef.current === id) setEvents(merged)

      const chatMessages = incoming
        .filter((event) => event.kind === 'chat')
        .map((event) => event.data as Message)
      if (chatMessages.length > 0) rememberMessages(id, chatMessages)
    },
    [rememberMessages]
  )

  const setSelectedRunValue = useCallback((run: RunDetail | null) => {
    selectedRunRef.current = run
    setSelectedRun(run)
  }, [])

  const loadConversation = useCallback(
    async (conversationId: string): Promise<string[]> => {
      const request = ++conversationLoadRef.current
      const cursor = eventCursorRef.current.get(conversationId) ?? 0
      setConversationLoading(true)

      const [messageResult, eventResult] = await Promise.allSettled([
        api.listMessages(conversationId),
        readEventPages(api, conversationId, cursor),
      ])
      const errors: string[] = []

      if (messageResult.status === 'fulfilled') {
        rememberMessages(conversationId, messageResult.value.items)
      } else {
        errors.push(
          `Tin nhắn: ${messageFromError(
            messageResult.reason,
            'Không tải được tin nhắn'
          )}`
        )
      }

      if (eventResult.status === 'fulfilled') {
        rememberEvents(conversationId, eventResult.value.items)
        eventCursorRef.current.set(
          conversationId,
          Math.max(
            eventCursorRef.current.get(conversationId) ?? 0,
            eventResult.value.cursor
          )
        )
      } else {
        errors.push(
          `Sự kiện: ${messageFromError(
            eventResult.reason,
            'Không tải được sự kiện'
          )}`
        )
      }

      if (request === conversationLoadRef.current)
        setConversationLoading(false)
      return errors
    },
    [api, rememberEvents, rememberMessages]
  )

  const selectConversation = useCallback(
    (id: string) => {
      selectedIdRef.current = id
      setSelectedConversationId(id)
      setMessages(messageCacheRef.current.get(id) ?? [])
      setEvents(eventCacheRef.current.get(id) ?? [])
      void loadConversation(id).then((errors) => {
        if (selectedIdRef.current === id)
          setSyncError(errors.length > 0 ? errors.join(' · ') : null)
      })
    },
    [loadConversation]
  )

  const refreshConversation = useCallback(async () => {
    const id = selectedIdRef.current
    if (!id) return
    const errors = await loadConversation(id)
    if (selectedIdRef.current === id)
      setSyncError(errors.length > 0 ? errors.join(' · ') : null)
  }, [loadConversation])

  useEffect(() => {
    let cancelled = false

    async function loadInitial() {
      setLoading(true)
      const results = await Promise.allSettled([
        api.listConversations(PAGE_SIZE, 0),
        api.listRuns(PAGE_SIZE, 0),
        api.getHealth(),
        api.getLlmHealth(),
        api.getPlatforms(),
        api.getPipeline(),
        api.getPipelineConfig(),
      ])
      if (cancelled) return

      const errors: string[] = []
      const [
        conversationResult,
        runResult,
        healthResult,
        llmHealthResult,
        platformsResult,
        pipelineResult,
        configResult,
      ] = results

      if (conversationResult.status === 'fulfilled') {
        setConversations((current) =>
          mergeFirstPage(
            current,
            conversationResult.value.items,
            (item) => item.id
          )
        )
        setConversationNextOffset(conversationResult.value.next_offset)
      } else {
        errors.push(
          `Hội thoại: ${messageFromError(
            conversationResult.reason,
            'Không tải được hội thoại'
          )}`
        )
      }

      if (runResult.status === 'fulfilled') {
        setRuns((current) =>
          mergeFirstPage(
            current,
            runResult.value.items,
            (item) => item.run_id
          )
        )
        setRunNextOffset(runResult.value.next_offset)
      } else {
        errors.push(
          `Run: ${messageFromError(runResult.reason, 'Không tải được run')}`
        )
      }

      if (healthResult.status === 'fulfilled') {
        setHealth(healthResult.value)
      } else {
        errors.push(
          `API: ${messageFromError(healthResult.reason, 'Không kết nối được API')}`
        )
      }
      if (llmHealthResult.status === 'fulfilled') {
        setLlmHealth(llmHealthResult.value)
      } else {
        errors.push(
          `LLM: ${messageFromError(
            llmHealthResult.reason,
            'Không kết nối được dịch vụ LLM'
          )}`
        )
      }
      if (platformsResult.status === 'fulfilled') {
        setPlatforms(platformsResult.value)
      } else {
        errors.push(
          `Nền tảng: ${messageFromError(
            platformsResult.reason,
            'Không tải được cấu hình nền tảng'
          )}`
        )
      }
      if (pipelineResult.status === 'fulfilled') {
        setPipeline(pipelineResult.value)
      } else {
        errors.push(
          `Pipeline: ${messageFromError(
            pipelineResult.reason,
            'Không tải được pipeline'
          )}`
        )
      }
      if (configResult.status === 'fulfilled') {
        setPipelineConfig(configResult.value)
      } else {
        errors.push(
          `Cấu hình pipeline: ${messageFromError(
            configResult.reason,
            'Không tải được cấu hình pipeline'
          )}`
        )
      }

      if (
        conversationResult.status === 'fulfilled' &&
        !selectedIdRef.current &&
        conversationResult.value.items[0]
      ) {
        const first = conversationResult.value.items[0]
        selectedIdRef.current = first.id
        setSelectedConversationId(first.id)
        errors.push(...(await loadConversation(first.id)))
      }

      if (!cancelled) {
        setSyncError(errors.length > 0 ? errors.join(' · ') : null)
        if (errors.length === 0) setLastSyncedAt(new Date().toISOString())
        setLoading(false)
      }
    }

    void loadInitial()
    return () => {
      cancelled = true
    }
  }, [api, loadConversation])

  const syncNow = useCallback((): Promise<void> => {
    if (syncPromiseRef.current) return syncPromiseRef.current

    const sync = async () => {
      setSyncing(true)
      const conversationEpoch = conversationEpochRef.current
      const conversationId = selectedIdRef.current
      const activeRun = selectedRunRef.current
      const runId =
        activeRun && ACTIVE_RUN_STATUSES.has(activeRun.status)
          ? activeRun.run_id
          : null
      const eventCursor = conversationId
        ? eventCursorRef.current.get(conversationId) ?? 0
        : 0
      const results = await Promise.allSettled([
        api.listConversations(PAGE_SIZE, 0),
        api.listRuns(PAGE_SIZE, 0),
        conversationId
          ? readEventPages(api, conversationId, eventCursor)
          : Promise.resolve(null),
        runId ? api.getRun(runId, 'low') : Promise.resolve(null),
      ])
      if (conversationEpoch !== conversationEpochRef.current) return
      const errors: string[] = []
      const [conversationResult, runResult, eventResult, detailResult] = results

      if (conversationResult.status === 'fulfilled') {
        setConversations((current) =>
          mergeFirstPage(
            current,
            conversationResult.value.items,
            (item) => item.id
          )
        )
        setConversationNextOffset(conversationResult.value.next_offset)
      } else {
        errors.push(
          `Hội thoại: ${messageFromError(
            conversationResult.reason,
            'Không đồng bộ được hội thoại'
          )}`
        )
      }

      if (runResult.status === 'fulfilled') {
        setRuns((current) =>
          mergeFirstPage(current, runResult.value.items, (item) => item.run_id)
        )
        setRunNextOffset(runResult.value.next_offset)
      } else {
        errors.push(
          `Run: ${messageFromError(runResult.reason, 'Không đồng bộ được run')}`
        )
      }

      if (eventResult.status === 'fulfilled') {
        if (conversationId && eventResult.value) {
          rememberEvents(conversationId, eventResult.value.items)
          eventCursorRef.current.set(
            conversationId,
            Math.max(
              eventCursorRef.current.get(conversationId) ?? 0,
              eventResult.value.cursor
            )
          )
        }
      } else {
        errors.push(
          `Sự kiện: ${messageFromError(
            eventResult.reason,
            'Không đồng bộ được sự kiện'
          )}`
        )
      }

      if (detailResult.status === 'fulfilled' && detailResult.value) {
        if (selectedRunRef.current?.run_id === runId) {
          setSelectedRunValue(detailResult.value)
          setRuns((current) =>
            current.map((run) =>
              run.run_id === detailResult.value?.run_id
                ? { ...run, status: detailResult.value.status }
                : run
            )
          )
        }
      } else if (detailResult.status === 'rejected') {
        errors.push(
          `Run đang chạy: ${messageFromError(
            detailResult.reason,
            'Không cập nhật được run'
          )}`
        )
      }

      setSyncError(errors.length > 0 ? errors.join(' · ') : null)
      if (errors.length === 0) setLastSyncedAt(new Date().toISOString())
    }

    const pending = sync().finally(() => {
      syncPromiseRef.current = null
      setSyncing(false)
    })
    syncPromiseRef.current = pending
    return pending
  }, [api, rememberEvents, setSelectedRunValue])

  useEffect(() => {
    const tick = () => {
      if (document.visibilityState === 'visible') void syncNow()
    }
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') void syncNow()
    }
    const timer = window.setInterval(tick, 2500)
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [syncNow])

  const createConversation = useCallback(async () => {
    setActionPending(true)
    setError(null)
    try {
      const created = await api.createConversation()
      setConversations((current) => [created, ...current])
      selectedIdRef.current = created.id
      setSelectedConversationId(created.id)
      messageCacheRef.current.set(created.id, [])
      eventCacheRef.current.set(created.id, [])
      eventCursorRef.current.set(created.id, 0)
      setMessages([])
      setEvents([])
    } catch (cause) {
      setError(messageFromError(cause, 'Không tạo được hội thoại'))
    } finally {
      setActionPending(false)
    }
  }, [api])
  const deleteConversation = useCallback(
    async (conversationId: string): Promise<boolean> => {
      if (deleteInFlightRef.current) return false
      deleteInFlightRef.current = true
      setError(null)
      setDeleteError(null)
      try {
        await api.deleteConversation(conversationId)
        conversationEpochRef.current += 1
        const remaining = conversations.filter(
          (conversation) => conversation.id !== conversationId
        )
        setConversations(remaining)
        messageCacheRef.current.delete(conversationId)
        eventCacheRef.current.delete(conversationId)
        eventCursorRef.current.delete(conversationId)

        if (selectedIdRef.current === conversationId) {
          const next = remaining[0] ?? null
          selectedIdRef.current = next?.id ?? null
          setSelectedConversationId(next?.id ?? null)
          setMessages(next ? (messageCacheRef.current.get(next.id) ?? []) : [])
          setEvents(next ? (eventCacheRef.current.get(next.id) ?? []) : [])
          setConversationLoading(false)
          setSelectedRunValue(null)
          if (next) {
            void loadConversation(next.id).then((errors) => {
              if (selectedIdRef.current === next.id)
                setSyncError(errors.length > 0 ? errors.join(' · ') : null)
            })
          }
        }
        return true
      } catch (cause) {
        const detail =
          cause instanceof StudioApiError && cause.status === 409
            ? 'Không thể xóa hội thoại khi công việc đang hoạt động. Run, chat hoặc tạo ảnh phải hoàn tất trước khi thử lại.'
            : cause instanceof StudioApiError && cause.status === 404
              ? 'Không tìm thấy hội thoại để xóa. Lịch sử hiện tại vẫn được giữ nguyên.'
              : messageFromError(cause, 'Không xóa được hội thoại')
        setError(detail)
        setDeleteError(detail)
        return false
      } finally {
        deleteInFlightRef.current = false
      }
    },
    [api, conversations, loadConversation, setSelectedRunValue]
  )

  const sendMessage = useCallback(
    async (content: string): Promise<boolean> => {
      const conversationId = selectedIdRef.current
      if (!conversationId) return false
      setActionPending(true)
      setError(null)
      try {
        const response = await api.sendMessage(
          conversationId,
          content,
          requestId()
        )
        rememberMessages(conversationId, [
          response.user,
          response.assistant,
        ])
        await refreshConversation()
        return true
      } catch (cause) {
        setError(messageFromError(cause, 'Không gửi được tin nhắn'))
        return false
      } finally {
        setActionPending(false)
      }
    },
    [api, refreshConversation, rememberMessages]
  )

  const openRun = useCallback(
    async (runId: string) => {
      const request = ++openRunRequestRef.current
      setError(null)
      try {
        const run = await api.getRun(runId)
        if (request === openRunRequestRef.current) setSelectedRunValue(run)
      } catch (cause) {
        setError(messageFromError(cause, 'Không tải được run'))
      }
    },
    [api, setSelectedRunValue]
  )

  const createRun = useCallback(
    async (request: CreateRunRequest, inConversation: boolean) => {
      const conversationId = selectedIdRef.current
      setActionPending(true)
      setError(null)
      try {
        const accepted =
          inConversation && conversationId
            ? await api.createConversationRun(conversationId, {
                ...request,
                client_request_id: requestId(),
              })
            : await api.createRun(request)
        setRuns((current) =>
          mergeFirstPage(
            current,
            [
              {
                run_id: accepted.run_id,
                run_kind: 'full',
                status: accepted.status,
                created_at: new Date().toISOString(),
              },
            ],
            (run) => run.run_id
          )
        )
        await openRun(accepted.run_id)
        if (conversationId) await refreshConversation()
      } catch (cause) {
        setError(messageFromError(cause, 'Không tạo được run'))
      } finally {
        setActionPending(false)
      }
    },
    [api, openRun, refreshConversation]
  )

  const testStep = useCallback(
    async (request: CreateStepTestRequest) => {
      setActionPending(true)
      setError(null)
      try {
        const accepted = await api.createStepTest(request)
        setRuns((current) =>
          mergeFirstPage(
            current,
            [
              {
                run_id: accepted.run_id,
                run_kind: 'step-test',
                status: accepted.status,
                created_at: new Date().toISOString(),
              },
            ],
            (run) => run.run_id
          )
        )
        await openRun(accepted.run_id)
      } catch (cause) {
        setError(messageFromError(cause, 'Không kiểm tra được bước'))
      } finally {
        setActionPending(false)
      }
    },
    [api, openRun]
  )

  const savePipelineConfig = useCallback(
    async (steps: PipelineConfigResponse['steps']) => {
      setPipelineConfigPending(true)
      setError(null)
      try {
        setPipelineConfig(await api.savePipelineConfig(steps))
      } catch (cause) {
        setError(
          messageFromError(cause, 'Không lưu được cấu hình pipeline')
        )
      } finally {
        setPipelineConfigPending(false)
      }
    },
    [api]
  )

  const refreshHealth = useCallback(async () => {
    setHealthPending(true)
    const [healthResult, llmResult] = await Promise.allSettled([
      api.getHealth(),
      api.getLlmHealth(),
    ])
    const errors: string[] = []
    if (healthResult.status === 'fulfilled') setHealth(healthResult.value)
    else errors.push(`API: ${messageFromError(healthResult.reason, 'API lỗi')}`)
    if (llmResult.status === 'fulfilled') setLlmHealth(llmResult.value)
    else errors.push(`LLM: ${messageFromError(llmResult.reason, 'LLM lỗi')}`)
    setSyncError(errors.length > 0 ? errors.join(' · ') : null)
    if (errors.length === 0) setLastSyncedAt(new Date().toISOString())
    setHealthPending(false)
  }, [api])

  const checkLlmModels = useCallback(
    async (models: LlmModel[]) => {
      setProbePending(true)
      setError(null)
      try {
        setLlmProbe(await api.checkLlmModels(models))
      } catch (cause) {
        setError(messageFromError(cause, 'Không kiểm tra được model LLM'))
      } finally {
        setProbePending(false)
      }
    },
    [api]
  )

  const loadMoreConversations = useCallback(async () => {
    const offset = conversationNextOffset
    if (offset === null || loadingMoreConversations) return
    setLoadingMoreConversations(true)
    try {
      const page = await api.listConversations(PAGE_SIZE, offset)
      setConversations((current) =>
        appendUnique(current, page.items, (item) => item.id)
      )
      setConversationNextOffset(page.next_offset)
    } catch (cause) {
      setSyncError(
        `Hội thoại: ${messageFromError(cause, 'Không tải thêm được hội thoại')}`
      )
    } finally {
      setLoadingMoreConversations(false)
    }
  }, [api, conversationNextOffset, loadingMoreConversations])

  const loadMoreRuns = useCallback(async () => {
    const offset = runNextOffset
    if (offset === null || loadingMoreRuns) return
    setLoadingMoreRuns(true)
    try {
      const page = await api.listRuns(PAGE_SIZE, offset)
      setRuns((current) =>
        appendUnique(current, page.items, (item) => item.run_id)
      )
      setRunNextOffset(page.next_offset)
    } catch (cause) {
      setSyncError(
        `Run: ${messageFromError(cause, 'Không tải thêm được run')}`
      )
    } finally {
      setLoadingMoreRuns(false)
    }
  }, [api, loadingMoreRuns, runNextOffset])

  const clearRun = useCallback(() => {
    openRunRequestRef.current += 1
    setSelectedRunValue(null)
  }, [setSelectedRunValue])

  const refreshRun = useCallback(async () => {
    const run = selectedRunRef.current
    if (run) await openRun(run.run_id)
  }, [openRun])

  const mutateRun = useCallback(
    async (
      mutation: () => Promise<
        RunDetail | { run_id: string; status: 'queued' | 'ready' }
      >
    ) => {
      setActionPending(true)
      setError(null)
      try {
        const response = await mutation()
        const detail =
          'steps' in response ? response : await api.getRun(response.run_id)
        setSelectedRunValue(detail)
      } catch (cause) {
        setError(messageFromError(cause, 'Không cập nhật được run'))
      } finally {
        setActionPending(false)
      }
    },
    [api, setSelectedRunValue]
  )

  const advanceRun = useCallback(
    async (stepId: string, approvedOutput?: Record<string, unknown>) => {
      const run = selectedRunRef.current
      if (run)
        await mutateRun(() =>
          api.advanceManualStep(run.run_id, stepId, approvedOutput)
        )
    },
    [api, mutateRun]
  )

  const resumeRun = useCallback(async () => {
    const run = selectedRunRef.current
    if (run) await mutateRun(() => api.resumeRun(run.run_id))
  }, [api, mutateRun])

  const retryVariant = useCallback(
    async (variantId: string, platform?: string) => {
      const run = selectedRunRef.current
      if (run)
        await mutateRun(() =>
          api.retryImageVariant(run.run_id, variantId, platform)
        )
    },
    [api, mutateRun]
  )

  return {
    conversations,
    selectedConversationId,
    messages,
    events,
    runs,
    selectedRun,
    platforms,
    pipeline,
    pipelineConfig,
    health,
    llmHealth,
    llmProbe,
    conversationNextOffset,
    runNextOffset,
    loading,
    conversationLoading,
    loadingMoreConversations,
    loadingMoreRuns,
    actionPending,
    healthPending,
    probePending,
    pipelineConfigPending,
    syncing,
    lastSyncedAt,
    error,
    syncError,
    deleteError,
    selectConversation,
    createConversation,
    deleteConversation,
    sendMessage,
    createRun,
    testStep,
    savePipelineConfig,
    openRun,
    refreshRun,
    advanceRun,
    resumeRun,
    retryVariant,
    clearRun,
    refreshConversation,
    syncNow,
    refreshHealth,
    checkLlmModels,
    loadMoreConversations,
    loadMoreRuns,
  }
}
