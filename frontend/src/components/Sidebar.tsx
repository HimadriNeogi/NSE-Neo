import { useState } from 'react'
import {
  Check,
  ChevronLeft,
  Edit3,
  Plus,
  RefreshCw,
  Search,
  Settings,
  Trash2,
  X,
} from 'lucide-react'
import type { ConversationSummary, LLMProvider, MCPServerStatus, ServerName } from '../types'
import { Button, SelectInput } from './ui'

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
              className="h-7 w-7 object-contain"
            />
            <span className="text-base font-semibold tracking-tight text-neutral-100">NSE Neo</span>
          </div>
          {onCollapse && (
            <button
              type="button"
              onClick={onCollapse}
              className="rounded-md border border-surface-700 bg-surface-900 p-1.5 text-neutral-400 hover:bg-surface-800 hover:text-neutral-100 transition-colors"
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
          )}
        </div>

        <Button type="button" variant="primary" onClick={onNewChat} className="w-full">
          <Plus className="h-3.5 w-3.5" />
          New Chat
        </Button>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-neutral-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search conversations..."
            className="w-full rounded-md border border-surface-700 bg-surface-950 py-1.5 pl-8 pr-3 text-xs text-neutral-100 placeholder-neutral-500 focus:border-accent-500 focus:outline-none transition-colors"
          />
        </div>
      </div>

      {/* Conversation History */}
      <div className="flex-1 overflow-y-auto px-2 py-2 space-y-0.5">
        {conversations.length === 0 ? (
          <div className="px-3 py-6 text-center text-xs text-neutral-500">
            No conversations yet.
          </div>
        ) : (
          conversations.map((conv) => {
            const isActive = conv.id === activeConversationId
            const isEditing = editingId === conv.id
            return (
              <div
                key={conv.id}
                className={`group flex items-center justify-between rounded-md px-2.5 py-1.5 text-xs transition-colors cursor-pointer ${
                  isActive
                    ? 'bg-surface-800 text-neutral-100'
                    : 'text-neutral-400 hover:bg-surface-850 hover:text-neutral-200'
                }`}
                onClick={() => !isEditing && onSelectConversation(conv.id)}
              >
                <div className="min-w-0 flex-1">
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
                      className="w-full rounded bg-surface-950 px-1.5 py-0.5 text-xs text-neutral-100 border border-accent-500 focus:outline-none"
                    />
                  ) : (
                    <span className="block truncate">{conv.title}</span>
                  )}
                </div>

                <div className="flex items-center gap-0.5 ml-1.5 shrink-0">
                  {isEditing ? (
                    <>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          commitRename(conv.id)
                        }}
                        className="p-1 text-accent-400 hover:text-accent-500"
                        aria-label="Save title"
                      >
                        <Check className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          setEditingId(null)
                        }}
                        className="p-1 text-neutral-400 hover:text-neutral-200"
                        aria-label="Cancel rename"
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
                        className="p-1 text-neutral-400 hover:text-neutral-100"
                        title="Rename"
                        aria-label="Rename conversation"
                      >
                        <Edit3 className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          onDeleteConversation(conv.id)
                        }}
                        className="p-1 text-neutral-400 hover:text-rose-400"
                        title="Delete"
                        aria-label="Delete conversation"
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

      {/* MCP Telemetry + Model Selector + Settings */}
      <div className="border-t border-surface-800 p-3 space-y-3 bg-surface-950">
        <div>
          <div className="mb-1.5 text-[11px] font-medium uppercase tracking-wider text-neutral-500">
            MCP Servers
          </div>
          <div className="rounded-md border border-surface-800 bg-surface-900 divide-y divide-surface-800">
            {(['cm-market', 'nse-bhavcopy'] as ServerName[]).map((srvKey) => {
              const srv = mcpServers?.[srvKey]
              const connected = !!srv?.connected
              return (
                <div
                  key={srvKey}
                  className="flex items-center justify-between px-2.5 py-1.5 text-[11px]"
                >
                  <button
                    type="button"
                    onClick={() => onInspectServer(srvKey)}
                    className="flex items-center gap-2 text-left min-w-0 flex-1 hover:text-neutral-100 transition-colors"
                    title="Inspect discovered tools"
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full shrink-0 ${
                        connected ? 'bg-accent-500' : 'bg-rose-500'
                      }`}
                    />
                    <span className="font-mono text-neutral-200 truncate">{srvKey}</span>
                    <span className="ml-auto font-mono text-[10px] text-neutral-500">
                      {connected ? `${srv?.tool_count ?? 0}t` : 'off'}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onReconnectServer(srvKey)}
                    className="ml-2 p-1 text-neutral-500 hover:text-accent-400 transition-colors"
                    title={`Reconnect ${srvKey}`}
                    aria-label={`Reconnect ${srvKey}`}
                  >
                    <RefreshCw className="h-3 w-3" />
                  </button>
                </div>
              )
            })}
          </div>
        </div>

        {/* Active Model Selector (scoped strictly to the active provider) */}
        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <label className="block text-[11px] font-medium text-neutral-400">
              Model{activeProvider ? ` (${activeProvider.name})` : ''}
            </label>
            <button
              type="button"
              onClick={onRefreshProviders}
              className="p-0.5 text-neutral-500 hover:text-accent-400 transition-colors"
              title="Refresh models"
              aria-label="Refresh available models"
            >
              <RefreshCw className="h-3 w-3" />
            </button>
          </div>
          <SelectInput
            value={activeProvider ? `${activeProvider.id}::${activeProvider.model}` : ''}
            onChange={(e) => {
              const [pid, ...rest] = e.target.value.split('::')
              const model = rest.join('::')
              if (pid && model) onSwitchProvider(pid, model)
            }}
            className="py-1.5 px-2.5"
          >
            {activeProvider &&
              Array.from(
                new Set([activeProvider.model, ...(activeProvider.suggested_models || [])])
              )
                .filter(Boolean)
                .map((m) => (
                  <option key={`${activeProvider.id}::${m}`} value={`${activeProvider.id}::${m}`}>
                    {m}
                  </option>
                ))}
          </SelectInput>
        </div>

        <Button type="button" variant="secondary" onClick={onOpenSettings} className="w-full py-1.5">
          <Settings className="h-3.5 w-3.5 text-neutral-400" />
          LLM & API Settings
        </Button>
      </div>
    </aside>
  )
}
