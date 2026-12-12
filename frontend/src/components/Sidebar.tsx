import { useState } from 'react'
import {
  Check,
  ChevronLeft,
  Database,
  Edit3,
  MessageSquare,
  Plus,
  RefreshCw,
  Search,
  Settings,
  Trash2,
  X,
} from 'lucide-react'
import type { ConversationSummary, LLMProvider, MCPServerStatus, ServerName } from '../types'

interface Props {
  conversations: ConversationSummary[]
  activeConversationId: string | null
  searchQuery: string
  onSearchChange: (q: string) => void
  onNewChat: () => void
  onSelectConversation: (id: string) => void
  onRenameConversation: (id: string, title: string) => void
  onDeleteConversation: (id: string) => void
  activeProvider: LLMProvider | null
  onSwitchProvider: (providerId: string, model: string) => void
  onRefreshProviders: () => void
  mcpServers: Record<ServerName, MCPServerStatus> | null
  onReconnectServer: (server: ServerName) => void
  onInspectServer: (server: ServerName) => void
  onOpenSettings: () => void
  onCollapse?: () => void
}

export function Sidebar({
  conversations,
  activeConversationId,
  searchQuery,
  onSearchChange,
  onNewChat,
  onSelectConversation,
  onRenameConversation,
  onDeleteConversation,
  activeProvider,
  onSwitchProvider,
  onRefreshProviders,
  mcpServers,
  onReconnectServer,
  onInspectServer,
  onOpenSettings,
  onCollapse,
}: Props) {
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editingTitle, setEditingTitle] = useState('')

  const startRename = (conv: ConversationSummary) => {
    setEditingId(conv.id)
    setEditingTitle(conv.title)
  }

  const commitRename = (id: string) => {
    if (editingTitle.trim()) {
      onRenameConversation(id, editingTitle.trim())
    }
    setEditingId(null)
  }

  return (
    <aside className="flex h-full w-72 shrink-0 flex-col border-r border-surface-800 bg-surface-900">
      {/* Brand + New Chat */}
      <div className="p-3.5 border-b border-surface-800 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <img
              src="/nse-neo-icon.png"
              alt="NSE Neo"
              className="h-8 w-8 object-contain"
            />
            <div className="text-base font-semibold text-slate-100 leading-tight">NSE Neo</div>
          </div>
          {onCollapse && (
            <button
              type="button"
              onClick={onCollapse}
              className="rounded-lg border border-surface-800 bg-surface-900 p-1.5 text-slate-400 hover:bg-surface-800 hover:text-slate-100 transition"
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
          )}
        </div>

        <button
          type="button"
          onClick={onNewChat}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition shadow-sm"
        >
          <Plus className="h-4 w-4" />
          New Research Chat
        </button>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search conversations..."
            className="w-full rounded-lg border border-surface-700 bg-surface-950 py-1.5 pl-8 pr-3 text-xs text-slate-200 placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
          />
        </div>
      </div>

      {/* Conversation History */}
      <div className="flex-1 overflow-y-auto px-2 py-2 space-y-1">
        {conversations.length === 0 ? (
          <div className="px-3 py-6 text-center text-xs text-slate-500">
            No conversations yet. Ask about any NSE stock or index to begin.
          </div>
        ) : (
          conversations.map((conv) => {
            const isActive = conv.id === activeConversationId
            const isEditing = editingId === conv.id
            return (
              <div
                key={conv.id}
                className={`group flex items-center justify-between rounded-lg px-2.5 py-2 text-xs transition cursor-pointer ${
                  isActive
                    ? 'bg-surface-800 text-slate-100 border border-surface-700'
                    : 'text-slate-400 hover:bg-surface-850 hover:text-slate-200'
                }`}
                onClick={() => !isEditing && onSelectConversation(conv.id)}
              >
                <div className="flex items-center gap-2 min-w-0 flex-1">
                  <MessageSquare className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                  {isEditing ? (
                    <input
                      autoFocus
                      value={editingTitle}
                      onChange={(e) => setEditingTitle(e.target.value)}
                      onClick={(e) => e.stopPropagation()}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') commitRename(conv.id)
                        if (e.key === 'Escape') setEditingId(null)
                      }}
                      className="w-full rounded bg-surface-950 px-1.5 py-0.5 text-xs text-slate-100 border border-emerald-500 focus:outline-none"
                    />
                  ) : (
                    <span className="truncate">{conv.title}</span>
                  )}
                </div>

                <div className="flex items-center gap-1 ml-1 shrink-0">
                  {isEditing ? (
                    <>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          commitRename(conv.id)
                        }}
                        className="p-1 text-emerald-400 hover:text-emerald-300"
                      >
                        <Check className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          setEditingId(null)
                        }}
                        className="p-1 text-slate-400 hover:text-slate-200"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </>
                  ) : (
                    <div className="hidden group-hover:flex items-center gap-0.5">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          startRename(conv)
                        }}
                        className="p-1 text-slate-400 hover:text-slate-200"
                        title="Rename"
                      >
                        <Edit3 className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          onDeleteConversation(conv.id)
                        }}
                        className="p-1 text-slate-400 hover:text-rose-400"
                        title="Delete"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )
          })
        )}
      </div>

      {/* MCP Status + Model Selector + Settings */}
      <div className="border-t border-surface-800 p-3 space-y-3 bg-surface-950/60">
        {/* MCP Servers */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between text-[11px] font-medium text-slate-400">
            <span className="flex items-center gap-1">
              <Database className="h-3 w-3 text-emerald-400" />
              NSE MCP Servers
            </span>
          </div>

          {(['cm-market', 'nse-bhavcopy'] as ServerName[]).map((srvKey) => {
            const srv = mcpServers?.[srvKey]
            const connected = !!srv?.connected
            return (
              <div
                key={srvKey}
                className="flex items-center justify-between rounded-lg border border-surface-800 bg-surface-900 px-2.5 py-1.5 text-[11px]"
              >
                <button
                  type="button"
                  onClick={() => onInspectServer(srvKey)}
                  className="flex items-center gap-2 text-left min-w-0 flex-1 hover:opacity-85"
                  title="Inspect discovered MCP tools"
                >
                  <span
                    className={`h-2 w-2 rounded-full shrink-0 ${
                      connected ? 'bg-emerald-400' : 'bg-rose-500'
                    }`}
                  />
                  <div className="min-w-0">
                    <div className="font-medium text-slate-200 truncate">{srvKey}</div>
                    <div className="text-[10px] text-slate-500 truncate">
                      {connected ? `${srv?.tool_count ?? 0} tools ready` : 'Disconnected'}
                    </div>
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => onReconnectServer(srvKey)}
                  className="p-1 text-slate-400 hover:text-emerald-400 transition"
                  title={`Reconnect ${srvKey}`}
                >
                  <RefreshCw className="h-3 w-3" />
                </button>
              </div>
            )
          })}
        </div>

        {/* Active Model Selector (scoped strictly to the active provider) */}
        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <label className="block text-[11px] font-medium text-slate-400">
              Active LLM Model
              {activeProvider && (
                <span className="ml-1.5 text-[10px] text-emerald-400">({activeProvider.name})</span>
              )}
            </label>
            <button
              type="button"
              onClick={onRefreshProviders}
              className="p-0.5 text-slate-400 hover:text-emerald-400 transition"
              title="Refresh available models from active provider"
            >
              <RefreshCw className="h-3 w-3" />
            </button>
          </div>
          <select
            value={activeProvider ? `${activeProvider.id}::${activeProvider.model}` : ''}
            onChange={(e) => {
              const [pid, ...rest] = e.target.value.split('::')
              const model = rest.join('::')
              if (pid && model) onSwitchProvider(pid, model)
            }}
            className="w-full rounded-lg border border-surface-700 bg-surface-900 px-2.5 py-1.5 text-xs text-slate-200 focus:border-emerald-500 focus:outline-none"
          >
            {activeProvider &&
              Array.from(
                new Set([activeProvider.model, ...(activeProvider.suggested_models || [])])
              )
                .filter(Boolean)
                .map((m) => (
                  <option key={`${activeProvider.id}::${m}`} value={`${activeProvider.id}::${m}`}>
                    {activeProvider.name} — {m}
                  </option>
                ))}
          </select>
        </div>

        <button
          type="button"
          onClick={onOpenSettings}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-surface-700 bg-surface-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-surface-800 transition"
        >
          <Settings className="h-3.5 w-3.5 text-slate-400" />
          LLM & API Settings
        </button>
      </div>
    </aside>
  )
}
