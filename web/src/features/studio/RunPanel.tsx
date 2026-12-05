import type { StudioApi } from '../../api/client'
import type { RunDetail } from '../../api/types'

interface RunPanelProps {
  api: StudioApi
  run: RunDetail | null
  pending: boolean
  onAdvance: (stepId: string) => void
  onResume: () => void
  onRetry: (variantId: string, platform?: string) => void
  onClose: () => void
}

interface FailedVariant {
  variantId: string
  platform?: string
}

function failedVariants(run: RunDetail): FailedVariant[] {
  return run.steps.flatMap((step) => {
    if (
      step.state.status !== 'failed' ||
      !step.state.output ||
      typeof step.state.output !== 'object'
    )
      return []
    if (
      !('variants' in step.state.output) ||
      !Array.isArray(step.state.output.variants)
    )
      return []
    return step.state.output.variants.flatMap((variant) => {
      if (
        !variant ||
        typeof variant !== 'object' ||
        !('variant_id' in variant) ||
        !('status' in variant)
      )
        return []
      const variantId = variant.variant_id
      const status = variant.status
      const platform = 'platform' in variant ? variant.platform : undefined
      return typeof variantId === 'string' && status === 'failed'
        ? [
            {
              variantId,
              platform: typeof platform === 'string' ? platform : undefined,
            },
          ]
        : []
    })
  })
}

export function RunPanel({
  api,
  run,
  pending,
  onAdvance,
  onResume,
  onRetry,
  onClose,
}: RunPanelProps) {
  if (!run) return null
  const nextStep =
    run.steps.find((step) => step.state.status === 'running') ??
    run.steps.find((step) => step.state.status === 'failed')
  const canAdvance =
    run.execution_mode === 'manual' &&
    ['ready', 'awaiting_review'].includes(run.status) &&
    Boolean(nextStep)
  const canResume = run.status === 'failed'
  const failedVariantsForRetry = failedVariants(run)

  return (
    <aside className="run-panel" aria-labelledby="run-panel-title">
      <div className="run-panel-header">
        <div>
          <p className="eyebrow">RUN DETAIL</p>
          <h2 id="run-panel-title">{run.run_id.slice(0, 12)}</h2>
        </div>
        <button
          type="button"
          className="close-button"
          onClick={onClose}
          aria-label="Đóng chi tiết run"
        >
          ×
        </button>
      </div>
      <div className="run-status-row">
        <span className={`status-pill status-${run.status}`}>{run.status}</span>
        <span>{run.execution_mode === 'manual' ? 'Thủ công' : 'Tự động'}</span>
      </div>
      {run.brief && <p className="run-brief">{run.brief}</p>}
      <ol className="run-step-list">
        {run.steps.map((step) => (
          <li
            key={`${step.step_id}-${step.attempt}`}
            className={`run-step run-step-${step.state.status}`}
          >
            <span className="step-indicator">
              {step.state.status === 'succeeded' ? '✓' : step.attempt}
            </span>
            <div>
              <strong>{step.step_id}</strong>
              <small>
                {step.state.status} · attempt {step.attempt}
              </small>
              {step.state.error && (
                <p className="step-error">{step.state.error.message}</p>
              )}
              {step.artifacts.map((artifact) => (
                <a
                  key={artifact.artifact_id}
                  href={api.getArtifactUrl(artifact.artifact_id, 'run')}
                  target="_blank"
                  rel="noreferrer"
                >
                  Mở artifact
                </a>
              ))}
            </div>
          </li>
        ))}
      </ol>
      <div className="run-actions">
        {canAdvance && nextStep && (
          <button
            type="button"
            className="primary-button"
            onClick={() => onAdvance(nextStep.step_id)}
            disabled={pending}
          >
            Duyệt bước {nextStep.step_id}
          </button>
        )}
        {canResume && (
          <button
            type="button"
            className="quiet-button"
            onClick={onResume}
            disabled={pending}
          >
            Resume run
          </button>
        )}
        {failedVariantsForRetry.map((variant) => (
          <button
            key={variant.variantId}
            type="button"
            className="quiet-button"
            onClick={() => onRetry(variant.variantId, variant.platform)}
            disabled={pending}
          >
            Retry image variant {variant.variantId}
          </button>
        ))}
      </div>
      <p className="run-footnote">
        Trạng thái lấy trực tiếp từ API. Run tự động chỉ được poll khi
        queued/running.
      </p>
    </aside>
  )
}
