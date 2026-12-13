import { RefreshCw } from 'lucide-react'
import type { MCPServerStatus, ServerName } from '../types'
import { Button, ModalShell } from './ui'

interface Props {
  serverStatus: MCPServerStatus | null
  onClose: () => void
  onReconnect: (server: ServerName) => void
}

export function MCPToolsModal({ serverStatus, onClose, onReconnect }: Props) {
  if (!serverStatus) return null

  return (
    <ModalShell
      title={`MCP Server: ${serverStatus.server}`}
      subtitle={serverStatus.url}
      onClose={onClose}
      maxWidthClass="max-w-3xl"
      headerActions={
        <Button type="button" size="sm" variant="secondary" onClick={() => onReconnect(serverStatus.server)}>
          <RefreshCw className="h-3.5 w-3.5" />
          Reconnect
        </Button>
      }
    >
      <div className="p-5 space-y-4 max-h-[75vh] overflow-y-auto">
        <div className="grid grid-cols-1 sm:grid-cols-3 rounded-md border border-surface-800 bg-surface-950 divide-y sm:divide-y-0 sm:divide-x divide-surface-800 text-xs">
          <div className="p-3">
            <div className="text-neutral-500">Status</div>
            <div className={`mt-1 font-medium ${serverStatus.connected ? 'text-accent-400' : 'text-rose-400'}`}>
              {serverStatus.connected ? 'Connected (Streamable HTTP)' : 'Disconnected'}
            </div>
          </div>
          <div className="p-3">
            <div className="text-neutral-500">Read-Only Tools</div>
            <div className="mt-1 font-mono font-medium text-neutral-100">{serverStatus.tool_count}</div>
          </div>
          <div className="p-3">
            <div className="text-neutral-500">Last Checked</div>
            <div className="mt-1 font-mono text-[11px] text-neutral-300">
              {serverStatus.last_checked ? new Date(serverStatus.last_checked).toLocaleTimeString() : 'N/A'}
            </div>
          </div>
        </div>

        {serverStatus.last_error && (
          <div className="rounded-md border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
            {serverStatus.last_error}
          </div>
        )}

        {serverStatus.freshness && (
          <div className="rounded-md border border-surface-800 bg-surface-950 p-3 text-xs">
            <div className="font-medium text-neutral-300 mb-1">Data Freshness</div>
            <pre className="overflow-x-auto text-[11px] text-neutral-400 font-mono">
              {JSON.stringify(serverStatus.freshness, null, 2)}
            </pre>
          </div>
        )}

        <div>
          <div className="mb-2 text-xs font-semibold text-neutral-300">Discovered Tools</div>
          <div className="rounded-md border border-surface-800 bg-surface-950 divide-y divide-surface-800">
            {serverStatus.tools.map((tool) => (
              <div key={tool.name} className="p-3 text-xs">
                <div className="font-mono font-semibold text-accent-400">{tool.name}</div>
                <p className="mt-1 text-neutral-400 whitespace-pre-line line-clamp-3">
                  {tool.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </ModalShell>
  )
}
