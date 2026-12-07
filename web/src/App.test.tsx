import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'

const nodeIds = ['idea', 'research', 'approval', 'analysis', 'content', 'image'] as const
const nodeStatuses: Record<(typeof nodeIds)[number], string> = {
  idea: 'locked', research: 'succeeded', approval: 'awaiting_approval',
  analysis: 'locked', content: 'locked', image: 'locked',
}
const workflow = {
  run_id: 'run-1',
  status: 'awaiting_approval',
  nodes: nodeIds.map((id) => ({
    id,
    dependencies: [],
    status: nodeStatuses[id],
    latest_version: id === 'research' ? 1 : null,
    available_versions: id === 'research' ? [1] : [],
    attempts: id === 'research' ? [{
      step_id: 'research_web', attempt: 1, status: 'succeeded', input: null,
      output: {
        summary: 'Tóm tắt nghiên cứu',
        sources: [{ source_id: 'source-1', title: 'Nguồn nghiên cứu', url: 'https://example.com/source', excerpt: 'Đoạn trích.' }],
      }, state: { error: null }, stale: false,
    }] : [],
  })),
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

let fetchMock: ReturnType<typeof vi.fn<typeof fetch>>

beforeEach(() => {
  fetchMock = vi.fn<typeof fetch>(async (input, init) => {
    const path = String(input)
    if (path === '/studio/runs?limit=50') return jsonResponse({ items: [] })
    if (path === '/studio/platforms') return jsonResponse({ platforms: { facebook: {}, instagram: {} } })
    if (path === '/studio/runs' && init?.method === 'POST') return jsonResponse({ run_id: 'run-1', status: 'queued' }, 202)
    if (path === '/studio/runs/run-1/workflow') return jsonResponse(workflow)
    if (path === '/studio/runs/run-1/research/approve' && init?.method === 'POST') return jsonResponse({ run_id: 'run-1', status: 'queued' }, 202)
    if (path === '/studio/runs/run-1') return jsonResponse({
      brief: 'Brief kiểm thử', execution_mode: 'automatic', content_options: {
        platforms: [{ platform: 'facebook', format: 'feed', target_chars: 1200 }],
        image_variants: [{ variant_id: 'facebook-default', width: 1920, height: 1080, platform: 'facebook', layout: 'landscape' }],
      },
    })
    return jsonResponse({ detail: 'Not found' }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('Studio workflow canvas', () => {
  it('opens the brief form when history contains only completed runs', async () => {
    fetchMock.mockImplementation(async (input) => {
      const path = String(input)
      if (path === '/studio/runs?limit=50') return jsonResponse({ items: [{ run_id: 'run-old', run_kind: 'full', status: 'succeeded', created_at: '2025-01-01T00:00:00Z' }] })
      if (path === '/studio/platforms') return jsonResponse({ platforms: { facebook: {} } })
      if (path === '/studio/runs/run-old/workflow') return jsonResponse({ ...workflow, run_id: 'run-old', status: 'succeeded' })
      if (path === '/studio/runs/run-old') return jsonResponse({ brief: 'Nội dung đã xong', execution_mode: 'automatic' })
      return jsonResponse({ detail: 'Not found' }, 404)
    })

    const user = userEvent.setup()
    render(<App />)

    expect(await screen.findByLabelText('Bạn muốn tạo nội dung gì?')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: /Lịch sử/ }))
    await user.click(await screen.findByRole('button', { name: /run-old/ }))
    expect(await screen.findByText('Nội dung đã xong', { selector: '.saved-brief' })).toBeTruthy()
  })

  it('creates a run using the selected brief and platforms, then displays backend workflow data', async () => {
    const user = userEvent.setup()
    render(<App />)

    const brief = await screen.findByLabelText('Bạn muốn tạo nội dung gì?')
    expect(brief.getAttribute('aria-describedby')).toBeNull()
    expect(screen.queryByText(/Brief được gửi tới Exa/)).toBeNull()
    await user.type(brief, 'Brief kiểm thử')
    await user.click(screen.getByLabelText('instagram'))
    await user.click(screen.getByRole('button', { name: /Bắt đầu pipeline/ }))

    expect(await screen.findByText('Brief kiểm thử', { selector: '.saved-brief' })).toBeTruthy()
    expect(screen.getByText('facebook: 1920 × 1080')).toBeTruthy()
    const createCall = fetchMock.mock.calls.find(([path, init]) => String(path) === '/studio/runs' && init?.method === 'POST')
    const createBody = JSON.parse(String(createCall?.[1]?.body))
    expect(createBody.content_options.image_variants).toHaveLength(2)
    expect(createBody.content_options.image_variants.map((variant: { width: number; height: number }) => [variant.width, variant.height])).toEqual([[2048, 2048], [2048, 2048]])

    const approvalNode = screen.getByText('Duyệt nghiên cứu', { selector: '.node-title' }).closest('article')!
    await user.click(approvalNode.querySelector('.node-select')!)
    await user.click(screen.getByRole('button', { name: 'Duyệt nghiên cứu' }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      '/studio/runs/run-1/research/approve',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ research_version: 1 }) }),
    ))
  })

  it('sends per-image resolution choices and image count to the backend', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.type(await screen.findByLabelText('Bạn muốn tạo nội dung gì?'), 'Brief ảnh 2K')
    await user.selectOptions(screen.getByLabelText('Số ảnh mỗi nền tảng'), '2')
    await user.selectOptions(screen.getByLabelText('Kích thước ảnh 1 · facebook'), '1024x1024')
    await user.click(screen.getByRole('button', { name: /Bắt đầu pipeline/ }))

    const createCall = fetchMock.mock.calls.find(([path, init]) => String(path) === '/studio/runs' && init?.method === 'POST')
    const body = JSON.parse(String(createCall?.[1]?.body))
    expect(body.content_options.image_variants.map((variant: { variant_id: string; width: number; height: number }) => [variant.variant_id, variant.width, variant.height])).toEqual([
      ['facebook-1', 1024, 1024],
      ['facebook-2', 2048, 2048],
    ])
  })

  it('runs the next manual step through the trigger control', async () => {
    let currentDetail = { brief: 'Brief theo bước', execution_mode: 'manual', status: 'ready', steps: [] as unknown[] }
    let currentWorkflow = { ...workflow, status: 'ready' }
    fetchMock.mockImplementation(async (input, init) => {
      const path = String(input)
      if (path === '/studio/runs?limit=50') return jsonResponse({ items: [] })
      if (path === '/studio/platforms') return jsonResponse({ platforms: { facebook: {} } })
      if (path === '/studio/runs' && init?.method === 'POST') return jsonResponse({ run_id: 'run-1', status: 'ready' }, 202)
      if (path === '/studio/runs/run-1/steps/next' && init?.method === 'POST') {
        const stepId = JSON.parse(String(init.body)).expected_step_id
        const steps = stepId === 'input'
          ? [{ step_id: 'input', attempt: 1, state: { status: 'succeeded' } }]
          : [
              { step_id: 'input', attempt: 1, state: { status: 'succeeded' } },
              { step_id: 'research_web', attempt: 1, state: { status: 'succeeded' } },
            ]
        currentDetail = { ...currentDetail, status: 'awaiting_review', steps }
        currentWorkflow = { ...currentWorkflow, status: 'awaiting_review' }
        return jsonResponse(currentDetail)
      }
      if (path === '/studio/runs/run-1/workflow') return jsonResponse(currentWorkflow)
      if (path === '/studio/runs/run-1') return jsonResponse(currentDetail)
      return jsonResponse({ detail: 'Not found' }, 404)
    })

    const user = userEvent.setup()
    render(<App />)
    await user.type(await screen.findByLabelText('Bạn muốn tạo nội dung gì?'), 'Brief theo bước')
    await user.click(screen.getByRole('radio', { name: /Từng bước/ }))
    await user.click(screen.getByRole('button', { name: /Bắt đầu pipeline/ }))
    await user.click(await screen.findByRole('button', { name: 'Chạy bước tiếp: Nghiên cứu' }))
    expect((await screen.findByRole('link', { name: 'Nguồn nghiên cứu' })).getAttribute('href')).toBe('https://example.com/source')
    expect(screen.queryByRole('link', { name: 'Tải danh sách nguồn đã duyệt' })).toBeNull()

    expect(fetchMock).toHaveBeenCalledWith('/studio/runs', expect.objectContaining({
      method: 'POST',
      body: expect.stringContaining('content_options'),
    }))
    expect(fetchMock.mock.calls.filter(([path]) => String(path) === '/studio/runs/run-1/steps/next').map(([, init]) => JSON.parse(String(init?.body)).expected_step_id)).toEqual(['input', 'research_web'])
  })

  it('retries a failed automatic run through the resume endpoint', async () => {
    const failedWorkflow = {
      ...workflow,
      status: 'failed',
      nodes: workflow.nodes.map((node) => node.id === 'research' ? {
        ...node, status: 'failed', attempts: [{
          step_id: 'research_web', attempt: 1, status: 'failed', input: null, output: null,
          state: { error: { code: 'provider_error', message: 'Temporary failure' } }, stale: false,
        }],
      } : node),
    }
    fetchMock.mockImplementation(async (input, init) => {
      const path = String(input)
      if (path === '/studio/runs?limit=50') return jsonResponse({ items: [{ run_id: 'run-1', run_kind: 'full', status: 'failed', created_at: '2025-01-01T00:00:00Z' }] })
      if (path === '/studio/platforms') return jsonResponse({ platforms: { facebook: {} } })
      if (path === '/studio/runs/run-1/workflow') return jsonResponse(failedWorkflow)
      if (path === '/studio/runs/run-1') return jsonResponse({ brief: 'Brief lỗi', execution_mode: 'automatic', status: 'failed', steps: [{ step_id: 'research_web', attempt: 1, state: { status: 'failed' } }] })
      if (path === '/studio/runs/run-1/resume' && init?.method === 'POST') return jsonResponse({ run_id: 'run-1', status: 'queued' }, 202)
      return jsonResponse({ detail: 'Not found' }, 404)
    })

    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: 'Thử lại bước lỗi' }))

    expect(fetchMock).toHaveBeenCalledWith('/studio/runs/run-1/resume', expect.objectContaining({ method: 'POST' }))
  })

  it('retries one failed image variant from its detailed result', async () => {
    const failedImageWorkflow = {
      ...workflow,
      status: 'failed',
      nodes: workflow.nodes.map((node) => node.id === 'image' ? {
        ...node,
        status: 'failed',
        attempts: [{
          step_id: 'generate_image', attempt: 1, status: 'failed', input: null,
          output: { variants: [{ variant_id: 'square', platform: 'facebook', status: 'failed', error: { code: 'image_error', message: 'Image retry needed' } }] },
          state: { error: { code: 'image_error', message: 'Image retry needed' } }, stale: false,
        }],
      } : node),
    }
    fetchMock.mockImplementation(async (input, init) => {
      const path = String(input)
      if (path === '/studio/runs?limit=50') return jsonResponse({ items: [{ run_id: 'run-1', run_kind: 'full', status: 'failed', created_at: '2025-01-01T00:00:00Z' }] })
      if (path === '/studio/platforms') return jsonResponse({ platforms: { facebook: {} } })
      if (path === '/studio/runs/run-1/workflow') return jsonResponse(failedImageWorkflow)
      if (path === '/studio/runs/run-1') return jsonResponse({ brief: 'Brief ảnh lỗi', execution_mode: 'automatic', status: 'failed', steps: [{ step_id: 'generate_image', attempt: 1, state: { status: 'failed' } }] })
      if (path === '/studio/runs/run-1/image-variants/square/retry?platform=facebook' && init?.method === 'POST') return jsonResponse({ run_id: 'run-1', status: 'succeeded' })
      return jsonResponse({ detail: 'Not found' }, 404)
    })

    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: 'Xem ảnh lỗi' }))
    await user.click(await screen.findByRole('button', { name: 'Thử lại ảnh' }))

    expect(fetchMock).toHaveBeenCalledWith('/studio/runs/run-1/image-variants/square/retry?platform=facebook', expect.objectContaining({ method: 'POST' }))
  })

  it('localizes API approval errors in the Vietnamese interface', async () => {
    fetchMock.mockImplementation(async (input, init) => {
      const path = String(input)
      if (path === '/studio/runs?limit=50') return jsonResponse({ items: [{ run_id: 'run-1', run_kind: 'full', status: 'awaiting_approval', created_at: '2025-01-01T00:00:00Z' }] })
      if (path === '/studio/platforms') return jsonResponse({ platforms: { facebook: {} } })
      if (path === '/studio/runs/run-1/workflow') return jsonResponse(workflow)
      if (path === '/studio/runs/run-1' && init?.method !== 'POST') return jsonResponse({ brief: 'Brief kiểm thử', execution_mode: 'automatic' })
      if (path === '/studio/runs/run-1/research/approve') return jsonResponse({ detail: 'Research approval conflict' }, 409)
      return jsonResponse({ detail: 'Not found' }, 404)
    })

    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByText('Duyệt nghiên cứu', { selector: '.node-title' }))
    await user.click(screen.getByRole('button', { name: 'Duyệt nghiên cứu' }))

    expect(await screen.findByText('Không thể duyệt nghiên cứu ở trạng thái hiện tại.')).toBeTruthy()
    expect(screen.queryByText('Research approval conflict')).toBeNull()
  })

  it('keeps keyboard focus inside the history drawer and restores it on close', async () => {
    const user = userEvent.setup()
    render(<App />)
    const trigger = await screen.findByRole('button', { name: /Lịch sử/ })
    await user.click(trigger)
    const closeButton = screen.getByRole('button', { name: 'Đóng' })
    const createButton = screen.getByRole('button', { name: /Tạo luồng mới/ })
    await waitFor(() => expect(document.activeElement).toBe(closeButton))
    await user.tab({ shift: true })
    expect(document.activeElement).toBe(createButton)
    await user.keyboard('{Escape}')
    await waitFor(() => expect(document.activeElement).toBe(trigger))
  })

  it('shows the backend failure reason when a step has no output', async () => {
    const failedWorkflow = {
      ...workflow,
      status: 'failed',
      nodes: workflow.nodes.map((node) => node.id === 'research' ? {
        ...node,
        status: 'failed',
        attempts: [{
          step_id: 'research_web', attempt: 1, status: 'failed', input: null,
          output: null,
          state: { error: { code: 'validation_error', message: 'EXA_API_KEY must be configured' } },
          stale: false,
        }],
      } : node),
    }
    fetchMock.mockImplementation(async (input) => {
      const path = String(input)
      if (path === '/studio/runs?limit=50') return jsonResponse({ items: [{ run_id: 'run-1', run_kind: 'full', status: 'failed', created_at: '2025-01-01T00:00:00Z' }] })
      if (path === '/studio/platforms') return jsonResponse({ platforms: { facebook: {} } })
      if (path === '/studio/runs/run-1/workflow') return jsonResponse(failedWorkflow)
      if (path === '/studio/runs/run-1') return jsonResponse({ brief: 'Brief lỗi', execution_mode: 'automatic' })
      return jsonResponse({ detail: 'Not found' }, 404)
    })

    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: /Nghiên cứu/ }))
    expect(await screen.findByText(/Thiếu Exa API key/)).toBeTruthy()
    expect(screen.queryByText('EXA_API_KEY must be configured')).toBeNull()
  })

  it('renders outputs from the selected node rather than demo content', async () => {
    const runPage = jsonResponse({ items: [{ run_id: 'run-1', run_kind: 'full', status: 'awaiting_approval', created_at: '2025-01-01T00:00:00Z' }] })
    fetchMock.mockImplementation(async (input) => {
      const path = String(input)
      if (path === '/studio/runs?limit=50') return runPage.clone()
      if (path === '/studio/platforms') return jsonResponse({ platforms: { facebook: {} } })
      if (path === '/studio/runs/run-1/workflow') return jsonResponse(workflow)
      if (path === '/studio/runs/run-1') return jsonResponse({ brief: 'Nội dung thật từ API', execution_mode: 'automatic' })
      return jsonResponse({ detail: 'Not found' }, 404)
    })

    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: /Nghiên cứu/ }))
    expect(await screen.findByRole('link', { name: 'Nguồn nghiên cứu' })).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'JSON' }))
    expect(screen.getByText(/"sources"/)).toBeTruthy()
  })
})
