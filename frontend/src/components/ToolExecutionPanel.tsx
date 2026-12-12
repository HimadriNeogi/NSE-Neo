import { useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Cpu,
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
    <div className="mb-3 rounded-xl border border-surface-700/80 bg-surface-900/80 text-xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between px-3 py-2 text-left transition hover:bg-surface-800/60 rounded-xl"
      >
        <div className="flex items-center gap-2 flex-wrap">
          <Cpu className="h-3.5 w-3.5 text-emerald-400" />
          <span className="font-medium text-slate-200">
            MCP Tool Execution ({tools.length})
          </span>
          {routing && routing.selected_servers.length > 0 && (
            <div className="flex items-center gap-1">
              {routing.selected_servers.map((srv) => (
                <span
                  key={srv}
                  className={`rounded-md px-1.5 py-0.5 text-[10px] font-medium ${
                    srv === 'cm-market'
                      ? 'bg-sky-500/15 text-sky-300 border border-sky-500/30'
                      : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                  }`}
                >
                  {srv}
                </span>
              ))}
            </div>
          )}
          {runningCount > 0 && (
            <span className="inline-flex items-center gap-1 text-emerald-400">
              <Loader2 className="h-3 w-3 animate-spin" />
              Running...
            </span>
          )}
          {errorCount > 0 && (
            <span className="inline-flex items-center gap-1 text-rose-400">
              <AlertTriangle className="h-3 w-3" />
              {errorCount} issue{errorCount > 1 ? 's' : ''}
            </span>
          )}
        </div>
        {expanded ? (
          <ChevronDown className="h-4 w-4 text-slate-400" />
        ) : (
          <ChevronRight className="h-4 w-4 text-slate-400" />
        )}
      </button>

      {expanded && (
        <div className="border-t border-surface-700/70 px-3 py-2.5 space-y-2">
          {routing && (
            <div className="rounded-lg bg-surface-950/70 px-2.5 py-1.5 text-[11px] text-slate-400 border border-surface-800">
              <span className="font-semibold text-slate-300">Router ({routing.route_mode}):</span>{' '}
              {routing.reason}
            </div>
          )}

          {tools.map((tool) => {
            const isItemOpen = !!openToolIds[tool.id]
            return (
              <div
                key={tool.id}
                className="rounded-lg border border-surface-700/70 bg-surface-950/70 overflow-hidden"
              >
                <button
                  type="button"
                  onClick={() => toggleItem(tool.id)}
                  className="flex w-full items-center justify-between gap-2 px-2.5 py-2 text-left hover:bg-surface-800/40"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    {tool.status === 'running' && (
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-emerald-400" />
                    )}
                    {tool.status === 'success' && (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                    )}
                    {tool.status === 'error' && (
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
                    )}
                    {tool.status === 'blocked' && (
                      <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                    )}
                    <span
                      className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium ${
                        tool.server === 'cm-market'
                          ? 'bg-sky-500/15 text-sky-300'
                          : 'bg-amber-500/15 text-amber-300'
                      }`}
                    >
                      {tool.server}
                    </span>
                    <span className="font-mono font-medium text-slate-200 truncate">
                      {tool.tool_name}
                    </span>
                    <span className="text-slate-400 truncate hidden sm:inline">
                      — {tool.summary}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0 text-[10px] text-slate-500">
                    {tool.duration_ms != null && <span>{tool.duration_ms} ms</span>}
                    {isItemOpen ? (
                      <ChevronDown className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5" />
                    )}
                  </div>
                </button>

                {isItemOpen && (
                  <div className="border-t border-surface-800 px-2.5 py-2 space-y-2 text-[11px]">
                    <div>
                      <div className="text-slate-400 font-medium mb-1">Input Parameters</div>
                      <pre className="rounded bg-surface-900 p-2 overflow-x-auto text-slate-200 font-mono">
                        {JSON.stringify(tool.arguments, null, 2)}
                      </pre>
                    </div>
                    <div>
                      <div className="text-slate-400 font-medium mb-1">Summary</div>
                      <p className="text-slate-200">{tool.summary}</p>
                    </div>
                    {tool.error && (
                      <div className="rounded border border-rose-500/40 bg-rose-500/10 p-2 text-rose-300">
                        {tool.error}
                      </div>
                    )}
                    {tool.raw_preview != null && (
                      <div>
                        <div className="text-slate-400 font-medium mb-1">Response Preview</div>
                        <pre className="max-h-48 overflow-auto rounded bg-surface-900 p-2 text-slate-300 font-mono">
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
