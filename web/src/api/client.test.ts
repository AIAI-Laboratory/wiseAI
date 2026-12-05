import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { StudioApiError, studioApi } from './client'
import type { ImageRequestSummary } from './types'

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as Response
}

const mockFetch = vi.fn<typeof fetch>()

function lastRequest() {
  const call = mockFetch.mock.calls.at(-1)
  if (!call) throw new Error('Expected a fetch request')
  const [url, init] = call
  return { url: String(url), init }
}

function jsonBody(init: RequestInit | undefined) {
  if (typeof init?.body !== 'string')
    throw new Error('Expected JSON request body')
  return JSON.parse(init.body) as Record<string, unknown>
}

beforeEach(() => {
  mockFetch.mockReset()
  mockFetch.mockResolvedValue(jsonResponse({}))
  vi.stubGlobal('fetch', mockFetch)
})

afterEach(() => vi.unstubAllGlobals())

describe('studioApi', () => {
  it('lists and creates conversations on the existing Studio routes', async () => {
    await studioApi.listConversations(25, 50)
    let request = lastRequest()
    expect(request.url).toBe('/studio/conversations?limit=25&offset=50')
    expect(request.init?.method).toBe('GET')

    await studioApi.createConversation()
    request = lastRequest()
    expect(request.url).toBe('/studio/conversations')
    expect(request.init?.method).toBe('POST')
    expect(request.init?.body).toBeUndefined()
  })
  it('deletes a conversation using its encoded path', async () => {
    await studioApi.deleteConversation('conversation/one')

    expect(lastRequest().url).toBe('/studio/conversations/conversation%2Fone')
    expect(lastRequest().init?.method).toBe('DELETE')
  })

  it('uses the event cursor returned by the conversation API', async () => {
    await studioApi.listEvents('conversation/one', 17, 100)
    const request = lastRequest()
    const url = new URL(request.url, 'http://localhost')
    expect(url.pathname).toBe('/studio/conversations/conversation%2Fone/events')
    expect(url.searchParams.get('after_id')).toBe('17')
    expect(url.searchParams.get('limit')).toBe('100')

    await studioApi.listMessages('conversation/one')
    expect(lastRequest().url).toBe(
      '/studio/conversations/conversation%2Fone/messages'
    )
  })

  it('sends chat content and its idempotency key only on explicit submit', async () => {
    await studioApi.sendMessage('conversation-1', 'Xin chào', 'request-1')
    const request = lastRequest()
    expect(request.url).toBe('/studio/conversations/conversation-1/messages')
    expect(request.init?.method).toBe('POST')
    expect(jsonBody(request.init)).toEqual({
      content: 'Xin chào',
      client_request_id: 'request-1',
    })
  })

  it('creates independent and conversation runs with exactly one content selector', async () => {
    await studioApi.createRun({
      brief: 'Ra mắt sản phẩm mới',
      execution_mode: 'manual',
      platforms: ['instagram'],
    })
    let request = lastRequest()
    expect(request.url).toBe('/studio/runs')
    expect(request.init?.method).toBe('POST')
    expect(jsonBody(request.init)).toEqual({
      brief: 'Ra mắt sản phẩm mới',
      execution_mode: 'manual',
      platforms: ['instagram'],
    })

    await studioApi.createRun({
      brief: 'Nội dung có sẵn cấu hình',
      execution_mode: 'automatic',
      content_options: {
        platforms: [
          { platform: 'instagram', format: 'feed', target_chars: 1200 },
        ],
        image_variants: [
          {
            variant_id: 'custom-one',
            width: 1024,
            height: 1024,
            layout: 'editorial',
            platform: 'instagram',
          },
        ],
      },
    })
    request = lastRequest()
    const contentBody = jsonBody(request.init)
    expect(contentBody.content_options).toEqual({
      platforms: [
        { platform: 'instagram', format: 'feed', target_chars: 1200 },
      ],
      image_variants: [
        {
          variant_id: 'custom-one',
          width: 1024,
          height: 1024,
          layout: 'editorial',
          platform: 'instagram',
        },
      ],
    })
    expect(contentBody).not.toHaveProperty('platforms')

    await studioApi.createConversationRun('conversation-1', {
      brief: 'Run gắn hội thoại',
      execution_mode: 'automatic',
      platforms: ['facebook'],
      client_request_id: 'request-run-1',
    })
    request = lastRequest()
    expect(request.url).toBe('/studio/conversations/conversation-1/runs')
    expect(jsonBody(request.init)).toEqual({
      brief: 'Run gắn hội thoại',
      execution_mode: 'automatic',
      platforms: ['facebook'],
      client_request_id: 'request-run-1',
    })
  })

  it('uses exact run lifecycle routes and deprioritizes background polling', async () => {
    await studioApi.listRuns(30, 10)
    expect(lastRequest().url).toBe('/studio/runs?limit=30&offset=10')

    await studioApi.getRun('run/one', 'low')
    let request = lastRequest()
    expect(request.url).toBe('/studio/runs/run%2Fone')
    expect(request.init?.priority).toBe('low')

    await studioApi.advanceManualStep('run/one', 'normalize_brief')
    request = lastRequest()
    expect(request.url).toBe('/studio/runs/run%2Fone/steps/next')
    expect(jsonBody(request.init)).toEqual({
      expected_step_id: 'normalize_brief',
    })

    await studioApi.resumeRun('run/one')
    expect(lastRequest().url).toBe('/studio/runs/run%2Fone/resume')

    await studioApi.retryImageVariant(
      'run/one',
      'instagram-default',
      'instagram'
    )
    request = lastRequest()
    expect(request.url).toBe(
      '/studio/runs/run%2Fone/image-variants/instagram-default/retry?platform=instagram'
    )
    expect(request.init?.method).toBe('POST')
  })

  it('sends image requests as multipart without overriding the browser boundary', async () => {
    const image = new File(['image-bytes'], 'photo.png', { type: 'image/png' })
    await studioApi.createConversationImage(
      'conversation-1',
      image,
      'Chỉnh ánh sáng',
      'reference',
      'request-image-1'
    )
    let request = lastRequest()
    expect(request.url).toBe(
      '/studio/conversations/conversation-1/image-requests'
    )
    expect(request.init?.method).toBe('POST')
    expect(request.init?.body).toBeInstanceOf(FormData)
    const conversationForm = request.init?.body as FormData
    expect(conversationForm.get('image')).toBe(image)
    expect(conversationForm.get('prompt')).toBe('Chỉnh ánh sáng')
    expect(conversationForm.get('mode')).toBe('reference')
    expect(conversationForm.get('client_request_id')).toBe('request-image-1')
    expect(new Headers(request.init?.headers).has('Content-Type')).toBe(false)

    await studioApi.createImageEdit(image, 'Xóa vật thể', 'edit')
    request = lastRequest()
    expect(request.url).toBe('/studio/image-edits')
    const editForm = request.init?.body as FormData
    expect(editForm.get('image')).toBe(image)
    expect(editForm.get('prompt')).toBe('Xóa vật thể')
    expect(editForm.get('mode')).toBe('edit')
    expect(editForm.has('client_request_id')).toBe(false)
    expect(new Headers(request.init?.headers).has('Content-Type')).toBe(false)
  })
  it('returns conversation image requests as typed summaries', async () => {
    const summary: ImageRequestSummary = {
      id: 'image-1',
      prompt: 'Chỉnh ánh sáng',
      mode: 'reference',
      source_artifact_id: null,
      source_media_type: null,
      result_artifact_id: 'result-1',
      result_media_type: 'image/png',
      status: 'complete',
      error: null,
      created_at: '2026-01-01T00:00:00Z',
    }
    mockFetch.mockResolvedValueOnce(jsonResponse(summary))
    const result: ImageRequestSummary =
      await studioApi.createConversationImage(
        'conversation-1',
        new File(['image-bytes'], 'photo.png', { type: 'image/png' }),
        summary.prompt,
        summary.mode,
        'request-image-2'
      )

    expect(result).toEqual(summary)
  })

  it('loads platform and pipeline metadata and selects the correct artifact route', async () => {
    await studioApi.getPlatforms()
    expect(lastRequest().url).toBe('/studio/platforms')
    await studioApi.getPipeline()
    expect(lastRequest().url).toBe('/studio/pipeline')

    expect(studioApi.getArtifactUrl('artifact/one', 'run')).toBe(
      '/studio/artifacts/artifact%2Fone'
    )
    expect(studioApi.getArtifactUrl('artifact/one', 'image-edit')).toBe(
      '/studio/image-edits/artifact%2Fone'
    )
  })
  it('reads health and probes only the explicitly selected model aliases', async () => {
    await studioApi.getHealth()
    expect(lastRequest().url).toBe('/health')
    expect(lastRequest().init?.method).toBe('GET')

    await studioApi.getLlmHealth()
    expect(lastRequest().url).toBe('/health/llm')
    expect(lastRequest().init?.method).toBe('GET')

    await studioApi.checkLlmModels(['content-text', 'content-image'])
    expect(lastRequest().url).toBe('/health/llm/check')
    expect(lastRequest().init?.method).toBe('POST')
    expect(jsonBody(lastRequest().init)).toEqual({
      models: ['content-text', 'content-image'],
    })
  })

  it('loads and saves pipeline config and creates a source-run step test', async () => {
    await studioApi.getPipelineConfig()
    expect(lastRequest().url).toBe('/studio/pipeline/config')
    expect(lastRequest().init?.method).toBe('GET')

    await studioApi.savePipelineConfig({})
    expect(lastRequest().url).toBe('/studio/pipeline/config')
    expect(lastRequest().init?.method).toBe('PUT')
    expect(jsonBody(lastRequest().init)).toEqual({ steps: {} })

    await studioApi.createStepTest({
      step_id: 'normalize_brief',
      source_run_id: 'run/one',
    })
    expect(lastRequest().url).toBe('/studio/step-tests')
    expect(lastRequest().init?.method).toBe('POST')
    expect(jsonBody(lastRequest().init)).toEqual({
      step_id: 'normalize_brief',
      source_run_id: 'run/one',
    })
  })

  it('loads paginated independent image edit history', async () => {
    await studioApi.listImageEdits(25, 50)
    expect(lastRequest().url).toBe('/studio/image-edits?limit=25&offset=50')
    expect(lastRequest().init?.method).toBe('GET')
  })

  it('rejects non-2xx responses with status and safe API detail', async () => {
    mockFetch.mockResolvedValueOnce(
      jsonResponse({ detail: 'Invalid request or configuration' }, 422)
    )
    await expect(studioApi.getPlatforms()).rejects.toMatchObject({
      name: 'StudioApiError',
      status: 422,
      detail: 'Invalid request or configuration',
    } satisfies Partial<StudioApiError>)
  })
})
