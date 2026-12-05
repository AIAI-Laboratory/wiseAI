import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import {
  act,
  cleanup,
  fireEvent,
  render,
  renderHook,
  screen,
  waitFor,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { StudioApiError } from '../../api/client'
import type { StudioApi } from '../../api/client'
import type {
  Conversation,
  ConversationPage,
  EventPage,
  MessagePage,
  PipelineResponse,
  PlatformsResponse,
  RunDetail,
  RunPage,
} from '../../api/types'
import { useStudio } from './useStudio'
import { StudioPage } from './StudioPage'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Object.defineProperty(document, 'visibilityState', {
    configurable: true,
    value: 'visible',
  })
})
beforeAll(() => {
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true,
    value() {
      this.setAttribute('open', '')
    },
  })
  Object.defineProperty(HTMLDialogElement.prototype, 'close', {
    configurable: true,
    value() {
      this.removeAttribute('open')
      this.dispatchEvent(new Event('close'))
    },
  })
})

const conversation: Conversation = {
  id: 'conversation-1',
  title: 'Câu chuyện thương hiệu',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}
const platformProfile = {
  copy: {
    max_chars: 1000,
    tone: 'clear',
    hashtags: { min: 1, max: 3 },
    cta: true,
    template: '',
  },
  image: { aspect: '1:1', size: '1024x1024', style_hint: '' },
  prompt_template: '',
}

const platformsResponse: PlatformsResponse = {
  defaults: {
    language: 'vi',
    images_per_platform: 1,
    models: {},
    retry: { max_attempts: 2, backoff_s: 3 },
    timeouts: { text_s: 60, image_s: 180 },
  },
  platforms: {
    instagram: platformProfile,
    facebook: platformProfile,
    tiktok: platformProfile,
    linkedin: platformProfile,
  },
}

function pipelineWithStep(): PipelineResponse {
  return {
    version: '1',
    steps: [
      {
        id: 'copy',
        label: 'Viết nội dung từ API',
        position: 1,
        type: 'text',
        version: 1,
        input_schema: {},
        output_schema: {},
        config_schema: {},
        fields: [],
      },
    ],
  }
}

function runDetail(runId: string): RunDetail {
  return {
    run_id: runId,
    run_kind: 'full',
    status: 'ready',
    steps: [],
    brief: 'Brief từ API',
    execution_mode: 'manual',
    content_options: null,
  }
}

function apiFixture(overrides: Partial<StudioApi> = {}): StudioApi {
  const emptyPage: ConversationPage = {
    items: [conversation],
    next_offset: null,
  }
  const emptyMessages: MessagePage = { items: [] }
  const emptyEvents: EventPage = { items: [], next_after_id: null }
  const emptyRuns: RunPage = { items: [], next_offset: null }
  return {
    listConversations: vi.fn().mockResolvedValue(emptyPage),
    createConversation: vi.fn().mockResolvedValue({
      ...conversation,
      id: 'conversation-new',
      title: 'Cuộc trò chuyện mới',
    }),
    deleteConversation: vi.fn().mockResolvedValue(undefined),
    listEvents: vi.fn().mockResolvedValue(emptyEvents),
    listMessages: vi.fn().mockResolvedValue(emptyMessages),
    sendMessage: vi.fn().mockResolvedValue({
      user: {
        id: 1,
        role: 'user',
        content: 'Xin chào',
        status: 'complete',
        created_at: '2026-01-01T00:00:00Z',
      },
      assistant: {
        id: 2,
        role: 'assistant',
        content: 'Xin chào bạn',
        status: 'complete',
        created_at: '2026-01-01T00:00:01Z',
      },
    }),
    createConversationRun: vi.fn(),
    createRun: vi.fn(),
    listRuns: vi.fn().mockResolvedValue(emptyRuns),
    getRun: vi.fn(),
    advanceManualStep: vi.fn(),
    resumeRun: vi.fn(),
    retryImageVariant: vi.fn(),
    createConversationImage: vi.fn(),
    createImageEdit: vi.fn(),
    getPlatforms: vi.fn().mockResolvedValue(platformsResponse),
    getPipeline: vi.fn().mockResolvedValue({ version: '1', steps: [] }),
    getHealth: vi.fn().mockResolvedValue({ status: 'ok' }),
    getLlmHealth: vi
      .fn()
      .mockResolvedValue({ status: 'ok', service: 'litellm' }),
    checkLlmModels: vi
      .fn()
      .mockResolvedValue({ proxy: 'ok', models: {} }),
    getPipelineConfig: vi.fn().mockResolvedValue({ steps: {} }),
    savePipelineConfig: vi.fn().mockImplementation(async (steps) => ({ steps })),
    createStepTest: vi
      .fn()
      .mockResolvedValue({ run_id: 'step-test', status: 'queued' }),
    listImageEdits: vi
      .fn()
      .mockResolvedValue({ items: [], next_offset: null }),
    getArtifactUrl: vi.fn((id, kind) => `/${kind}/${id}`),
    ...overrides,
  }
}

describe('useStudio', () => {
  it('loads API-backed health and metadata without probing models at startup', async () => {
    const api = apiFixture()
    const { result } = renderHook(() => useStudio(api))

    await waitFor(() => expect(result.current.loading).toBe(false))

    expect(api.getHealth).toHaveBeenCalledOnce()
    expect(api.getLlmHealth).toHaveBeenCalledOnce()
    expect(api.getPlatforms).toHaveBeenCalledOnce()
    expect(api.getPipeline).toHaveBeenCalledOnce()
    expect(api.getPipelineConfig).toHaveBeenCalledOnce()
    expect(api.checkLlmModels).not.toHaveBeenCalled()
    expect(result.current.health).toEqual({ status: 'ok' })
  })

  it('follows event cursors and merges repeated event IDs once', async () => {
    const event1: EventPage['items'][number] = {
      id: 1,
      kind: 'run',
      created_at: '2026-01-01T00:00:00Z',
      data: {
        run_id: 'run-1',
        run_kind: 'full',
        status: 'ready',
        created_at: '2026-01-01T00:00:00Z',
      },
    }
    const event2: EventPage['items'][number] = {
      ...event1,
      id: 2,
      data: { ...event1.data, run_id: 'run-2' },
    }
    const event3: EventPage['items'][number] = {
      ...event1,
      id: 3,
      data: { ...event1.data, run_id: 'run-3' },
    }
    const listEvents = vi.fn(
      async (_id: string, afterId = 0): Promise<EventPage> => {
        if (afterId === 0) return { items: [event1], next_after_id: 1 }
        if (afterId === 1) return { items: [event2], next_after_id: null }
        return { items: [event2, event3], next_after_id: null }
      }
    )
    const api = apiFixture({ listEvents })
    const { result } = renderHook(() => useStudio(api))

    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(listEvents).toHaveBeenNthCalledWith(1, 'conversation-1', 0, 50)
    expect(listEvents).toHaveBeenNthCalledWith(2, 'conversation-1', 1, 50)

    await act(async () => {
      await result.current.refreshConversation()
    })

    expect(listEvents).toHaveBeenNthCalledWith(3, 'conversation-1', 2, 50)
    expect(result.current.events.map((event) => event.id)).toEqual([1, 2, 3])
  })

  it('loads conversation and run pages using their server-provided offsets', async () => {
    const secondConversation = { ...conversation, id: 'conversation-2' }
    const run1 = {
      run_id: 'run-1',
      run_kind: 'full',
      status: 'ready',
      created_at: '2026-01-01T00:00:00Z',
    }
    const run2 = { ...run1, run_id: 'run-2' }
    const listConversations = vi
      .fn()
      .mockResolvedValueOnce({ items: [conversation], next_offset: 50 })
      .mockResolvedValueOnce({ items: [secondConversation], next_offset: null })
    const listRuns = vi
      .fn()
      .mockResolvedValueOnce({ items: [run1], next_offset: 50 })
      .mockResolvedValueOnce({ items: [run2], next_offset: null })
    const api = apiFixture({ listConversations, listRuns })
    const { result } = renderHook(() => useStudio(api))

    await waitFor(() => expect(result.current.loading).toBe(false))
    await act(async () => {
      await result.current.loadMoreConversations()
      await result.current.loadMoreRuns()
    })

    expect(listConversations).toHaveBeenNthCalledWith(2, 50, 50)
    expect(listRuns).toHaveBeenNthCalledWith(2, 50, 50)
    expect(result.current.conversations.map((item) => item.id)).toEqual([
      'conversation-1',
      'conversation-2',
    ])
    expect(result.current.runs.map((item) => item.run_id)).toEqual([
      'run-1',
      'run-2',
    ])
  })

  it('preserves last-good data and reports read failures separately', async () => {
    const listConversations = vi
      .fn()
      .mockResolvedValueOnce({ items: [conversation], next_offset: null })
      .mockRejectedValueOnce(new Error('temporary read failure'))
    const api = apiFixture({ listConversations })
    const { result } = renderHook(() => useStudio(api))

    await waitFor(() => expect(result.current.loading).toBe(false))
    await act(async () => {
      await result.current.syncNow()
    })

    expect(result.current.conversations).toEqual([conversation])
    expect(result.current.syncError).toContain('temporary read failure')
    expect(result.current.error).toBeNull()
  })
  it('ignores a sync response started before deletion but accepts a later sync', async () => {
    let resolveStalePage!: (page: ConversationPage) => void
    const stalePage = new Promise<ConversationPage>((resolve) => {
      resolveStalePage = resolve
    })
    const refreshedConversation: Conversation = {
      ...conversation,
      id: 'conversation-after-delete',
      title: 'Hội thoại được đồng bộ sau',
    }
    const listConversations = vi
      .fn()
      .mockResolvedValueOnce({ items: [conversation], next_offset: null })
      .mockReturnValueOnce(stalePage)
      .mockResolvedValueOnce({
        items: [refreshedConversation],
        next_offset: null,
      })
    const api = apiFixture({
      listConversations,
      deleteConversation: vi.fn().mockResolvedValue(undefined),
    })
    const { result } = renderHook(() => useStudio(api))
    await waitFor(() => expect(result.current.loading).toBe(false))

    let staleSync!: Promise<void>
    act(() => {
      staleSync = result.current.syncNow()
    })
    expect(listConversations).toHaveBeenCalledTimes(2)

    await act(async () => {
      expect(await result.current.deleteConversation(conversation.id)).toBe(true)
    })
    expect(result.current.conversations).toEqual([])

    await act(async () => {
      resolveStalePage({ items: [conversation], next_offset: null })
      await staleSync
    })
    expect(result.current.conversations).toEqual([])

    await act(async () => {
      await result.current.syncNow()
    })
    expect(result.current.conversations).toEqual([refreshedConversation])
  })

  it('probes and tests pipeline steps only after explicit user actions', async () => {
    const request = { step_id: 'copy', source_run_id: 'run-1' } as const
    const api = apiFixture()
    const { result } = renderHook(() => useStudio(api))

    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(api.checkLlmModels).not.toHaveBeenCalled()
    expect(api.createStepTest).not.toHaveBeenCalled()

    await act(async () => {
      await result.current.refreshHealth()
      await result.current.checkLlmModels(['content-text'])
      await result.current.testStep(request)
    })

    expect(api.checkLlmModels).toHaveBeenCalledWith(['content-text'])
    expect(api.createStepTest).toHaveBeenCalledWith(request)
  })

  it('syncs every 2500ms while visible and refreshes when the page becomes visible', async () => {
    vi.useFakeTimers()
    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      value: 'visible',
    })
    const api = apiFixture()
    const { unmount } = renderHook(() => useStudio(api))

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
    expect(api.listConversations).toHaveBeenCalledTimes(1)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2499)
    })
    expect(api.listConversations).toHaveBeenCalledTimes(1)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1)
    })
    expect(api.listConversations).toHaveBeenCalledTimes(2)

    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      value: 'hidden',
    })
    await act(async () => {
      document.dispatchEvent(new Event('visibilitychange'))
      await vi.advanceTimersByTimeAsync(5000)
    })
    expect(api.listConversations).toHaveBeenCalledTimes(2)

    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      value: 'visible',
    })
    await act(async () => {
      document.dispatchEvent(new Event('visibilitychange'))
      await vi.advanceTimersByTimeAsync(0)
    })
    expect(api.listConversations).toHaveBeenCalledTimes(3)
    expect(api.checkLlmModels).not.toHaveBeenCalled()
    expect(api.createConversation).not.toHaveBeenCalled()
    expect(api.sendMessage).not.toHaveBeenCalled()
    expect(api.createRun).not.toHaveBeenCalled()
    expect(api.savePipelineConfig).not.toHaveBeenCalled()
    expect(api.createStepTest).not.toHaveBeenCalled()
    unmount()
  })

  it('does not overlap synchronization cycles while one request is pending', async () => {
    vi.useFakeTimers()
    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      value: 'visible',
    })
    let resolveConversations!: (page: ConversationPage) => void
    const pendingPage = new Promise<ConversationPage>((resolve) => {
      resolveConversations = resolve
    })
    const listConversations = vi
      .fn()
      .mockResolvedValueOnce({ items: [conversation], next_offset: null })
      .mockImplementation(() => pendingPage)
    const api = apiFixture({ listConversations })
    const { unmount } = renderHook(() => useStudio(api))

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500)
    })
    expect(listConversations).toHaveBeenCalledTimes(2)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500)
    })
    expect(listConversations).toHaveBeenCalledTimes(2)

    await act(async () => {
      resolveConversations({ items: [conversation], next_offset: null })
      await pendingPage
    })
    unmount()
  })
})
describe('StudioPage', () => {
  it('loads conversations and does not send chat during initial render', async () => {
    const api = apiFixture()
    render(<StudioPage api={api} />)

    expect(
      await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    ).toBeTruthy()
    expect(api.sendMessage).not.toHaveBeenCalled()
    expect(api.getRun).not.toHaveBeenCalled()
  })
  it('keeps the workspace mark in the sidebar, not the header', async () => {
    const { container } = render(<StudioPage api={apiFixture()} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })

    expect(screen.queryByLabelText('Workspace cá nhân')).toBeNull()
    expect(container.querySelector('.topbar .brand-mark')).toBeNull()
    expect(container.querySelector('.sidebar .profile-mark')).not.toBeNull()
    expect(screen.getByText('API: ok')).toBeTruthy()
  })


  it('shows one active workbench panel and supports roving keyboard tabs', async () => {
    const api = apiFixture()
    const user = userEvent.setup()
    const { container } = render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    const conversationTab = screen.getByRole('tab', { name: 'Hội thoại' })
    const pipelineTab = screen.getByRole('tab', { name: 'Pipeline' })
    const imagesTab = screen.getByRole('tab', { name: 'Hình ảnh' })
    const conversationPanel = container.querySelector(
      '#studio-panel-conversation'
    ) as HTMLElement
    const pipelinePanel = container.querySelector(
      '#studio-panel-pipeline'
    ) as HTMLElement
    const imagesPanel = container.querySelector(
      '#studio-panel-images'
    ) as HTMLElement

    expect(conversationTab.getAttribute('aria-selected')).toBe('true')
    expect(conversationTab.tabIndex).toBe(0)
    expect(pipelineTab.tabIndex).toBe(-1)
    expect(conversationPanel.hidden).toBe(false)
    expect(pipelinePanel.hidden).toBe(true)
    expect(imagesPanel.hidden).toBe(true)

    conversationTab.focus()
    await user.keyboard('{ArrowRight}')
    expect(document.activeElement).toBe(pipelineTab)
    expect(pipelineTab.getAttribute('aria-selected')).toBe('true')
    expect(pipelinePanel.hidden).toBe(false)

    await user.keyboard('{End}')
    expect(document.activeElement).toBe(imagesTab)
    expect(imagesTab.getAttribute('aria-selected')).toBe('true')
    await user.keyboard('{Home}')
    expect(document.activeElement).toBe(conversationTab)
    expect(conversationTab.getAttribute('aria-selected')).toBe('true')
  })

  it('retains conversation, Pipeline, and image drafts across tab changes', async () => {
    const api = apiFixture()
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    const chatDraft = screen.getByLabelText('Tin nhắn') as HTMLTextAreaElement
    await user.type(chatDraft, 'Giữ lại câu hỏi')
    await user.click(screen.getByRole('tab', { name: 'Pipeline' }))
    const runDraft = screen.getByLabelText('Brief') as HTMLTextAreaElement
    await user.type(runDraft, 'Giữ lại brief')
    await user.click(screen.getByRole('tab', { name: 'Hình ảnh' }))
    const imageFile = new File(['png'], 'draft.png', { type: 'image/png' })
    const fileInput = screen.getByLabelText(/Ảnh nguồn/) as HTMLInputElement
    const imageDraft = screen.getByLabelText('Prompt') as HTMLTextAreaElement
    await user.upload(fileInput, imageFile)
    await user.type(imageDraft, 'Giữ lại prompt ảnh')

    await user.click(screen.getByRole('tab', { name: 'Hội thoại' }))
    expect(chatDraft.value).toBe('Giữ lại câu hỏi')
    await user.click(screen.getByRole('tab', { name: 'Pipeline' }))
    expect(runDraft.value).toBe('Giữ lại brief')
    await user.click(screen.getByRole('tab', { name: 'Hình ảnh' }))
    expect(fileInput.files?.[0]).toBe(imageFile)
    expect(imageDraft.value).toBe('Giữ lại prompt ảnh')
    expect(api.sendMessage).not.toHaveBeenCalled()
    expect(api.createRun).not.toHaveBeenCalled()
    expect(api.createImageEdit).not.toHaveBeenCalled()
    expect(api.createConversationImage).not.toHaveBeenCalled()
  })
  it('creates a conversation and selects it from the sidebar', async () => {
    const api = apiFixture()
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await user.click(
      await screen.findByRole('button', { name: 'Tạo hội thoại' })
    )
    await waitFor(() => expect(api.createConversation).toHaveBeenCalledOnce())
    expect(
      screen.getByRole('heading', { name: 'Cuộc trò chuyện mới' })
    ).toBeTruthy()
  })
  it('requires confirmation, preserves the conversation on cancel, and selects another after deletion', async () => {
    const secondConversation: Conversation = {
      ...conversation,
      id: 'conversation-2',
      title: 'Hội thoại thứ hai',
    }
    const api = apiFixture({
      listConversations: vi.fn().mockResolvedValue({
        items: [conversation, secondConversation],
        next_offset: null,
      }),
      deleteConversation: vi.fn().mockResolvedValue(undefined),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)
    await screen.findByRole('heading', { name: conversation.title })

    const deleteTrigger = screen.getByRole('button', {
      name: `Xóa hội thoại ${conversation.title}`,
    })
    await user.click(deleteTrigger)
    const dialog = screen.getByRole('dialog')
    expect(dialog.textContent).toContain('vĩnh viễn')
    expect(dialog.textContent).toContain('run')
    expect(dialog.textContent).toContain('đầu ra')
    expect(dialog.textContent).toContain('tin nhắn')
    expect(dialog.textContent).toContain('yêu cầu')
    expect(dialog.textContent).toContain('ảnh')
    await user.click(screen.getByRole('button', { name: 'Hủy' }))
    expect(api.deleteConversation).not.toHaveBeenCalled()
    expect(screen.getByRole('heading', { name: conversation.title })).toBeTruthy()

    await user.click(
      screen.getByRole('button', {
        name: `Xóa hội thoại ${conversation.title}`,
      })
    )
    await user.click(screen.getByRole('button', { name: 'Xóa vĩnh viễn' }))
    await waitFor(() =>
      expect(api.deleteConversation).toHaveBeenCalledWith(conversation.id)
    )
    expect(
      await screen.findByRole('heading', { name: secondConversation.title })
    ).toBeTruthy()
  })

  it('keeps the selected conversation and announces active-work conflicts', async () => {
    const api = apiFixture({
      deleteConversation: vi
        .fn()
        .mockRejectedValue(new StudioApiError(409, 'Conflict')),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)
    await screen.findByRole('heading', { name: conversation.title })
    await user.click(
      screen.getByRole('button', {
        name: `Xóa hội thoại ${conversation.title}`,
      })
    )
    await user.click(screen.getByRole('button', { name: 'Xóa vĩnh viễn' }))

    const dialog = screen.getByRole('dialog')
    await waitFor(() =>
      expect(dialog.querySelector('[role="alert"]')?.textContent).toMatch(
        /Run, chat hoặc tạo ảnh phải hoàn tất/
      )
    )
    expect(screen.getByRole('heading', { name: conversation.title })).toBeTruthy()
    expect(
      screen.getByRole('button', {
        name: `Xóa hội thoại ${conversation.title}`,
      })
    ).toBeTruthy()
  })

  it('shows the empty workspace when deleting the last conversation', async () => {
    const api = apiFixture({
      deleteConversation: vi.fn().mockResolvedValue(undefined),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)
    await screen.findByRole('heading', { name: conversation.title })
    await user.click(
      screen.getByRole('button', {
        name: `Xóa hội thoại ${conversation.title}`,
      })
    )
    await user.click(screen.getByRole('button', { name: 'Xóa vĩnh viễn' }))

    expect(
      await screen.findByRole('heading', {
        name: 'Chọn một hội thoại để bắt đầu',
      })
    ).toBeTruthy()
  })

  it('submits chat only when the user sends the composer form', async () => {
    const api = apiFixture()
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    const composer = screen.getByLabelText('Tin nhắn')
    await user.type(composer, 'Xin chào')
    expect(api.sendMessage).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Gửi tin nhắn' }))

    await waitFor(() =>
      expect(api.sendMessage).toHaveBeenCalledWith(
        'conversation-1',
        'Xin chào',
        expect.any(String)
      )
    )
    expect(await screen.findByText('Xin chào bạn')).toBeTruthy()
  })

  it('keeps the message draft when sending fails', async () => {
    const api = apiFixture({
      sendMessage: vi.fn().mockRejectedValue(new Error('API unavailable')),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    const composer = screen.getByLabelText('Tin nhắn')
    await user.type(composer, 'Giữ lại nội dung này')
    await user.click(screen.getByRole('button', { name: 'Gửi tin nhắn' }))
    await waitFor(() => expect(api.sendMessage).toHaveBeenCalledOnce())

    expect((composer as HTMLTextAreaElement).value).toBe(
      'Giữ lại nội dung này'
    )
  })
  it('shows live platform and pipeline metadata without empty-config save controls', async () => {
    const api = apiFixture({
      getPipeline: vi.fn().mockResolvedValue(pipelineWithStep()),
      getPipelineConfig: vi.fn().mockResolvedValue({ steps: { copy: {} } }),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    const conversationPanel = screen.getByRole('tabpanel', {
      name: 'Hội thoại',
    })
    expect(conversationPanel.querySelector('#run-brief')).toBeNull()
    await user.click(screen.getByRole('tab', { name: 'Pipeline' }))

    expect(
      screen.getByText('Viết nội dung từ API', { selector: 'strong' })
    ).toBeTruthy()
    expect(screen.getByLabelText('TikTok')).toBeTruthy()
    expect(
      screen.getByText(/cấu hình chưa có trường chỉnh sửa khả dụng.*EmptyConfig/i)
    ).toBeTruthy()
    expect(
      screen.queryByRole('button', { name: 'Lưu cấu hình pipeline' })
    ).toBeNull()
    expect(api.getPipeline).toHaveBeenCalledOnce()
    expect(api.getPipelineConfig).toHaveBeenCalledOnce()
  })

  it('creates a step test only after choosing a step and source run', async () => {
    const createStepTest = vi
      .fn()
      .mockResolvedValue({ run_id: 'step-test-run', status: 'queued' })
    const api = apiFixture({
      getPipeline: vi.fn().mockResolvedValue(pipelineWithStep()),
      listRuns: vi.fn().mockResolvedValue({
        items: [
          {
            run_id: 'source-run',
            run_kind: 'full',
            status: 'ready',
            created_at: '2026-01-01T00:00:00Z',
          },
        ],
        next_offset: null,
      }),
      createStepTest,
      getRun: vi.fn().mockResolvedValue(runDetail('step-test-run')),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    await user.click(screen.getByRole('tab', { name: 'Pipeline' }))
    await user.selectOptions(screen.getByLabelText('Bước cần kiểm tra'), 'copy')
    await user.selectOptions(screen.getByLabelText('Run nguồn'), 'source-run')
    expect(createStepTest).not.toHaveBeenCalled()
    expect(
      screen.getByText(/có thể tạo run và gọi model\/provider/i)
    ).toBeTruthy()

    await user.click(screen.getByRole('button', { name: 'Kiểm tra bước' }))
    await waitFor(() =>
      expect(createStepTest).toHaveBeenCalledWith({
        step_id: 'copy',
        source_run_id: 'source-run',
      })
    )
    expect(api.getRun).toHaveBeenCalledWith('step-test-run')
  })

  it('opens the Pipeline tab when a recent run is selected', async () => {
    const api = apiFixture({
      listRuns: vi.fn().mockResolvedValue({
        items: [
          {
            run_id: 'run-sidebar-123',
            run_kind: 'full',
            status: 'ready',
            created_at: '2026-01-01T00:00:00Z',
          },
        ],
        next_offset: null,
      }),
      getRun: vi.fn().mockResolvedValue(runDetail('run-sidebar-123')),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await user.click(
      await screen.findByRole('button', {
        name: /run-sideba\s+ready/,
      })
    )

    expect(
      screen.getByRole('tab', { name: 'Pipeline' }).getAttribute('aria-selected')
    ).toBe('true')
    expect(
      await screen.findByRole('heading', { name: 'run-sidebar-' })
    ).toBeTruthy()
  })

  it('shows the provider warning and model result only after an explicit probe', async () => {
    const checkLlmModels = vi.fn().mockResolvedValue({
      proxy: 'ok',
      models: { 'content-text': { status: 'ok' } },
    })
    const api = apiFixture({ checkLlmModels })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    expect(checkLlmModels).not.toHaveBeenCalled()
    await user.click(screen.getByText('Chẩn đoán model'))
    await user.click(screen.getByLabelText('Content text'))
    expect(
      screen.getByText(/gửi request tới model\/provider đã cấu hình/i)
    ).toBeTruthy()
    await user.click(
      screen.getByRole('button', { name: 'Kiểm tra model đã chọn' })
    )

    await waitFor(() =>
      expect(checkLlmModels).toHaveBeenCalledWith(['content-text'])
    )
    expect(screen.getByText('content-text · ok')).toBeTruthy()
  })

  it('keeps Pipeline inputs after a create-run error', async () => {
    const api = apiFixture({
      createConversationRun: vi
        .fn()
        .mockRejectedValue(new Error('Provider is unavailable')),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    await user.click(screen.getByRole('tab', { name: 'Pipeline' }))
    const brief = screen.getByLabelText('Brief')
    await user.type(brief, 'Giữ brief sau lỗi')
    await user.click(screen.getByRole('button', { name: 'Tạo run' }))

    expect((await screen.findByRole('alert')).textContent).toContain(
      'Provider is unavailable'
    )
    expect((brief as HTMLTextAreaElement).value).toBe('Giữ brief sau lỗi')
  })

  it('exposes server pagination controls in the sidebar', async () => {
    const listConversations = vi
      .fn()
      .mockResolvedValueOnce({ items: [conversation], next_offset: 50 })
      .mockResolvedValueOnce({
        items: [{ ...conversation, id: 'conversation-2' }],
        next_offset: null,
      })
    const listRuns = vi
      .fn()
      .mockResolvedValueOnce({
        items: [
          {
            run_id: 'run-page-1',
            run_kind: 'full',
            status: 'ready',
            created_at: '2026-01-01T00:00:00Z',
          },
        ],
        next_offset: 50,
      })
      .mockResolvedValueOnce({
        items: [
          {
            run_id: 'run-page-2',
            run_kind: 'full',
            status: 'ready',
            created_at: '2026-01-02T00:00:00Z',
          },
        ],
        next_offset: null,
      })
    const api = apiFixture({ listConversations, listRuns })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    await user.click(screen.getByRole('button', { name: 'Tải thêm hội thoại' }))
    await user.click(screen.getByRole('button', { name: 'Tải thêm run' }))

    expect(listConversations).toHaveBeenNthCalledWith(2, 50, 50)
    expect(listRuns).toHaveBeenNthCalledWith(2, 50, 50)
  })
  it('creates a manual run with selected platforms only after explicit submit', async () => {
    const api = apiFixture({
      createConversationRun: vi.fn().mockResolvedValue({
        run_id: 'run-1',
        run_kind: 'full',
        status: 'ready',
        created_at: '2026-01-01T00:00:00Z',
      }),
      getRun: vi.fn().mockResolvedValue({
        run_id: 'run-1',
        run_kind: 'full',
        status: 'ready',
        brief: 'Ra mắt sản phẩm',
        execution_mode: 'manual',
        content_options: null,
        steps: [],
      }),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)
    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    await user.click(screen.getByRole('tab', { name: 'Pipeline' }))
    await user.type(screen.getByLabelText('Brief'), 'Ra mắt sản phẩm')
    await user.click(screen.getByRole('radio', { name: 'Thủ công từng bước' }))
    await user.click(screen.getByRole('button', { name: 'Tạo run' }))
    await waitFor(() =>
      expect(api.createConversationRun).toHaveBeenCalledWith(
        'conversation-1',
        expect.objectContaining({
          brief: 'Ra mắt sản phẩm',
          execution_mode: 'manual',
          platforms: ['instagram'],
          client_request_id: expect.any(String),
        })
      )
    )
    expect(api.getRun).toHaveBeenCalledWith('run-1')
  })

  it('loads independent image history on activation and paginates artifact previews', async () => {
    const firstEdit = {
      artifact_id: 'result-1',
      media_type: 'image/png',
      source_artifact_id: 'source-1',
      source_media_type: 'image/png',
      prompt: 'Ánh sáng ảnh sản phẩm',
      mode: 'edit' as const,
      created_at: '2026-01-01T00:00:00Z',
    }
    const secondEdit = {
      ...firstEdit,
      artifact_id: 'result-2',
      source_artifact_id: 'source-2',
      prompt: 'Ảnh thứ hai',
    }
    const listImageEdits = vi
      .fn()
      .mockResolvedValueOnce({ items: [firstEdit], next_offset: 20 })
      .mockResolvedValueOnce({ items: [secondEdit], next_offset: null })
    const api = apiFixture({ listImageEdits })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    expect(listImageEdits).not.toHaveBeenCalled()
    await user.click(screen.getByRole('tab', { name: 'Hình ảnh' }))

    await waitFor(() =>
      expect(listImageEdits).toHaveBeenNthCalledWith(1, 20, 0)
    )
    expect(
      screen.getByRole('img', { name: `Ảnh nguồn: ${firstEdit.prompt}` })
    ).toBeTruthy()
    expect(
      screen.getByRole('img', { name: `Ảnh kết quả: ${firstEdit.prompt}` })
    ).toBeTruthy()
    expect(
      screen
        .getByRole('link', { name: `Mở ảnh kết quả: ${firstEdit.prompt}` })
        .getAttribute('href')
    ).toBe('/image-edit/result-1')

    expect(
      screen
        .getByRole('link', { name: `Mở ảnh nguồn: ${firstEdit.prompt}` })
        .getAttribute('href')
    ).toBe('/image-edit/source-1')
    await user.click(screen.getByRole('button', { name: 'Tải thêm ảnh' }))
    await waitFor(() =>
      expect(listImageEdits).toHaveBeenNthCalledWith(2, 20, 20)
    )
    expect(screen.getByText('Ảnh thứ hai')).toBeTruthy()
  })

  it('uses the selected independent-image target and refreshes history after success', async () => {
    const file = new File(['png'], 'standalone.png', { type: 'image/png' })
    const listImageEdits = vi
      .fn()
      .mockResolvedValue({ items: [], next_offset: null })
    const createImageEdit = vi.fn().mockResolvedValue({
      artifact_id: 'result-independent',
      media_type: 'image/png',
    })
    const api = apiFixture({ createImageEdit, listImageEdits })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    await user.click(screen.getByRole('tab', { name: 'Hình ảnh' }))
    await user.upload(screen.getByLabelText(/Ảnh nguồn/), file)
    await user.type(screen.getByLabelText('Prompt'), 'Đổi nền ảnh')
    expect(createImageEdit).not.toHaveBeenCalled()
    expect(api.createConversationImage).not.toHaveBeenCalled()

    await user.click(screen.getByRole('radio', { name: 'Lịch sử chỉnh ảnh' }))
    const submitButton = screen.getByRole('button', {
      name: 'Gửi yêu cầu ảnh',
    })
    expect(screen.getByLabelText(/Ảnh nguồn/)).toHaveProperty(
      'files.length',
      1
    )
    expect((screen.getByLabelText('Prompt') as HTMLTextAreaElement).value).toBe(
      'Đổi nền ảnh'
    )
    expect(submitButton.hasAttribute('disabled')).toBe(false)
    const form = screen.getByRole('form', {
      name: 'Yêu cầu chỉnh ảnh',
    }) as HTMLFormElement
    fireEvent.submit(form)
    await waitFor(() =>
      expect(createImageEdit).toHaveBeenCalledWith(
        file,
        'Đổi nền ảnh',
        'reference'
      )
    )
    await waitFor(() => expect(listImageEdits).toHaveBeenCalledTimes(2))
    expect(api.createConversationImage).not.toHaveBeenCalled()
  })

  it('retains image form inputs when the image request fails', async () => {
    const file = new File(['png'], 'retry.png', { type: 'image/png' })
    const api = apiFixture({
      createImageEdit: vi.fn().mockRejectedValue(new Error('Provider unavailable')),
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)

    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    await user.click(screen.getByRole('tab', { name: 'Hình ảnh' }))
    const fileInput = screen.getByLabelText(/Ảnh nguồn/) as HTMLInputElement
    const promptInput = screen.getByLabelText('Prompt') as HTMLTextAreaElement
    await user.upload(fileInput, file)
    await user.type(promptInput, 'Giữ lại brief ảnh')
    await user.click(screen.getByRole('radio', { name: 'Lịch sử chỉnh ảnh' }))
    fireEvent.submit(
      screen.getByRole('form', { name: 'Yêu cầu chỉnh ảnh' })
    )

    await waitFor(() => expect(screen.getByRole('alert').textContent).toMatch(/Provider unavailable/))
    expect(fileInput.files?.[0]).toBe(file)
    expect(promptInput.value).toBe('Giữ lại brief ảnh')
  })
  it('sends conversation images only after explicit target choice and shows result artifacts', async () => {
    const imageResponse = {
      id: 'image-1',
      prompt: 'Làm sáng ảnh',
      mode: 'reference' as const,
      source_artifact_id: 'source-1',
      source_media_type: 'image/png',
      result_artifact_id: 'result-1',
      result_media_type: 'image/png',
      status: 'succeeded',
      error: null,
      created_at: '2026-01-01T00:00:00Z',
    }
    const imageEvent = {
      id: 7,
      kind: 'image' as const,
      created_at: imageResponse.created_at,
      data: imageResponse,
    }
    const listEvents = vi
      .fn()
      .mockResolvedValueOnce({ items: [], next_after_id: null })
      .mockResolvedValue({ items: [imageEvent], next_after_id: null })
    const api = apiFixture({
      createConversationImage: vi.fn().mockResolvedValue(imageResponse),
      listEvents,
    })
    const user = userEvent.setup()
    render(<StudioPage api={api} />)
    await screen.findByRole('heading', { name: 'Câu chuyện thương hiệu' })
    await user.click(screen.getByRole('tab', { name: 'Hình ảnh' }))
    const image = new File(['png'], 'source.png', { type: 'image/png' })
    await user.upload(screen.getByLabelText(/Ảnh nguồn/), image)
    expect(screen.getByLabelText(/Ảnh nguồn/)).toHaveProperty('files.length', 1)
    await user.type(screen.getByLabelText('Prompt'), 'Làm sáng ảnh')
    expect(api.createConversationImage).not.toHaveBeenCalled()
    expect(api.createImageEdit).not.toHaveBeenCalled()
    await user.click(
      screen.getByRole('radio', { name: /Hội thoại đang chọn/ })
    )
    fireEvent.submit(
      screen.getByRole('form', { name: 'Yêu cầu chỉnh ảnh' })
    )
    await waitFor(() =>
      expect(api.createConversationImage).toHaveBeenCalledWith(
        'conversation-1',
        image,
        'Làm sáng ảnh',
        'reference',
        expect.any(String)
      )
    )
    expect(screen.getByText('Yêu cầu ảnh · succeeded')).toBeTruthy()

    await user.click(screen.getByRole('tab', { name: 'Hội thoại' }))
    expect(
      await screen.findByRole('img', { name: 'Ảnh kết quả: Làm sáng ảnh' })
    ).toBeTruthy()
    expect(
      screen
        .getByRole('link', { name: 'Mở ảnh nguồn: Làm sáng ảnh' })
        .getAttribute('href')
    ).toBe('/image-edit/source-1')
    expect(
      screen
        .getByRole('link', { name: 'Mở ảnh kết quả: Làm sáng ảnh' })
        .getAttribute('href')
    ).toBe('/image-edit/result-1')
  })
  it('closes the sidebar with Escape and restores focus', async () => {
    const user = userEvent.setup()
    render(<StudioPage api={apiFixture()} />)
    const menu = screen.getByRole('button', { name: 'Menu' })

    await user.click(menu)
    expect(menu.getAttribute('aria-expanded')).toBe('true')

    await user.keyboard('{Escape}')
    expect(menu.getAttribute('aria-expanded')).toBe('false')
    expect(document.activeElement).toBe(menu)
  })
})
