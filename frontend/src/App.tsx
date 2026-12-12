import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowUp,
  ChevronRight,
  Menu,
  Sparkles,
  Square,
} from 'lucide-react'
import { ChatMessage } from './components/ChatMessage'
import { MCPToolsModal } from './components/MCPToolsModal'
import { SettingsModal } from './components/SettingsModal'
import { Sidebar } from './components/Sidebar'
import {
  deleteConversation,
  fetchHealth,
  fetchProviders,
  getConversation,
  listConversations,
  reconnectMCPServer,
  regenerateChat,
  renameConversation,
  saveProvider,
  streamChat,
  switchProvider,
  testProvider,
} from './services/api'
import type {
  ConversationSummary,
  LLMProvider,
  LLMProviderPreset,
  LLMProviderUpsertPayload,
  MCPServerStatus,
  MessageRecord,
  RoutingInfo,
  ServerName,
  ToolExecutionRecord,
} from './types'

const STARTER_PROMPTS = [
  {
    badge: 'cm-market',
    title: 'Live Quote & Day Performance',
    prompt: 'What is the current price of TCS and how is it performing today?',
  },
  {
    badge: 'cm-market',
    title: 'Today’s Top Movers',
    prompt: "Show today's top 10 gainers and top 10 losers on NSE.",
  },
  {
    badge: 'nse-bhavcopy',
    title: '5-Year Stock Comparison',
    prompt: 'Compare Infosys (INFY) and Wipro (WIPRO) performance over the last 2 years.',
  },
  {
    badge: 'nse-bhavcopy',
    title: 'Market Breadth & Mood',
    prompt: 'Analyze the latest NSE market breadth and volume leaders.',
  },
  {
    badge: 'Both Servers',
    title: 'Mixed Live + Historical Analysis',
    prompt: "Compare today's RELIANCE price against its 52-week high/low and recent historical volume trend.",
  },
  {
    badge: 'nse-bhavcopy',
    title: 'Historical Closing Price',
    prompt: "What was Reliance's closing price on 12 December 2024?",
  },
]

export function App() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null)
  const [messages, setMessages] = useState<MessageRecord[]>([])
  const [searchQuery, setSearchQuery] = useState('')

  const [providers, setProviders] = useState<LLMProvider[]>([])
  const [presets, setPresets] = useState<LLMProviderPreset[]>([])
  const [mcpServers, setMcpServers] = useState<Record<ServerName, MCPServerStatus> | null>(null)

  const [input, setInput] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const [activeRouting, setActiveRouting] = useState<RoutingInfo | null>(null)
  const [errorBanner, setErrorBanner] = useState<string | null>(null)

  const [settingsOpen, setSettingsOpen] = useState(false)
  const [inspectServer, setInspectServer] = useState<ServerName | null>(null)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)

  const abortRef = useRef<AbortController | null>(null)
  const messagesEndRef = useRef<HTMLDivElement | null>(null)

  const activeProvider = useMemo(
    () => providers.find((p) => p.is_active) || providers[0] || null,
    [providers]
  )

  const refreshConversations = useCallback(async (search?: string) => {
    try {
      const res = await listConversations(search)
      setConversations(res.conversations)
    } catch {
      // ignore initial load error
    }
  }, [])

  const refreshProviders = useCallback(async () => {
    try {
      const res = await fetchProviders()
      setProviders(res.providers)
      setPresets(res.presets)
    } catch {
      // ignore
    }
  }, [])

  const refreshHealth = useCallback(async () => {
    try {
      const res = await fetchHealth()
      setMcpServers(res.servers)
    } catch {
      // ignore
    }
  }, [])

  useEffect(() => {
    refreshConversations()
    refreshProviders()
    refreshHealth()
  }, [refreshConversations, refreshProviders, refreshHealth])

  useEffect(() => {
    const timer = setTimeout(() => {
      refreshConversations(searchQuery)
    }, 180)
    return () => clearTimeout(timer)
  }, [searchQuery, refreshConversations])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, statusMessage])

  const handleSelectConversation = async (id: string) => {
    setErrorBanner(null)
    setActiveRouting(null)
    try {
      const res = await getConversation(id)
      setActiveConversationId(res.conversation.id)
      setMessages(res.conversation.messages)
      setMobileSidebarOpen(false)
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : 'Failed to load conversation.')
    }
  }

  const handleNewChat = () => {
    if (isStreaming) {
      abortRef.current?.abort()
      setIsStreaming(false)
    }
    setActiveConversationId(null)
    setMessages([])
    setActiveRouting(null)
    setStatusMessage(null)
    setErrorBanner(null)
    setMobileSidebarOpen(false)
  }

  const handleRenameConversation = async (id: string, title: string) => {
    try {
      await renameConversation(id, title)
      refreshConversations(searchQuery)
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : 'Rename failed.')
    }
  }

  const handleDeleteConversation = async (id: string) => {
    try {
      await deleteConversation(id)
      if (activeConversationId === id) {
        setActiveConversationId(null)
        setMessages([])
      }
      refreshConversations(searchQuery)
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : 'Delete failed.')
    }
  }

  const handleSwitchProvider = async (providerId: string, model: string) => {
    try {
      await switchProvider(providerId, model)
      await refreshProviders()
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : 'Failed to switch model.')
    }
  }

  const handleSaveProvider = async (payload: LLMProviderUpsertPayload) => {
    await saveProvider(payload)
    await refreshProviders()
  }

  const handleReconnectServer = async (server: ServerName) => {
    try {
      const res = await reconnectMCPServer(server)
      setMcpServers((prev) => (prev ? { ...prev, [server]: res.server } : prev))
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : `Failed to reconnect ${server}`)
    }
  }

  const runStreamingTurn = async (mode: 'send' | 'regenerate', userText?: string) => {
    if (isStreaming) return
    setErrorBanner(null)
    setActiveRouting(null)
    setStatusMessage('Initializing agent...')
    setIsStreaming(true)

    const controller = new AbortController()
    abortRef.current = controller

    const tempAssistantId = `temp-assistant-${Date.now()}`
    let resolvedConvId = activeConversationId

    if (mode === 'send' && userText) {
      const tempUserMsg: MessageRecord = {
        id: `temp-user-${Date.now()}`,
        conversation_id: activeConversationId || 'pending',
        role: 'user',
        content: userText,
        tool_calls: [],
        charts: [],
        metadata: {},
        created_at: new Date().toISOString(),
      }
      const tempAssistantMsg: MessageRecord = {
        id: tempAssistantId,
        conversation_id: activeConversationId || 'pending',
        role: 'assistant',
        content: '',
        tool_calls: [],
        charts: [],
        metadata: {},
        created_at: new Date().toISOString(),
      }
      setMessages((prev) => [...prev, tempUserMsg, tempAssistantMsg])
    } else if (mode === 'regenerate') {
      setMessages((prev) => {
        const trimmed = prev.length > 0 && prev[prev.length - 1].role === 'assistant' ? prev.slice(0, -1) : prev
        return [
          ...trimmed,
          {
            id: tempAssistantId,
            conversation_id: activeConversationId || 'pending',
            role: 'assistant',
            content: '',
            tool_calls: [],
            charts: [],
            metadata: {},
            created_at: new Date().toISOString(),
          },
        ]
      })
    }

    const updateAssistant = (updater: (msg: MessageRecord) => MessageRecord) => {
      setMessages((prev) => prev.map((m) => (m.id === tempAssistantId ? updater(m) : m)))
    }

    const handlers = {
      onConversation: (data: { conversation_id: string; title: string }) => {
        resolvedConvId = data.conversation_id
        setActiveConversationId(data.conversation_id)
      },
      onStatus: (data: { phase: string; message: string }) => {
        setStatusMessage(data.message)
      },
      onRouting: (data: RoutingInfo) => {
        setActiveRouting(data)
      },
      onToolStart: (tool: ToolExecutionRecord) => {
        updateAssistant((m) => ({
          ...m,
          tool_calls: [...m.tool_calls, tool],
        }))
      },
      onToolResult: (tool: ToolExecutionRecord) => {
        updateAssistant((m) => ({
          ...m,
          tool_calls: m.tool_calls.map((t) => (t.id === tool.id ? tool : t)),
        }))
      },
      onCharts: (charts: MessageRecord['charts']) => {
        updateAssistant((m) => ({
          ...m,
          charts,
        }))
      },
      onToken: (token: string) => {
        updateAssistant((m) => ({
          ...m,
          content: m.content + token,
        }))
      },
      onError: (msg: string) => {
        setErrorBanner(msg)
      },
      onDone: async (data: { conversation_id: string }) => {
        resolvedConvId = data.conversation_id
        await refreshConversations(searchQuery)
      },
    }

    try {
      if (mode === 'send' && userText) {
        await streamChat(
          {
            conversation_id: activeConversationId,
            message: userText,
            provider_id: activeProvider?.id,
            model: activeProvider?.model,
          },
          handlers,
          controller.signal
        )
      } else if (mode === 'regenerate' && activeConversationId) {
        await regenerateChat(
          {
            conversation_id: activeConversationId,
            provider_id: activeProvider?.id,
            model: activeProvider?.model,
          },
          handlers,
          controller.signal
        )
      }

      if (resolvedConvId) {
        try {
          const detail = await getConversation(resolvedConvId)
          setMessages(detail.conversation.messages)
        } catch {
          // keep streamed messages if reload fails
        }
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setStatusMessage('Generation stopped by user.')
      } else {
        setErrorBanner(err instanceof Error ? err.message : 'Streaming failed.')
      }
    } finally {
      setIsStreaming(false)
      setStatusMessage(null)
      abortRef.current = null
    }
  }

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault()
    const trimmed = input.trim()
    if (!trimmed || isStreaming) return
    setInput('')
    runStreamingTurn('send', trimmed)
  }

  const handleStop = () => {
    abortRef.current?.abort()
    setIsStreaming(false)
    setStatusMessage(null)
  }

  const lastAssistantIdx = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === 'assistant') return i
    }
    return -1
  }, [messages])

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-surface-950 text-slate-100">
      {/* Desktop Sidebar */}
      <div
        className={`hidden md:flex h-full overflow-hidden transition-all duration-200 ${
          sidebarCollapsed ? 'w-0' : 'w-72'
        }`}
      >
        <Sidebar
          conversations={conversations}
          activeConversationId={activeConversationId}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          onNewChat={handleNewChat}
          onSelectConversation={handleSelectConversation}
          onRenameConversation={handleRenameConversation}
          onDeleteConversation={handleDeleteConversation}
          activeProvider={activeProvider}
          onSwitchProvider={handleSwitchProvider}
          onRefreshProviders={refreshProviders}
          mcpServers={mcpServers}
          onReconnectServer={handleReconnectServer}
          onInspectServer={(srv) => setInspectServer(srv)}
          onOpenSettings={() => setSettingsOpen(true)}
          onCollapse={() => setSidebarCollapsed(true)}
        />
      </div>

      {/* Mobile Sidebar Drawer */}
      {mobileSidebarOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileSidebarOpen(false)} />
          <div className="relative z-10 h-full">
            <Sidebar
              conversations={conversations}
              activeConversationId={activeConversationId}
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
              onNewChat={handleNewChat}
              onSelectConversation={handleSelectConversation}
              onRenameConversation={handleRenameConversation}
              onDeleteConversation={handleDeleteConversation}
              activeProvider={activeProvider}
              onSwitchProvider={handleSwitchProvider}
              onRefreshProviders={refreshProviders}
              mcpServers={mcpServers}
              onReconnectServer={handleReconnectServer}
              onInspectServer={(srv) => setInspectServer(srv)}
              onOpenSettings={() => setSettingsOpen(true)}
              onCollapse={() => setMobileSidebarOpen(false)}
            />
          </div>
        </div>
      )}

      {/* Main Chat Pane */}
      <main className="relative flex flex-1 flex-col min-w-0 h-full">
        {/* Floating sidebar expand / mobile menu trigger on homepage */}
        {messages.length === 0 && (
          <div className={`absolute left-4 top-3 z-20 ${sidebarCollapsed ? 'flex' : 'flex md:hidden'}`}>
            <button
              type="button"
              onClick={() => setMobileSidebarOpen(true)}
              className="md:hidden rounded-lg border border-surface-800 bg-surface-900 p-1.5 text-slate-400 hover:bg-surface-800 hover:text-slate-100 transition"
              title="Open sidebar"
            >
              <Menu className="h-5 w-5" />
            </button>
            {sidebarCollapsed && (
              <button
                type="button"
                onClick={() => setSidebarCollapsed(false)}
                className="hidden md:inline-flex items-center justify-center rounded-lg border border-surface-800 bg-surface-900 p-1.5 text-slate-400 hover:bg-surface-800 hover:text-slate-100 transition"
                title="Expand sidebar"
                aria-label="Expand sidebar"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            )}
          </div>
        )}

        {/* Top Header (shown during active chat only) */}
        {messages.length > 0 && (
          <header className="flex items-center justify-between border-b border-surface-800 bg-surface-950/90 px-4 py-2.5 backdrop-blur">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                type="button"
                onClick={() => setMobileSidebarOpen(true)}
                className="md:hidden rounded-lg border border-surface-800 bg-surface-900 p-1.5 text-slate-400 hover:bg-surface-800 hover:text-slate-100 transition"
                title="Open sidebar"
              >
                <Menu className="h-5 w-5" />
              </button>
              {sidebarCollapsed && (
                <button
                  type="button"
                  onClick={() => setSidebarCollapsed(false)}
                  className="hidden md:inline-flex items-center justify-center rounded-lg border border-surface-800 bg-surface-900 p-1.5 text-slate-400 hover:bg-surface-800 hover:text-slate-100 transition"
                  title="Expand sidebar"
                  aria-label="Expand sidebar"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              )}
              <img
                src="/nse-neo-icon.png"
                alt="NSE Neo"
                className="h-6 w-6 object-contain"
              />
              <h1 className="text-sm font-semibold text-slate-100 truncate">
                {conversations.find((c) => c.id === activeConversationId)?.title ||
                  'Curious about Indian Stock Market?'}
              </h1>
            </div>
          </header>
        )}

        {/* API Key Warning Banner */}
        {activeProvider && !activeProvider.has_api_key && (
          <div className="flex items-center justify-between gap-3 border-b border-amber-500/30 bg-amber-500/10 px-4 py-2 text-xs text-amber-200">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 text-amber-400" />
              <span>
                No API key configured for <strong>{activeProvider.name}</strong>. Configure a key in Settings or <code className="text-amber-300">backend/.env</code> to ask questions.
              </span>
            </div>
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className="shrink-0 rounded-md bg-amber-500/20 px-2.5 py-1 font-medium text-amber-200 hover:bg-amber-500/30 border border-amber-500/40"
            >
              Configure Key
            </button>
          </div>
        )}

        {/* Error Banner */}
        {errorBanner && (
          <div className="flex items-center justify-between gap-2 border-b border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorBanner}</span>
            </div>
            <button
              type="button"
              onClick={() => setErrorBanner(null)}
              className="text-rose-300 hover:text-white underline"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Messages Area */}
        <div className="flex-1 overflow-y-auto px-4 py-5">
          <div className="mx-auto max-w-4xl space-y-6">
            {messages.length === 0 ? (
              <div className="py-4 space-y-6">
                <div className="text-center space-y-3">
                  <img
                    src="/nse-neo-logo.png"
                    alt="NSE Neo"
                    className="mx-auto h-24 w-auto drop-shadow-[0_4px_20px_rgba(16,185,129,0.18)]"
                  />
                  <p className="mx-auto max-w-xl text-sm text-slate-400">
                    Ask natural-language questions about Indian equities, indices, SME listings, and historical trends. Powered directly by NSE’s official MCP servers: <span className="text-sky-300 font-medium">cm-market</span> and <span className="text-amber-300 font-medium">nse-bhavcopy</span>.
                  </p>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {STARTER_PROMPTS.map((item, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => setInput(item.prompt)}
                      className="flex flex-col items-start justify-between rounded-xl border border-surface-800 bg-surface-900/80 p-3.5 text-left hover:border-emerald-500/50 hover:bg-surface-900 transition"
                    >
                      <div className="w-full flex items-center justify-between mb-1.5">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${item.badge === 'cm-market'
                            ? 'bg-sky-500/15 text-sky-300'
                            : item.badge === 'nse-bhavcopy'
                              ? 'bg-amber-500/15 text-amber-300'
                              : 'bg-emerald-500/15 text-emerald-300'
                            }`}
                        >
                          {item.badge}
                        </span>
                        <Sparkles className="h-3.5 w-3.5 text-slate-500" />
                      </div>
                      <div className="text-xs font-semibold text-slate-200 mb-1">{item.title}</div>
                      <div className="text-xs text-slate-400 line-clamp-2">{item.prompt}</div>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg, idx) => (
                <ChatMessage
                  key={msg.id}
                  message={msg}
                  isLastAssistant={idx === lastAssistantIdx}
                  isStreaming={isStreaming && idx === lastAssistantIdx}
                  activeRouting={idx === lastAssistantIdx ? activeRouting : null}
                  statusMessage={idx === lastAssistantIdx ? statusMessage : null}
                  onRegenerate={() => runStreamingTurn('regenerate')}
                />
              ))
            )}
            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Input Composer */}
        <div className="border-t border-surface-800 bg-surface-950 px-4 py-3">
          <form onSubmit={handleSubmit} className="mx-auto max-w-4xl">
            <div className="flex items-end gap-2 rounded-2xl border border-surface-700 bg-surface-900 p-2 focus-within:border-emerald-500/70 transition">
              <textarea
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    handleSubmit()
                  }
                }}
                placeholder="Ask about any NSE stock, index, top gainers/losers, historical trends, or market breadth..."
                className="max-h-40 min-h-[40px] flex-1 resize-none bg-transparent px-2.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
              />

              {isStreaming ? (
                <button
                  type="button"
                  onClick={handleStop}
                  className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-rose-600 text-white hover:bg-rose-500 transition"
                  title="Stop generation"
                >
                  <Square className="h-4 w-4 fill-current" />
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={!input.trim()}
                  className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-600 text-white hover:bg-emerald-500 disabled:opacity-40 disabled:hover:bg-emerald-600 transition"
                  title="Send message"
                >
                  <ArrowUp className="h-4 w-4" />
                </button>
              )}
            </div>
            <div className="mt-1.5 flex items-center justify-between px-1 text-[11px] text-slate-500">
              <span>
                Use for educational & research purpose only. Expect delay of 1-3 minutes in intraday market data.
              </span>
              <span className="hidden sm:inline">Enter to send · Shift+Enter for newline</span>
            </div>
          </form>
        </div>
      </main>

      <SettingsModal
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        providers={providers}
        presets={presets}
        onSaveProvider={handleSaveProvider}
        onTestProvider={testProvider}
      />

      <MCPToolsModal
        serverStatus={inspectServer && mcpServers ? mcpServers[inspectServer] : null}
        onClose={() => setInspectServer(null)}
        onReconnect={handleReconnectServer}
      />
    </div>
  )
}

export default App
