import { useState } from 'react'
import type { StudioApi } from '../../api/client'
import type { ImageRequestSummary, Message } from '../../api/types'
import type { StudioState } from './useStudio'

interface ConversationWorkspaceProps {
  api: StudioApi
  state: StudioState
}


function messageLabel(message: Message): string {
  return message.role === 'assistant' ? 'Assistant' : 'Bạn'
}

export function ConversationWorkspace({ api, state }: ConversationWorkspaceProps) {
  const [message, setMessage] = useState('')

  async function handleMessageSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const content = message.trim()
    if (!content || state.actionPending) return
    const sent = await state.sendMessage(content)
    if (sent) setMessage('')
  }


  return (
    <section
      className="conversation-workspace"
      aria-labelledby="conversation-title"
    >
      {state.selectedConversationId ? (
        <>
          <div className="workspace-heading">
            <div>
              <p className="eyebrow">HỘI THOẠI</p>
              <h1 id="conversation-title">
                {state.conversations.find(
                  (item) => item.id === state.selectedConversationId
                )?.title ?? 'Studio'}
              </h1>
              <p className="page-intro">
                Trao đổi với assistant; cấu hình và khởi chạy run ở Pipeline.
              </p>
            </div>
          </div>
          {state.conversationLoading ? (
            <p className="loading-copy">Đang tải hội thoại…</p>
          ) : state.messages.length === 0 ? (
            <div className="empty-card">
              <strong>Chưa có tin nhắn</strong>
              <span>Gửi một brief hoặc câu hỏi để bắt đầu.</span>
            </div>
          ) : (
            <div className="message-list" aria-live="polite">
              {state.messages.map((item) => (
                <article
                  className={`message-card message-${item.role}`}
                  key={item.id}
                >
                  <span className="message-role">{messageLabel(item)}</span>
                  <p>{item.content}</p>
                  {item.status !== 'complete' && <small>{item.status}</small>}
                </article>
              ))}
            </div>
          )}
          {state.events.length > 0 && (
            <section className="event-feed" aria-labelledby="event-feed-title">
              <div className="section-heading">
                <h2 id="event-feed-title">Timeline</h2>
                <span className="history-count">{state.events.length}</span>
              </div>
              <ul>
                {state.events.map((event) => {
                  const image =
                    event.kind === 'image'
                      ? (event.data as ImageRequestSummary)
                      : null
                  return (
                    <li key={event.id}>
                      <div className="timeline-event-heading">
                        <span>
                          {event.kind === 'chat'
                            ? 'Tin nhắn'
                            : event.kind === 'run'
                              ? 'Run'
                              : 'Hình ảnh'}
                        </span>
                        <small>
                          {new Date(event.created_at).toLocaleString('vi-VN')}
                        </small>
                      </div>
                      {image && (
                        <div className="event-image-details">
                          <strong>{image.status}</strong>
                          <p>{image.prompt}</p>
                          {image.error && (
                            <small className="error-copy">{image.error}</small>
                          )}
                          <div className="image-previews">
                            {image.source_artifact_id && (
                              <a
                                className="artifact-preview"
                                href={api.getArtifactUrl(
                                  image.source_artifact_id,
                                  'image-edit'
                                )}
                                aria-label={`Mở ảnh nguồn: ${image.prompt}`}
                                target="_blank"
                                rel="noopener noreferrer"
                              >
                                <img
                                  src={api.getArtifactUrl(
                                    image.source_artifact_id,
                                    'image-edit'
                                  )}
                                  alt={`Ảnh nguồn: ${image.prompt}`}
                                  loading="lazy"
                                />
                              </a>
                            )}
                            {image.result_artifact_id && (
                              <a
                                className="artifact-preview"
                                href={api.getArtifactUrl(
                                  image.result_artifact_id,
                                  'image-edit'
                                )}
                                aria-label={`Mở ảnh kết quả: ${image.prompt}`}
                                target="_blank"
                                rel="noopener noreferrer"
                              >
                                <img
                                  src={api.getArtifactUrl(
                                    image.result_artifact_id,
                                    'image-edit'
                                  )}
                                  alt={`Ảnh kết quả: ${image.prompt}`}
                                  loading="lazy"
                                />
                              </a>
                            )}
                          </div>
                        </div>
                      )}
                    </li>
                  )
                })}
              </ul>
            </section>
          )}
          <form
            className="chat-form"
            onSubmit={handleMessageSubmit}
            aria-labelledby="chat-form-title"
          >
            <h2 id="chat-form-title">Gửi tin nhắn</h2>
            <label htmlFor="chat-message">Tin nhắn</label>
            <textarea
              id="chat-message"
              name="message"
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Viết câu hỏi hoặc brief…"
              rows={3}
              maxLength={20000}
              required
            />
            <div className="form-actions">
              <span className="field-hint">
                Enter gửi khi bạn bấm nút; nội dung vẫn được giữ trong ô soạn.
              </span>
              <button
                type="submit"
                className="primary-button"
                disabled={state.actionPending || !message.trim()}
              >
                {state.actionPending ? 'Đang gửi…' : 'Gửi tin nhắn'}{' '}
                <span aria-hidden="true">↗</span>
              </button>
            </div>
          </form>
        </>
      ) : (
        <div className="empty-workspace">
          <p className="eyebrow">STUDIO</p>
          <h1>Chọn một hội thoại để bắt đầu</h1>
          <p>Tạo hội thoại mới hoặc chọn một mục trong lịch sử.</p>
        </div>
      )}
      {state.error && (
        <p className="error-banner" role="alert">
          {state.error}
        </p>
      )}
      <p className="workspace-footnote">
        API same-origin · Không gọi health probe model tự động.
      </p>
    </section>
  )
}
