import { useEffect, useRef, useState } from 'react'
import type { StudioApi } from '../../api/client'
import { ConversationWorkspace } from './ConversationWorkspace'
import { ImageComposer } from './ImageComposer'
import { PipelineWorkspace } from './PipelineWorkspace'
import { Sidebar, type StudioTab } from './Sidebar'
import { useStudio } from './useStudio'

interface StudioPageProps {
  api: StudioApi
}
const workbenchTabs: Array<{ id: StudioTab; label: string }> = [
  { id: 'conversation', label: 'Hội thoại' },
  { id: 'pipeline', label: 'Pipeline' },
  { id: 'images', label: 'Hình ảnh' },
]

export function StudioPage({ api }: StudioPageProps) {
  const state = useStudio(api)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [activeTab, setActiveTab] = useState<StudioTab>('conversation')
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([])
  const menuButtonRef = useRef<HTMLButtonElement>(null)

  function closeSidebar() {
    setSidebarOpen(false)
    if (sidebarOpen) menuButtonRef.current?.focus()
  }

  useEffect(() => {
    if (!sidebarOpen) return

    function handleEscape(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      setSidebarOpen(false)
      menuButtonRef.current?.focus()
    }

    window.addEventListener('keydown', handleEscape)
    return () => window.removeEventListener('keydown', handleEscape)
  }, [sidebarOpen])
  function handleTabKeyDown(
    event: React.KeyboardEvent<HTMLButtonElement>,
    index: number
  ) {
    let nextIndex: number | null = null
    if (event.key === 'ArrowRight')
      nextIndex = (index + 1) % workbenchTabs.length
    else if (event.key === 'ArrowLeft')
      nextIndex = (index + workbenchTabs.length - 1) % workbenchTabs.length
    else if (event.key === 'Home') nextIndex = 0
    else if (event.key === 'End') nextIndex = workbenchTabs.length - 1

    if (nextIndex === null) return
    event.preventDefault()
    setActiveTab(workbenchTabs[nextIndex].id)
    tabRefs.current[nextIndex]?.focus()
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <button
          ref={menuButtonRef}
          className="mobile-menu"
          type="button"
          aria-expanded={sidebarOpen}
          aria-controls="studio-sidebar"
          onClick={() => setSidebarOpen((open) => !open)}
        >
          Menu
        </button>
      </header>
      <div className="workspace">
        <div
          id="studio-sidebar"
          className={`sidebar-shell ${sidebarOpen ? 'is-open' : ''}`}
        >
          <Sidebar
            conversations={state.conversations}
            selectedConversationId={state.selectedConversationId}
            runs={state.runs}
            activeTab={activeTab}
            health={state.health}
            llmHealth={state.llmHealth}
            llmProbe={state.llmProbe}
            deleteError={state.deleteError}
            syncError={state.syncError}
            lastSyncedAt={state.lastSyncedAt}
            syncing={state.syncing}
            conversationNextOffset={state.conversationNextOffset}
            runNextOffset={state.runNextOffset}
            loadingMoreConversations={state.loadingMoreConversations}
            loadingMoreRuns={state.loadingMoreRuns}
            onSelectTab={(tab) => {
              setActiveTab(tab)
              closeSidebar()
            }}
            onSelectConversation={(id) => {
              state.selectConversation(id)
              setActiveTab('conversation')
              closeSidebar()
            }}
            onCreateConversation={() => {
              void state.createConversation()
              setActiveTab('conversation')
              closeSidebar()
            }}
            onDeleteConversation={(id) => state.deleteConversation(id)}
            onOpenRun={(id) => {
              void state.openRun(id)
              setActiveTab('pipeline')
              closeSidebar()
            }}
            onRefreshHealth={() => void state.refreshHealth()}
            onCheckLlmModels={(models) => void state.checkLlmModels(models)}
            onLoadMoreConversations={() =>
              void state.loadMoreConversations()
            }
            onLoadMoreRuns={() => void state.loadMoreRuns()}
            pending={state.actionPending}
            healthPending={state.healthPending}
            probePending={state.probePending}
          />
        </div>
        {sidebarOpen && (
          <button
            className="scrim"
            type="button"
            aria-label="Đóng điều hướng"
            onClick={closeSidebar}
          />
        )}
        <main className="main-content" id="studio">
          <div className="content-wrap">
            {state.loading ? (
              <div className="loading-card" role="status">
                Đang tải dữ liệu Studio…
              </div>
            ) : (
              <>
                <div
                  className="workbench-tabs"
                  role="tablist"
                  aria-label="Vùng làm việc"
                >
                  {workbenchTabs.map((tab, index) => (
                    <button
                      key={tab.id}
                      ref={(element) => {
                        tabRefs.current[index] = element
                      }}
                      id={`studio-tab-${tab.id}`}
                      type="button"
                      role="tab"
                      aria-selected={activeTab === tab.id}
                      tabIndex={activeTab === tab.id ? 0 : -1}
                      onClick={() => setActiveTab(tab.id)}
                      onKeyDown={(event) => handleTabKeyDown(event, index)}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
                <section
                  className="workbench-panel"
                  id="studio-panel-conversation"
                  role="tabpanel"
                  aria-labelledby="studio-tab-conversation"
                  tabIndex={0}
                  hidden={activeTab !== 'conversation'}
                >
                  <ConversationWorkspace api={api} state={state} />
                </section>
                <section
                  className="workbench-panel"
                  id="studio-panel-pipeline"
                  role="tabpanel"
                  aria-labelledby="studio-tab-pipeline"
                  tabIndex={0}
                  hidden={activeTab !== 'pipeline'}
                >
                  <PipelineWorkspace api={api} state={state} />
                </section>
                <section
                  className="workbench-panel"
                  id="studio-panel-images"
                  role="tabpanel"
                  aria-labelledby="studio-tab-images"
                  tabIndex={0}
                  hidden={activeTab !== 'images'}
                >
                  <ImageComposer
                    api={api}
                    state={state}
                    active={activeTab === 'images'}
                  />
                </section>
              </>
            )}
          </div>
        </main>
      </div>
    </div>
  )
}
