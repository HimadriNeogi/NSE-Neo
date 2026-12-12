import type {
  ChartPayload,
  ConversationDetail,
  ConversationSummary,
  LLMProvider,
  LLMProviderPreset,
  LLMProviderUpsertPayload,
  MCPServerStatus,
  RoutingInfo,
  ServerName,
  ToolExecutionRecord,
} from '../types'

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`
    try {
      const errBody = await resp.json()
      detail = errBody.detail || errBody.message || detail
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail)
  }
  return resp.json() as Promise<T>
}

// --- Health & MCP ---

export async function fetchHealth(): Promise<{ servers: Record<ServerName, MCPServerStatus> }> {
  return apiJson('/api/health')
}

export async function checkHealth(): Promise<{ servers: Record<ServerName, MCPServerStatus> }> {
  return apiJson('/api/health/check', { method: 'POST' })
}

export async function reconnectMCPServer(server: ServerName): Promise<{ server: MCPServerStatus }> {
  return apiJson(`/api/health/reconnect/${server}`, { method: 'POST' })
}

// --- LLM Providers ---

export async function fetchProviders(): Promise<{
  providers: LLMProvider[]
  presets: LLMProviderPreset[]
}> {
  return apiJson('/api/settings/providers')
}

export async function saveProvider(payload: LLMProviderUpsertPayload): Promise<{ provider: LLMProvider }> {
  return apiJson('/api/settings/providers', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function switchProvider(provider_id: string, model?: string): Promise<{ provider: LLMProvider }> {
  return apiJson('/api/settings/providers/switch', {
    method: 'POST',
    body: JSON.stringify({ provider_id, model }),
  })
}

export async function testProvider(provider_id: string): Promise<{ ok: boolean; model: string; reply_preview: string }> {
  return apiJson(`/api/settings/providers/${provider_id}/test`, { method: 'POST' })
}

export async function probeProviderModels(payload: {
  provider_id: string
  base_url: string
  api_key?: string
}): Promise<{ provider_id: string; models: string[] }> {
  return apiJson('/api/settings/providers/models', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

// --- Conversations ---

export async function listConversations(search?: string): Promise<{ conversations: ConversationSummary[] }> {
  const qs = search && search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''
  return apiJson(`/api/chat/conversations${qs}`)
}

export async function createConversation(title = 'New Research Chat'): Promise<{ conversation: ConversationSummary }> {
  return apiJson('/api/chat/conversations', {
    method: 'POST',
    body: JSON.stringify({ title }),
  })
}

export async function getConversation(id: string): Promise<{ conversation: ConversationDetail }> {
  return apiJson(`/api/chat/conversations/${id}`)
}

export async function renameConversation(id: string, title: string): Promise<{ conversation: ConversationDetail }> {
  return apiJson(`/api/chat/conversations/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ title }),
  })
}

export async function deleteConversation(id: string): Promise<{ deleted: boolean }> {
  return apiJson(`/api/chat/conversations/${id}`, { method: 'DELETE' })
}

// --- Streaming Chat ---

export interface StreamHandlers {
  onConversation?: (data: { conversation_id: string; title: string }) => void
  onStatus?: (data: { phase: string; message: string }) => void
  onRouting?: (data: RoutingInfo) => void
  onToolStart?: (tool: ToolExecutionRecord) => void
  onToolResult?: (tool: ToolExecutionRecord) => void
  onCharts?: (charts: ChartPayload[]) => void
  onToken?: (token: string) => void
  onDone?: (data: { conversation_id: string }) => void
  onError?: (message: string) => void
}

async function consumeSSEStream(
  url: string,
  body: Record<string, unknown>,
  handlers: StreamHandlers,
  signal: AbortSignal
): Promise<void> {
  const resp = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })

  if (!resp.ok || !resp.body) {
    let errText = `HTTP ${resp.status}`
    try {
      const json = await resp.json()
      errText = json.detail || json.message || errText
    } catch {
      // ignore
    }
    handlers.onError?.(errText)
    return
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const dispatchBlock = (block: string) => {
    const lines = block.split(/\r?\n/)
    let eventName = 'message'
    const dataLines: string[] = []
    for (const line of lines) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    }
    if (dataLines.length === 0) return
    const rawData = dataLines.join('\n')
    try {
      const parsed = JSON.parse(rawData)
      switch (eventName) {
        case 'conversation':
          handlers.onConversation?.(parsed)
          break
        case 'status':
          handlers.onStatus?.(parsed)
          break
        case 'routing':
          handlers.onRouting?.(parsed)
          break
        case 'tool_start':
          handlers.onToolStart?.(parsed)
          break
        case 'tool_result':
          handlers.onToolResult?.(parsed)
          break
        case 'charts':
          handlers.onCharts?.(parsed.charts || [])
          break
        case 'token':
          handlers.onToken?.(parsed.token || '')
          break
        case 'done':
          handlers.onDone?.(parsed)
          break
        case 'error':
          handlers.onError?.(parsed.message || 'Streaming error')
          break
      }
    } catch {
      // ignore malformed SSE chunk
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split(/\r?\n\r?\n/)
    buffer = parts.pop() || ''
    for (const part of parts) {
      if (part.trim()) dispatchBlock(part)
    }
  }
  if (buffer.trim()) {
    dispatchBlock(buffer)
  }
}

export async function streamChat(
  params: { conversation_id?: string | null; message: string; provider_id?: string; model?: string },
  handlers: StreamHandlers,
  signal: AbortSignal
): Promise<void> {
  return consumeSSEStream('/api/chat/stream', params, handlers, signal)
}

export async function regenerateChat(
  params: { conversation_id: string; provider_id?: string; model?: string },
  handlers: StreamHandlers,
  signal: AbortSignal
): Promise<void> {
  return consumeSSEStream('/api/chat/regenerate', params, handlers, signal)
}
