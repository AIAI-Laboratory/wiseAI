import { useEffect, useRef, useState } from 'react'
import type {
  Conversation,
  ConversationRunSummary,
  HealthResponse,
  LlmHealthResponse,
  LlmModel,
  LlmProbeResponse,
} from '../../api/types'

export type StudioTab = 'conversation' | 'pipeline' | 'images'

interface SidebarProps {
  conversations: Conversation[]
  selectedConversationId: string | null
  runs: ConversationRunSummary[]
  activeTab: StudioTab
  health: HealthResponse | null
  llmHealth: LlmHealthResponse | null
  llmProbe: LlmProbeResponse | null
  deleteError: string | null
  syncError: string | null
  lastSyncedAt: string | null
  syncing: boolean
  conversationNextOffset: number | null
  runNextOffset: number | null
  loadingMoreConversations: boolean
  loadingMoreRuns: boolean
  onSelectTab: (tab: StudioTab) => void
  onSelectConversation: (id: string) => void
  onCreateConversation: () => void
  onDeleteConversation: (id: string) => Promise<boolean>
  onOpenRun: (runId: string) => void
  onRefreshHealth: () => void
  onCheckLlmModels: (models: LlmModel[]) => void
  onLoadMoreConversations: () => void
  onLoadMoreRuns: () => void
  pending: boolean
  healthPending: boolean
  probePending: boolean
}

const modelOptions: Array<{ value: LlmModel; label: string }> = [
  { value: 'content-text', label: 'Content text' },
  { value: 'content-image', label: 'Content image' },
]

export function Sidebar({
  conversations,
  selectedConversationId,
  runs,
  activeTab,
  health,
  llmHealth,
  llmProbe,
  syncError,
  deleteError,
  lastSyncedAt,
  syncing,
  conversationNextOffset,
  runNextOffset,
  loadingMoreConversations,
  loadingMoreRuns,
  onSelectTab,
  onSelectConversation,
  onCreateConversation,
  onOpenRun,
  onDeleteConversation,
  onRefreshHealth,
  onCheckLlmModels,
  onLoadMoreConversations,
  onLoadMoreRuns,
  pending,
  healthPending,
  probePending,
}: SidebarProps) {
  const [selectedModels, setSelectedModels] = useState<LlmModel[]>([])
  const [deleteTarget, setDeleteTarget] = useState<Conversation | null>(null)
  const [deletePending, setDeletePending] = useState(false)
  const deleteDialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = deleteDialogRef.current
    if (deleteTarget && dialog && !dialog.open) dialog.showModal()
  }, [deleteTarget])

  function closeDeleteDialog() {
    const dialog = deleteDialogRef.current
    if (dialog?.open) dialog.close()
    setDeleteTarget(null)
  }

  async function handleDeleteSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!deleteTarget || deletePending) return
    setDeletePending(true)
    const deleted = await onDeleteConversation(deleteTarget.id)
    setDeletePending(false)
    if (deleted) closeDeleteDialog()
  }

  function toggleModel(model: LlmModel) {
    setSelectedModels((current) =>
      current.includes(model)
        ? current.filter((item) => item !== model)
        : current.length < 2
          ? [...current, model]
          : current
    )
  }

  return (
    <aside className="sidebar studio-sidebar" aria-label="Lịch sử Studio">
      <button
        className="new-project"
        type="button"
        onClick={onCreateConversation}
        disabled={pending}
      >
        Tạo hội thoại
      </button>
      <nav aria-label="Điều hướng Studio" className="primary-nav">
        <button
          className={`nav-item ${activeTab === 'conversation' ? 'is-active' : ''}`}
          type="button"
          aria-current={activeTab === 'conversation' ? 'page' : undefined}
          onClick={() => onSelectTab('conversation')}
        >
          Studio
        </button>
        <button
          className={`nav-item ${activeTab === 'pipeline' ? 'is-active' : ''}`}
          type="button"
          aria-current={activeTab === 'pipeline' ? 'page' : undefined}
          onClick={() => onSelectTab('pipeline')}
        >
          Lịch sử run
        </button>
      </nav>
      <section className="history" aria-labelledby="conversation-history-title">
        <div className="section-heading">
          <h2 id="conversation-history-title">Hội thoại</h2>
          <span className="history-count">{conversations.length}</span>
        </div>
        {conversations.length === 0 ? (
          <p className="sidebar-empty">Chưa có hội thoại.</p>
        ) : (
          <ul>
            {conversations.map((conversation) => (
              <li key={conversation.id} className="history-row">
                <button
                  className={`history-item ${selectedConversationId === conversation.id ? 'selected' : ''}`}
                  type="button"
                  aria-pressed={selectedConversationId === conversation.id}
                  onClick={() => onSelectConversation(conversation.id)}
                >
                  <span className="history-title">{conversation.title}</span>
                  <span className="history-detail">
                    Cập nhật{' '}
                    {new Date(conversation.updated_at).toLocaleDateString(
                      'vi-VN'
                    )}
                  </span>
                </button>
                <button
                  className="history-delete"
                  type="button"
                  aria-label={`Xóa hội thoại ${conversation.title}`}
                  onClick={() => setDeleteTarget(conversation)}
                >
                  Xóa
                </button>
              </li>
            ))}
          </ul>
        )}
        {conversationNextOffset !== null && (
          <button
            className="quiet-button"
            type="button"
            onClick={onLoadMoreConversations}
            disabled={loadingMoreConversations}
          >
            {loadingMoreConversations ? 'Đang tải…' : 'Tải thêm hội thoại'}
          </button>
        )}
      </section>
      <dialog
        className="delete-dialog"
        ref={deleteDialogRef}
        aria-labelledby="delete-dialog-title"
        onClose={() => setDeleteTarget(null)}
      >
        <form onSubmit={handleDeleteSubmit}>
          <h2 id="delete-dialog-title">Xóa hội thoại vĩnh viễn?</h2>
          <p id="delete-confirm-description">
            “{deleteTarget?.title}” cùng các run, đầu ra, tin nhắn, yêu cầu và
            ảnh liên quan sẽ bị xóa không thể khôi phục.
          </p>
          {deleteError && (
            <p className="error-banner" role="alert">
              {deleteError}
            </p>
          )}
          <div className="dialog-actions">
            <button
              type="button"
              className="quiet-button"
              autoFocus
              onClick={closeDeleteDialog}
              disabled={deletePending}
            >
              Hủy
            </button>
            <button
              type="submit"
              className="delete-confirm-button"
              disabled={deletePending}
              aria-describedby="delete-confirm-description"
            >
              {deletePending ? 'Đang xóa…' : 'Xóa vĩnh viễn'}
            </button>
          </div>
        </form>
      </dialog>
      <section
        className="history run-history"
        id="runs"
        aria-labelledby="run-history-title"
      >
        <div className="section-heading">
          <h2 id="run-history-title">Run gần đây</h2>
          <span className="history-count">{runs.length}</span>
        </div>
        {runs.length === 0 ? (
          <p className="sidebar-empty">Chưa có run.</p>
        ) : (
          <ul>
            {runs.map((run) => (
              <li key={run.run_id}>
                <button
                  className="history-item"
                  type="button"
                  onClick={() => onOpenRun(run.run_id)}
                >
                  <span className="history-title">
                    {run.run_id.slice(0, 10)}
                  </span>
                  {' '}
                  <span className="history-detail">{run.status}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {runNextOffset !== null && (
          <button
            className="quiet-button"
            type="button"
            onClick={onLoadMoreRuns}
            disabled={loadingMoreRuns}
          >
            {loadingMoreRuns ? 'Đang tải…' : 'Tải thêm run'}
          </button>
        )}
      </section>
      <section className="connection-status" aria-labelledby="connection-title">
        <div className="section-heading">
          <h2 id="connection-title">Kết nối</h2>
          <span className={syncing ? 'status-pill status-running' : 'status-pill'}>
            {syncing ? 'Đang đồng bộ' : 'Live'}
          </span>
        </div>
        <dl>
          <div>
            <dt>API</dt>
            <dd>{health?.status ?? 'Chưa kiểm tra'}</dd>
          </div>
          <div>
            <dt>LLM proxy</dt>
            <dd>{llmHealth?.status ?? 'Chưa kiểm tra'}</dd>
          </div>
        </dl>
        <button
          className="quiet-button"
          type="button"
          onClick={onRefreshHealth}
          disabled={healthPending}
        >
          {healthPending ? 'Đang kiểm tra…' : 'Kiểm tra kết nối'}
        </button>
        <details className="provider-probe">
          <summary>Chẩn đoán model</summary>
          <p id="provider-probe-warning">
            Thao tác này gửi request tới model/provider đã cấu hình.
          </p>
          {modelOptions.map((model) => (
            <label key={model.value}>
              <input
                type="checkbox"
                checked={selectedModels.includes(model.value)}
                onChange={() => toggleModel(model.value)}
                disabled={
                  !selectedModels.includes(model.value) &&
                  selectedModels.length >= 2
                }
              />{' '}
              {model.label}
            </label>
          ))}
          <button
            className="quiet-button"
            type="button"
            onClick={() => onCheckLlmModels(selectedModels)}
            disabled={probePending || selectedModels.length === 0}
            aria-describedby="provider-probe-warning"
          >
            {probePending ? 'Đang gửi probe…' : 'Kiểm tra model đã chọn'}
          </button>
          {llmProbe && (
            <div className="probe-results" role="status">
              <p>Proxy · {llmProbe.proxy}</p>
              {Object.entries(llmProbe.models).map(([model, result]) => (
                <p key={model}>
                  {model} · {result?.status ?? 'Chưa có kết quả'}
                  {result?.error ? ` · ${result.error}` : ''}
                </p>
              ))}
            </div>
          )}
        </details>
        {syncError && (
          <p className="sync-banner" role="status">
            Dữ liệu có thể chưa mới nhất: {syncError}
          </p>
        )}
        <p className="sync-time">
          {lastSyncedAt
            ? `Đồng bộ gần nhất ${new Date(lastSyncedAt).toLocaleTimeString('vi-VN')}`
            : 'Đang tải trạng thái…'}
        </p>
      </section>
      <div className="sidebar-bottom">
        <div className="profile-mark" aria-hidden="true">
          N
        </div>
        <div className="profile-copy">
          <strong>Workspace cá nhân</strong>
          <span>API: {health?.status ?? 'đang kiểm tra'}</span>
        </div>
      </div>
    </aside>
  )
}
