import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Check, Copy, Loader2, RefreshCw } from 'lucide-react'
import type { MessageRecord, RoutingInfo } from '../types'
import { FinancialCharts } from './FinancialCharts'
import { ToolExecutionPanel } from './ToolExecutionPanel'

interface Props {
  message: MessageRecord
  isLastAssistant?: boolean
  isStreaming?: boolean
  activeRouting?: RoutingInfo | null
  statusMessage?: string | null
  onRegenerate?: () => void
}

export function ChatMessage({
  message,
  isLastAssistant = false,
  isStreaming = false,
  activeRouting,
  statusMessage,
  onRegenerate,
}: Props) {
  const [copied, setCopied] = useState(false)
  const isUser = message.role === 'user'

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message.content)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      // ignore clipboard permission error
    }
  }

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[82%] rounded-lg border border-surface-700 bg-surface-850 px-4 py-2.5 text-sm text-neutral-100 whitespace-pre-wrap leading-relaxed">
          {message.content}
        </div>
      </div>
    )
  }

  return (
    <div className="flex items-start gap-3">
      <img
        src="/nse-neo-icon.png"
        alt="NSE Neo"
        className="mt-1 h-5 w-5 shrink-0 object-contain"
      />

      <div className="min-w-0 flex-1">
        {(message.tool_calls.length > 0 || activeRouting) && (
          <ToolExecutionPanel
            tools={message.tool_calls}
            routing={activeRouting}
            defaultOpen={isStreaming}
          />
        )}

        {isStreaming && statusMessage && !message.content && (
          <div className="mb-2 inline-flex items-center gap-2 font-mono text-xs text-neutral-400">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-500" />
            <span>{statusMessage}</span>
          </div>
        )}

        {message.content && (
          <div className="prose-finance text-sm text-neutral-200 break-words">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
          </div>
        )}

        {message.charts && message.charts.length > 0 && (
          <FinancialCharts charts={message.charts} />
        )}

        {!isStreaming && message.content && (
          <div className="mt-2.5 flex items-center gap-2 text-xs text-neutral-500">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 rounded px-2 py-1 hover:bg-surface-850 hover:text-neutral-200 transition-colors"
              title="Copy response"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-accent-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? 'Copied' : 'Copy'}
            </button>

            {isLastAssistant && onRegenerate && (
              <button
                type="button"
                onClick={onRegenerate}
                className="inline-flex items-center gap-1 rounded px-2 py-1 hover:bg-surface-850 hover:text-neutral-200 transition-colors"
                title="Regenerate response"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Regenerate
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
