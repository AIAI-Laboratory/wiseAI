import type {
  ArtifactKind,
  Conversation,
  ConversationPage,
  ConversationRunRequest,
  ConversationRunSummary,
  CreateRunRequest,
  CreateStepTestRequest,
  EventPage,
  HealthResponse,
  ImageEditPage,
  ImageEditResponse,
  ImageMode,
  ImageRequestSummary,
  LlmHealthResponse,
  LlmModel,
  LlmProbeResponse,
  Message,
  MessagePage,
  PipelineConfigResponse,
  PipelineResponse,
  PlatformsResponse,
  RunAcceptedResponse,
  RunDetail,
  RunPage,
} from './types'
export class StudioApiError extends Error {
  readonly status: number
  readonly detail: string

  constructor(status: number, detail: string) {
    super(detail, { cause: { status, detail } })
    this.name = 'StudioApiError'
    this.status = status
    this.detail = detail
  }
}

type RequestPriority = RequestInit & { priority?: 'high' | 'low' | 'auto' }

function encodePath(value: string): string {
  return encodeURIComponent(value)
}

async function readDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown }
    return typeof body.detail === 'string'
      ? body.detail
      : 'Yêu cầu API không thành công'
  } catch {
    return 'Yêu cầu API không thành công'
  }
}

async function requestJson<T>(
  path: string,
  init: RequestPriority = {}
): Promise<T> {
  const response = await fetch(path, {
    method: init.method ?? 'GET',
    ...init,
    headers: {
      Accept: 'application/json',
      ...(init.headers ?? {}),
    },
  })

  if (!response.ok) {
    throw new StudioApiError(response.status, await readDetail(response))
  }
  return (await response.json()) as T
}

async function requestForm<T>(path: string, form: FormData): Promise<T> {
  const response = await fetch(path, {
    method: 'POST',
    body: form,
    headers: { Accept: 'application/json' },
  })
  if (!response.ok) {
    throw new StudioApiError(response.status, await readDetail(response))
  }
  return (await response.json()) as T
}

export interface StudioApi {
  listConversations(limit?: number, offset?: number): Promise<ConversationPage>
  createConversation(): Promise<Conversation>
  deleteConversation(conversationId: string): Promise<void>
  listEvents(
    conversationId: string,
    afterId?: number,
    limit?: number
  ): Promise<EventPage>
  listMessages(conversationId: string): Promise<MessagePage>
  sendMessage(
    conversationId: string,
    content: string,
    requestId?: string
  ): Promise<{ user: Message; assistant: Message }>
  createConversationRun(
    conversationId: string,
    request: ConversationRunRequest
  ): Promise<ConversationRunSummary>
  createRun(request: CreateRunRequest): Promise<RunAcceptedResponse>
  listRuns(limit?: number, offset?: number): Promise<RunPage>
  getRun(
    runId: string,
    priority?: RequestPriority['priority']
  ): Promise<RunDetail>
  advanceManualStep(
    runId: string,
    expectedStepId: string,
    approvedOutput?: Record<string, unknown>
  ): Promise<RunDetail>
  resumeRun(runId: string): Promise<RunAcceptedResponse>
  retryImageVariant(
    runId: string,
    variantId: string,
    platform?: string
  ): Promise<RunDetail>
  createConversationImage(
    conversationId: string,
    file: File,
    prompt: string,
    mode: ImageMode,
    requestId: string
  ): Promise<ImageRequestSummary>
  createImageEdit(
    file: File,
    prompt: string,
    mode: ImageMode
  ): Promise<ImageEditResponse>
  getPlatforms(): Promise<PlatformsResponse>
  getPipeline(): Promise<PipelineResponse>
  getPipelineConfig(): Promise<PipelineConfigResponse>
  savePipelineConfig(
    steps: PipelineConfigResponse['steps']
  ): Promise<PipelineConfigResponse>
  createStepTest(request: CreateStepTestRequest): Promise<RunAcceptedResponse>
  listImageEdits(limit?: number, offset?: number): Promise<ImageEditPage>
  getHealth(): Promise<HealthResponse>
  getLlmHealth(): Promise<LlmHealthResponse>
  checkLlmModels(models: LlmModel[]): Promise<LlmProbeResponse>
  getArtifactUrl(artifactId: string, kind: ArtifactKind): string
}

export const studioApi: StudioApi = {
  listConversations(limit = 50, offset = 0) {
    return requestJson(`/studio/conversations?limit=${limit}&offset=${offset}`)
  },
  createConversation() {
    return requestJson('/studio/conversations', { method: 'POST' })
  },
  deleteConversation(conversationId) {
    return fetch(`/studio/conversations/${encodePath(conversationId)}`, {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    }).then(async (response) => {
      if (!response.ok)
        throw new StudioApiError(response.status, await readDetail(response))
    })
  },
  listEvents(conversationId, afterId = 0, limit = 50) {
    return requestJson(
      `/studio/conversations/${encodePath(conversationId)}/events?after_id=${afterId}&limit=${limit}`
    )
  },
  listMessages(conversationId) {
    return requestJson(
      `/studio/conversations/${encodePath(conversationId)}/messages`
    )
  },
  sendMessage(conversationId, content, requestId) {
    return requestJson(
      `/studio/conversations/${encodePath(conversationId)}/messages`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          content,
          ...(requestId ? { client_request_id: requestId } : {}),
        }),
      }
    )
  },
  createConversationRun(conversationId, request) {
    return requestJson(
      `/studio/conversations/${encodePath(conversationId)}/runs`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(request),
      }
    )
  },
  createRun(request) {
    const {
      brief,
      execution_mode,
      platforms,
      content_options,
      config_overrides,
      overrides,
    } = request
    const body = {
      brief,
      ...(execution_mode ? { execution_mode } : {}),
      ...(platforms ? { platforms } : {}),
      ...(content_options ? { content_options } : {}),
      ...(config_overrides ? { config_overrides } : {}),
      ...(overrides ? { overrides } : {}),
    }
    return requestJson('/studio/runs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  },
  listRuns(limit = 50, offset = 0) {
    return requestJson(`/studio/runs?limit=${limit}&offset=${offset}`)
  },
  getRun(runId, priority = 'auto') {
    return requestJson(`/studio/runs/${encodePath(runId)}`, { priority })
  },
  advanceManualStep(runId, expectedStepId, approvedOutput) {
    return requestJson(`/studio/runs/${encodePath(runId)}/steps/next`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        expected_step_id: expectedStepId,
        ...(approvedOutput ? { approved_output: approvedOutput } : {}),
      }),
    })
  },
  resumeRun(runId) {
    return requestJson(`/studio/runs/${encodePath(runId)}/resume`, {
      method: 'POST',
    })
  },
  retryImageVariant(runId, variantId, platform) {
    const query = platform ? `?platform=${encodeURIComponent(platform)}` : ''
    return requestJson(
      `/studio/runs/${encodePath(runId)}/image-variants/${encodePath(variantId)}/retry${query}`,
      { method: 'POST' }
    )
  },
  createConversationImage(conversationId, file, prompt, mode, requestId) {
    const form = new FormData()
    form.append('image', file)
    form.append('prompt', prompt)
    form.append('mode', mode)
    form.append('client_request_id', requestId)
    return requestForm(
      `/studio/conversations/${encodePath(conversationId)}/image-requests`,
      form
    )
  },
  createImageEdit(file, prompt, mode) {
    const form = new FormData()
    form.append('image', file)
    form.append('prompt', prompt)
    form.append('mode', mode)
    return requestForm('/studio/image-edits', form)
  },
  getPlatforms() {
    return requestJson('/studio/platforms')
  },
  getPipeline() {
    return requestJson('/studio/pipeline')
  },
  getHealth() {
    return requestJson<HealthResponse>('/health')
  },
  getLlmHealth() {
    return requestJson<LlmHealthResponse>('/health/llm')
  },
  checkLlmModels(models: LlmModel[]) {
    return requestJson<LlmProbeResponse>('/health/llm/check', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ models }),
    })
  },
  getPipelineConfig() {
    return requestJson<PipelineConfigResponse>('/studio/pipeline/config')
  },
  savePipelineConfig(steps: PipelineConfigResponse['steps']) {
    return requestJson<PipelineConfigResponse>('/studio/pipeline/config', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ steps }),
    })
  },
  createStepTest(request: CreateStepTestRequest) {
    return requestJson<RunAcceptedResponse>('/studio/step-tests', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
    })
  },
  listImageEdits(limit = 50, offset = 0) {
    return requestJson<ImageEditPage>(
      `/studio/image-edits?limit=${limit}&offset=${offset}`
    )
  },
  getArtifactUrl(artifactId, kind) {
    const route = kind === 'run' ? '/studio/artifacts/' : '/studio/image-edits/'
    return `${route}${encodePath(artifactId)}`
  },
}
