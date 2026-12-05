import { useEffect, useState } from 'react'
import type { StudioApi } from '../../api/client'
import type {
  CreateRunRequest,
  ExecutionMode,
  PlatformName,
  PipelineStep,
} from '../../api/types'
import type { StudioState } from './useStudio'
import { RunPanel } from './RunPanel'

interface PipelineWorkspaceProps {
  api: StudioApi
  state: StudioState
}

const platformLabels: Record<PlatformName, string> = {
  facebook: 'Facebook',
  instagram: 'Instagram',
  linkedin: 'LinkedIn',
  tiktok: 'TikTok',
}

function stepName(step: PipelineStep): string {
  return step.label || step.id
}

export function PipelineWorkspace({ api, state }: PipelineWorkspaceProps) {
  const [brief, setBrief] = useState('')
  const [executionMode, setExecutionMode] = useState<ExecutionMode>('automatic')
  const [platforms, setPlatforms] = useState<PlatformName[]>([])
  const [attachToConversation, setAttachToConversation] = useState(
    Boolean(state.selectedConversationId)
  )
  const [stepId, setStepId] = useState('')
  const [sourceRunId, setSourceRunId] = useState('')

  useEffect(() => {
    setPlatforms((current) => {
      if (current.length > 0 || !state.platforms) return current
      const first = Object.keys(state.platforms.platforms)[0] as
        | PlatformName
        | undefined
      return first ? [first] : current
    })
  }, [state.platforms])

  const steps = state.pipeline?.steps ?? []
  const configuredSteps = Object.entries(state.pipelineConfig?.steps ?? {}).filter(
    ([, config]) => Object.keys(config).length > 0
  ).length

  function togglePlatform(platform: PlatformName) {
    setPlatforms((current) =>
      current.includes(platform)
        ? current.filter((item) => item !== platform)
        : [...current, platform]
    )
  }

  async function handleRunSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!brief.trim() || platforms.length === 0 || state.actionPending) return
    const request: CreateRunRequest = {
      brief: brief.trim(),
      execution_mode: executionMode,
      platforms,
    }
    await state.createRun(
      request,
      attachToConversation && Boolean(state.selectedConversationId)
    )
  }

  async function handleStepTest(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!stepId || !sourceRunId || state.actionPending) return
    await state.testStep({ step_id: stepId, source_run_id: sourceRunId })
  }

  return (
    <section className="pipeline-workspace" aria-labelledby="pipeline-title">
      <div className="workspace-heading">
        <div>
          <p className="eyebrow">PIPELINE</p>
          <h1 id="pipeline-title">Run nội dung</h1>
          <p className="page-intro">
            Tạo run, theo dõi từng bước và kiểm tra lại một bước bằng dữ liệu đã có.
          </p>
        </div>
      </div>

      <div className="pipeline-grid">
        <div className="pipeline-primary">
          <form
            className="run-form"
            onSubmit={handleRunSubmit}
            aria-labelledby="run-form-title"
          >
            <div className="form-heading">
              <div>
                <h2 id="run-form-title">Tạo run</h2>
              </div>
            </div>
            <label htmlFor="run-brief">Brief</label>
            <textarea
              id="run-brief"
              name="brief"
              value={brief}
              onChange={(event) => setBrief(event.target.value)}
              placeholder="Mô tả nội dung cần tạo…"
              rows={3}
              maxLength={20000}
              required
            />
            <fieldset>
              <legend>Chế độ chạy</legend>
              <label>
                <input
                  type="radio"
                  name="execution-mode"
                  value="automatic"
                  checked={executionMode === 'automatic'}
                  onChange={() => setExecutionMode('automatic')}
                />{' '}
                Tự động
              </label>
              <label>
                <input
                  type="radio"
                  name="execution-mode"
                  value="manual"
                  checked={executionMode === 'manual'}
                  onChange={() => setExecutionMode('manual')}
                />{' '}
                Thủ công từng bước
              </label>
            </fieldset>
            <fieldset>
              <legend>Nền tảng</legend>
              {state.platforms
                ? Object.keys(state.platforms.platforms).map((name) => {
                    const platform = name as PlatformName
                    return (
                      <label key={platform}>
                        <input
                          type="checkbox"
                          name="platforms"
                          value={platform}
                          checked={platforms.includes(platform)}
                          onChange={() => togglePlatform(platform)}
                        />{' '}
                        {platformLabels[platform] ?? platform}
                      </label>
                    )
                  })
                : <p className="field-hint">Đang tải nền tảng từ API…</p>}
            </fieldset>
            <label className="inline-control">
              <input
                type="checkbox"
                checked={attachToConversation}
                onChange={(event) => setAttachToConversation(event.target.checked)}
                disabled={!state.selectedConversationId}
              />
              Gắn với hội thoại đang chọn
            </label>
            <div className="form-actions">
              <span className="field-hint">
                Run được tạo trong backend; không gửi nội dung ra nền tảng bên ngoài.
              </span>
              <button
                type="submit"
                className="primary-button"
                disabled={
                  state.actionPending || !brief.trim() || platforms.length === 0
                }
              >
                {state.actionPending ? 'Đang tạo…' : 'Tạo run'}
              </button>
            </div>
          </form>

          <section className="pipeline-metadata" aria-labelledby="pipeline-steps-title">
            <div className="section-heading">
              <h2 id="pipeline-steps-title">Các bước đang đăng ký</h2>
              {state.pipeline && (
                <span className="history-count">{state.pipeline.steps.length}</span>
              )}
            </div>
            {steps.length === 0 ? (
              <p className="empty-card">
                {state.pipeline
                  ? 'API chưa đăng ký bước pipeline nào.'
                  : 'Đang tải pipeline…'}
              </p>
            ) : (
              <ol className="pipeline-step-list">
                {steps.map((step) => (
                  <li key={step.id}>
                    <span className="step-position">{step.position}</span>
                    <div>
                      <strong>{stepName(step)}</strong>
                      <small>
                        {step.type} · v{step.version} · {step.id}
                      </small>
                    </div>
                  </li>
                ))}
              </ol>
            )}
            <div className="pipeline-config-note">
              <h3>Cấu hình</h3>
              {state.pipelineConfig ? (
                configuredSteps > 0 ? (
                  <p>{configuredSteps} bước có cấu hình được lưu từ API.</p>
                ) : (
                  <p>
                    Cấu hình chưa có trường chỉnh sửa khả dụng: các bước hiện dùng EmptyConfig.
                  </p>
                )
              ) : (
                <p>Đang tải cấu hình từ API…</p>
              )}
            </div>
          </section>

          <form
            className="step-test-form"
            onSubmit={handleStepTest}
            aria-labelledby="step-test-title"
          >
            <h2 id="step-test-title">Kiểm tra một bước</h2>
            <p className="field-hint">
              Thao tác này có thể tạo run và gọi model/provider đã cấu hình.
            </p>
            <label htmlFor="step-test-step">Bước cần kiểm tra</label>
            <select
              id="step-test-step"
              value={stepId}
              onChange={(event) => setStepId(event.target.value)}
              required
            >
              <option value="">Chọn bước</option>
              {steps.map((step) => (
                <option key={step.id} value={step.id}>
                  {stepName(step)}
                </option>
              ))}
            </select>
            <label htmlFor="step-test-source">Run nguồn</label>
            <select
              id="step-test-source"
              value={sourceRunId}
              onChange={(event) => setSourceRunId(event.target.value)}
              required
            >
              <option value="">Chọn run nguồn</option>
              {state.runs.map((run) => (
                <option key={run.run_id} value={run.run_id}>
                  {run.run_id} · {run.status}
                </option>
              ))}
            </select>
            <button
              type="submit"
              className="quiet-button"
              disabled={state.actionPending || !stepId || !sourceRunId}
            >
              {state.actionPending ? 'Đang kiểm tra…' : 'Kiểm tra bước'}
            </button>
          </form>
        </div>

        <aside className="pipeline-runs" aria-label="Lịch sử run và chi tiết">
          <section className="run-list" aria-labelledby="pipeline-run-list-title">
            <div className="section-heading">
              <h2 id="pipeline-run-list-title">Chọn run</h2>
              <span className="history-count">{state.runs.length}</span>
            </div>
            {state.runs.length === 0 ? (
              <p className="sidebar-empty">Chưa có run từ API.</p>
            ) : (
              <ul>
                {state.runs.map((run) => (
                  <li key={run.run_id}>
                    <button
                      type="button"
                      className="history-item"
                      aria-pressed={state.selectedRun?.run_id === run.run_id}
                      onClick={() => void state.openRun(run.run_id)}
                    >
                      <span className="history-title">{run.run_id}</span>
                      <span className="history-detail">
                        {run.run_kind} · {run.status}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <RunPanel
            api={api}
            run={state.selectedRun}
            pending={state.actionPending}
            onAdvance={(id) => void state.advanceRun(id)}
            onResume={() => void state.resumeRun()}
            onRetry={(id, platform) => void state.retryVariant(id, platform)}
            onClose={state.clearRun}
          />
        </aside>
      </div>

      {state.error && (
        <p className="error-banner" role="alert">
          {state.error}
        </p>
      )}
      {state.syncError && (
        <p className="sync-banner" role="status">
          Dữ liệu có thể chưa mới nhất: {state.syncError}
        </p>
      )}
    </section>
  )
}
