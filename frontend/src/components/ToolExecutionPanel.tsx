import { useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Loader2,
  ShieldAlert,
} from 'lucide-react'
import type { RoutingInfo, ToolExecutionRecord } from '../types'

interface Props {
  tools: ToolExecutionRecord[]
  routing?: RoutingInfo | null
  defaultOpen?: boolean
}

export function ToolExecutionPanel({ tools, routing, defaultOpen = false }: Props) {
  const [expanded, setExpanded] = useState(defaultOpen)
  const [openToolIds, setOpenToolIds] = useState<Record<string, boolean>>({})

  if (tools.length === 0 && !routing) return null

  const toggleItem = (id: string) => {
    setOpenToolIds((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const runningCount = tools.filter((t) => t.status === 'running').length
  const errorCount = tools.filter((t) => t.status === 'error' || t.status === 'blocked').length

  return (
    <div className="mb-3 rounded-md border border-surface-700 bg-surface-900 text-xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between px-3 py-2 text-left transition-colors hover:bg-surface-850"
      >
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-medium text-neutral-200">
            MCP Calls ({tools.length})
          </span>
          {routing && routing.selected_servers.length > 0 && (
            <span className="font-mono text-[11px] text-neutral-400">
              [{routing.selected_servers.join(', ')}]
            </span>
          )}
          {runningCount > 0 && (
            <span className="inline-flex items-center gap-1 text-accent-400">
              <Loader2 className="h-3 w-3 animate-spin" />
              Running
            </span>
          )}
          {errorCount > 0 && (
            <span className="inline-flex items-center gap-1 text-rose-400">
              <AlertTriangle className="h-3 w-3" />
              {errorCount} failed
            </span>
          )}
        </div>
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-neutral-400" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 text-neutral-400" />
        )}
      </button>

      {expanded && (
        <div className="border-t border-surface-800 divide-y divide-surface-800">
          {routing && (
            <div className="bg-surface-950 px-3 py-2 text-[11px] text-neutral-400">
              <span className="font-mono text-neutral-200">{routing.route_mode}</span>: {routing.reason}
            </div>
          )}

          {tools.map((tool) => {
            const isItemOpen = !!openToolIds[tool.id]
            return (
              <div key={tool.id} className="bg-surface-900">
                <button
                  type="button"
                  onClick={() => toggleItem(tool.id)}
                  className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left hover:bg-surface-850 transition-colors"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    {tool.status === 'running' && (
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-accent-400" />
                    )}
                    {tool.status === 'success' && (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-accent-500" />
                    )}
                    {tool.status === 'error' && (
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
                    )}
                    {tool.status === 'blocked' && (
                      <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                    )}
                    <span className="shrink-0 font-mono text-[10px] text-neutral-400 bg-surface-850 border border-surface-700 rounded px-1.5 py-0.5">
                      {tool.server}
                    </span>
                    <span className="font-mono font-medium text-neutral-100 truncate">
                      {tool.tool_name}
                    </span>
                    <span className="text-neutral-400 truncate hidden sm:inline">
                      {tool.summary}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0 font-mono text-[10px] text-neutral-500">
                    {tool.duration_ms != null && <span>{tool.duration_ms}ms</span>}
                    {isItemOpen ? (
                      <ChevronDown className="h-3.5 w-3.5 text-neutral-400" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5 text-neutral-400" />
                    )}
                  </div>
                </button>

                {isItemOpen && (
                  <div className="border-t border-surface-800 bg-surface-950 px-3 py-2.5 space-y-2 text-[11px]">
                    <div>
                      <div className="text-neutral-400 font-medium mb-1">Parameters</div>
                      <pre className="rounded bg-surface-900 border border-surface-800 p-2 overflow-x-auto text-neutral-200 font-mono">
                        {JSON.stringify(tool.arguments, null, 2)}
                      </pre>
                    </div>
                    <div className="text-neutral-300">{tool.summary}</div>
                    {tool.error && (
                      <div className="rounded border border-rose-500/40 bg-rose-500/10 p-2 text-rose-300">
                        {tool.error}
                      </div>
                    )}
                    {tool.raw_preview != null && (
                      <div>
                        <div className="text-neutral-400 font-medium mb-1">Response</div>
                        <pre className="max-h-48 overflow-auto rounded bg-surface-900 border border-surface-800 p-2 text-neutral-300 font-mono">
                          {typeof tool.raw_preview === 'string'
                            ? tool.raw_preview
                            : JSON.stringify(tool.raw_preview, null, 2)}
                        </pre>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
