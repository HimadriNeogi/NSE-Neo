import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Bot, Check, Copy, RefreshCw, User } from 'lucide-react'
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
        <div className="flex max-w-[85%] items-start gap-3">
          <div className="rounded-2xl rounded-tr-sm bg-emerald-600/20 border border-emerald-500/30 px-4 py-3 text-sm text-slate-100 whitespace-pre-wrap leading-relaxed">
            {message.content}
          </div>
          <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-surface-800 border border-surface-700 text-slate-300">
            <User className="h-4 w-4" />
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="flex items-start gap-3">
      <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 border border-emerald-500/30 text-emerald-400">
        <Bot className="h-4 w-4" />
      </div>

      <div className="min-w-0 flex-1">
        {(message.tool_calls.length > 0 || activeRouting) && (
          <ToolExecutionPanel
            tools={message.tool_calls}
            routing={activeRouting}
            defaultOpen={isStreaming}
          />
        )}

        {isStreaming && statusMessage && !message.content && (
          <div className="mb-2 inline-flex items-center gap-2 rounded-lg bg-surface-900 border border-surface-700/80 px-3 py-1.5 text-xs text-emerald-300">
            <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
            {statusMessage}
          </div>
        )}

        {message.content && (
          <div className="prose-finance text-sm text-slate-200 break-words">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
          </div>
        )}

        {message.charts && message.charts.length > 0 && (
          <FinancialCharts charts={message.charts} />
        )}

        {!isStreaming && message.content && (
          <div className="mt-2.5 flex items-center gap-2 text-xs text-slate-500">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 hover:bg-surface-800 hover:text-slate-200 transition"
              title="Copy response"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? 'Copied' : 'Copy'}
            </button>

            {isLastAssistant && onRegenerate && (
              <button
                type="button"
                onClick={onRegenerate}
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 hover:bg-surface-800 hover:text-slate-200 transition"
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
