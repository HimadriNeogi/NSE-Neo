import { RefreshCw, Server, Wrench, X } from 'lucide-react'
import type { MCPServerStatus, ServerName } from '../types'

interface Props {
  serverStatus: MCPServerStatus | null
  onClose: () => void
  onReconnect: (server: ServerName) => void
}

export function MCPToolsModal({ serverStatus, onClose, onReconnect }: Props) {
  if (!serverStatus) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-3xl rounded-2xl border border-surface-700 bg-surface-900 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between border-b border-surface-800 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Server className="h-5 w-5 text-emerald-400" />
            <div>
              <h2 className="text-base font-semibold text-slate-100">
                MCP Server: {serverStatus.server}
              </h2>
              <p className="text-xs text-slate-400">{serverStatus.url}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onReconnect(serverStatus.server)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-surface-700 bg-surface-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-surface-700"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Reconnect
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-surface-800 hover:text-slate-100"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="p-5 space-y-4 max-h-[75vh] overflow-y-auto">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs">
            <div className="rounded-lg border border-surface-800 bg-surface-950 p-3">
              <div className="text-slate-400">Status</div>
              <div className={`mt-1 font-semibold ${serverStatus.connected ? 'text-emerald-400' : 'text-rose-400'}`}>
                {serverStatus.connected ? 'Connected (Streamable HTTP)' : 'Disconnected'}
              </div>
            </div>
            <div className="rounded-lg border border-surface-800 bg-surface-950 p-3">
              <div className="text-slate-400">Discovered Read-Only Tools</div>
              <div className="mt-1 font-semibold text-slate-100">{serverStatus.tool_count}</div>
            </div>
            <div className="rounded-lg border border-surface-800 bg-surface-950 p-3">
              <div className="text-slate-400">Last Checked</div>
              <div className="mt-1 font-mono text-[11px] text-slate-300">
                {serverStatus.last_checked ? new Date(serverStatus.last_checked).toLocaleTimeString() : 'N/A'}
              </div>
            </div>
          </div>

          {serverStatus.last_error && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
              {serverStatus.last_error}
            </div>
          )}

          {serverStatus.freshness && (
            <div className="rounded-lg border border-surface-800 bg-surface-950 p-3 text-xs">
              <div className="font-medium text-slate-300 mb-1">Data Freshness</div>
              <pre className="overflow-x-auto text-[11px] text-slate-400 font-mono">
                {JSON.stringify(serverStatus.freshness, null, 2)}
              </pre>
            </div>
          )}

          <div className="space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-300">
              <Wrench className="h-3.5 w-3.5 text-emerald-400" />
              Discovered Tools
            </div>
            {serverStatus.tools.map((tool) => (
              <div
                key={tool.name}
                className="rounded-lg border border-surface-800 bg-surface-950/70 p-3 text-xs"
              >
                <div className="font-mono font-semibold text-emerald-300">{tool.name}</div>
                <p className="mt-1 text-slate-400 whitespace-pre-line line-clamp-3">
                  {tool.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
