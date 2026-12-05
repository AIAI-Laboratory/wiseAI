import { useCallback, useEffect, useRef, useState } from 'react'
import type { StudioApi } from '../../api/client'
import type {
  ImageEditResponse,
  ImageEditSummary,
  ImageMode,
  ImageRequestSummary,
} from '../../api/types'
import type { StudioState } from './useStudio'

const IMAGE_PAGE_SIZE = 20
type ImageTarget = 'independent' | 'conversation'
type Feedback = { kind: 'success' | 'error'; message: string }

interface ImageComposerProps {
  api: StudioApi
  state: StudioState
  active: boolean
}

interface ArtifactPreviewProps {
  api: StudioApi
  artifactId: string
  linkLabel: string
  alt: string
}

function ArtifactPreview({
  api,
  artifactId,
  linkLabel,
  alt,
}: ArtifactPreviewProps) {
  const url = api.getArtifactUrl(artifactId, 'image-edit')
  return (
    <a
      className="artifact-preview"
      href={url}
      aria-label={linkLabel}
      target="_blank"
      rel="noopener noreferrer"
    >
      <img src={url} alt={alt} loading="lazy" />
    </a>
  )
}

function errorMessage(cause: unknown): string {
  return cause instanceof Error ? cause.message : 'Không gửi được yêu cầu ảnh'
}

export function ImageComposer({ api, state, active }: ImageComposerProps) {
  const [file, setFile] = useState<File | null>(null)
  const [prompt, setPrompt] = useState('')
  const [mode, setMode] = useState<ImageMode>('reference')
  const [target, setTarget] = useState<ImageTarget>('independent')
  const [feedback, setFeedback] = useState<Feedback | null>(null)
  const [imagePending, setImagePending] = useState(false)
  const [conversationResponse, setConversationResponse] =
    useState<ImageRequestSummary | null>(null)
  const [editResponse, setEditResponse] = useState<ImageEditResponse | null>(
    null
  )
  const [history, setHistory] = useState<ImageEditSummary[]>([])
  const [historyNextOffset, setHistoryNextOffset] = useState<number | null>(
    null
  )
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const historyRequested = useRef(false)
  const historyRequestId = useRef(0)
  const submitting = useRef(false)

  const loadImageHistory = useCallback(
    async (offset: number, append: boolean) => {
      const requestId = ++historyRequestId.current
      setHistoryLoading(true)
      setHistoryError(null)
      try {
        const page = await api.listImageEdits(IMAGE_PAGE_SIZE, offset)
        if (requestId !== historyRequestId.current) return false
        setHistory((current) => {
          if (!append) return page.items
          const currentIds = new Set(
            current.map((item) => item.artifact_id)
          )
          return [
            ...current,
            ...page.items.filter((item) => !currentIds.has(item.artifact_id)),
          ]
        })
        setHistoryNextOffset(page.next_offset)
        return true
      } catch (cause) {
        if (requestId === historyRequestId.current) {
          setHistoryError(errorMessage(cause))
        }
        return false
      } finally {
        if (requestId === historyRequestId.current) {
          setHistoryLoading(false)
        }
      }
    },
    [api]
  )

  useEffect(() => {
    if (!active || historyRequested.current) return
    historyRequested.current = true
    void loadImageHistory(0, false)
  }, [active, loadImageHistory])

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file || !prompt.trim() || state.actionPending || submitting.current)
      return
    if (file.size > 10 * 1024 * 1024) {
      setFeedback({ kind: 'error', message: 'Ảnh vượt quá giới hạn 10 MiB.' })
      return
    }
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      setFeedback({ kind: 'error', message: 'Chỉ hỗ trợ PNG, JPEG hoặc WEBP.' })
      return
    }
    if (target === 'conversation' && !state.selectedConversationId) {
      setFeedback({
        kind: 'error',
        message: 'Chọn hội thoại trước khi gắn ảnh vào timeline.',
      })
      return
    }

    submitting.current = true
    setImagePending(true)
    setFeedback(null)
    setConversationResponse(null)
    setEditResponse(null)
    try {
      if (target === 'conversation' && state.selectedConversationId) {
        const response = await api.createConversationImage(
          state.selectedConversationId,
          file,
          prompt.trim(),
          mode,
          crypto.randomUUID()
        )
        setConversationResponse(response)
        setFeedback({
          kind: response.status === 'succeeded' ? 'success' : 'error',
          message: `Yêu cầu ảnh · ${response.status}`,
        })
        await state.refreshConversation()
      } else {
        const response = await api.createImageEdit(file, prompt.trim(), mode)
        setEditResponse(response)
        setFeedback({
          kind: 'success',
          message: `Ảnh đã xử lý · ${response.artifact_id}`,
        })
        await loadImageHistory(0, false)
      }
    } catch (cause) {
      setFeedback({ kind: 'error', message: errorMessage(cause) })
    } finally {
      submitting.current = false
      setImagePending(false)
    }
  }

  function loadMoreHistory() {
    if (historyNextOffset === null || historyLoading) return
    void loadImageHistory(historyNextOffset, true)
  }

  const selectedConversationTitle =
    state.conversations.find(
      (conversation) => conversation.id === state.selectedConversationId
    )?.title ?? state.selectedConversationId

  return (
    <div className="image-workspace">
      <form
        className="image-composer"
        onSubmit={submit}
        aria-labelledby="image-form-title"
      >
        <div className="form-heading">
          <div>
            <h1 className="step-kicker">HÌNH ẢNH</h1>
            <h2 id="image-form-title">Yêu cầu chỉnh ảnh</h2>
          </div>
          <span className="form-badge">Chỉ gọi khi gửi</span>
        </div>
        <label htmlFor="image-file">
          Ảnh nguồn <span aria-hidden="true">*</span>
        </label>
        <input
          id="image-file"
          name="image"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          required
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <label htmlFor="image-prompt">Prompt</label>
        <textarea
          id="image-prompt"
          name="prompt"
          value={prompt}
          onChange={(event) => setPrompt(event.target.value)}
          maxLength={20000}
          rows={3}
          required
          placeholder="Mô tả thay đổi cần thực hiện…"
        />
        <fieldset>
          <legend>Mode</legend>
          <label>
            <input
              type="radio"
              name="image-mode"
              value="reference"
              checked={mode === 'reference'}
              onChange={() => setMode('reference')}
            />{' '}
            Reference
          </label>
          <label>
            <input
              type="radio"
              name="image-mode"
              value="edit"
              checked={mode === 'edit'}
              onChange={() => setMode('edit')}
            />{' '}
            Edit
          </label>
        </fieldset>
        <fieldset>
          <legend>Lưu yêu cầu vào</legend>
          <label>
            <input
              type="radio"
              name="image-target"
              value="independent"
              checked={target === 'independent'}
              onChange={() => setTarget('independent')}
            />{' '}
            Lịch sử chỉnh ảnh
          </label>
          <label>
            <input
              type="radio"
              name="image-target"
              value="conversation"
              checked={target === 'conversation'}
              onChange={() => setTarget('conversation')}
              disabled={!state.selectedConversationId}
            />{' '}
            Hội thoại đang chọn
            {selectedConversationTitle ? ` · ${selectedConversationTitle}` : ''}
          </label>
        </fieldset>
        {!state.selectedConversationId && (
          <p className="field-hint">
            Chọn hội thoại ở sidebar để lưu yêu cầu ảnh vào timeline.
          </p>
        )}
        <div className="form-actions">
          <span className="field-hint">PNG, JPEG, WEBP · tối đa 10 MiB</span>
          <button
            type="submit"
            className="primary-button"
            disabled={
              !file ||
              !prompt.trim() ||
              imagePending ||
              state.actionPending
            }
          >
            {imagePending ? 'Đang gửi…' : 'Gửi yêu cầu ảnh'}
          </button>
        </div>
        {feedback && (
          <p
            className={
              feedback.kind === 'error' ? 'error-banner' : 'form-feedback'
            }
            role={feedback.kind === 'error' ? 'alert' : 'status'}
          >
            {feedback.message}
          </p>
        )}
        {conversationResponse && (
          <section
            className="image-response"
            aria-labelledby="conversation-image-result-title"
          >
            <h3 id="conversation-image-result-title">Kết quả từ hội thoại</h3>
            {conversationResponse.error && (
              <p role="alert">{conversationResponse.error}</p>
            )}
            <div className="image-previews">
              {conversationResponse.source_artifact_id && (
                <ArtifactPreview
                  api={api}
                  artifactId={conversationResponse.source_artifact_id}
                  linkLabel={`Mở ảnh nguồn: ${conversationResponse.prompt}`}
                  alt={`Ảnh nguồn: ${conversationResponse.prompt}`}
                />
              )}
              {conversationResponse.result_artifact_id && (
                <ArtifactPreview
                  api={api}
                  artifactId={conversationResponse.result_artifact_id}
                  linkLabel={`Mở ảnh kết quả: ${conversationResponse.prompt}`}
                  alt={`Ảnh kết quả: ${conversationResponse.prompt}`}
                />
              )}
            </div>
          </section>
        )}
        {editResponse && (
          <section className="image-response" aria-label="Ảnh vừa chỉnh">
            <div className="image-previews">
              <ArtifactPreview
                api={api}
                artifactId={editResponse.artifact_id}
                linkLabel={`Mở ảnh kết quả: ${prompt.trim()}`}
                alt={`Ảnh kết quả: ${prompt.trim()}`}
              />
            </div>
          </section>
        )}
      </form>

      <section className="image-history" aria-labelledby="image-history-title">
        <div className="section-heading">
          <div>
            <h2 id="image-history-title">Lịch sử chỉnh ảnh độc lập</h2>
            <p className="field-hint">
              Tách biệt với ảnh gắn trong timeline hội thoại.
            </p>
          </div>
          <span className="history-count">{history.length}</span>
        </div>
        {historyError && (
          <div className="history-error">
            <p role="alert">{historyError}</p>
            <button
              className="quiet-button"
              type="button"
              onClick={() => void loadImageHistory(0, false)}
              disabled={historyLoading}
            >
              Thử tải lại lịch sử
            </button>
          </div>
        )}
        {historyLoading && history.length === 0 ? (
          <p className="loading-copy" role="status">
            Đang tải lịch sử ảnh…
          </p>
        ) : history.length === 0 ? (
          historyError ? null : (
            <p className="empty-card">Chưa có ảnh chỉnh sửa từ API.</p>
          )
        ) : (
          <ul className="image-history-list">
            {history.map((item) => (
              <li key={item.artifact_id}>
                <article className="image-history-item">
                  <div className="image-history-meta">
                    <time dateTime={item.created_at}>
                      {new Date(item.created_at).toLocaleString('vi-VN')}
                    </time>
                    <span>{item.mode}</span>
                  </div>
                  <p>{item.prompt}</p>
                  <div className="image-previews">
                    <ArtifactPreview
                      api={api}
                      artifactId={item.source_artifact_id}
                      linkLabel={`Mở ảnh nguồn: ${item.prompt}`}
                      alt={`Ảnh nguồn: ${item.prompt}`}
                    />
                    <ArtifactPreview
                      api={api}
                      artifactId={item.artifact_id}
                      linkLabel={`Mở ảnh kết quả: ${item.prompt}`}
                      alt={`Ảnh kết quả: ${item.prompt}`}
                    />
                  </div>
                </article>
              </li>
            ))}
          </ul>
        )}
        {historyLoading && history.length > 0 && (
          <p className="loading-copy" role="status">
            Đang tải thêm ảnh…
          </p>
        )}
        {historyNextOffset !== null && (
          <button
            className="quiet-button"
            type="button"
            onClick={loadMoreHistory}
            disabled={historyLoading}
          >
            {historyLoading ? 'Đang tải…' : 'Tải thêm ảnh'}
          </button>
        )}
      </section>
    </div>
  )
}
