export type ServerName = 'cm-market' | 'nse-bhavcopy'

export interface MCPToolInfo {
  server: ServerName
  name: string
  description: string
  input_schema: Record<string, unknown>
  read_only: boolean
}

export interface MCPServerStatus {
  server: ServerName
  url: string
  connected: boolean
  server_info?: Record<string, unknown> | null
  instructions?: string | null
  tool_count: number
  tools: MCPToolInfo[]
  last_checked?: string | null
  last_error?: string | null
  freshness?: Record<string, unknown> | null
}

export interface ToolExecutionRecord {
  id: string
  server: ServerName
  tool_name: string
  arguments: Record<string, unknown>
  status: 'running' | 'success' | 'error' | 'blocked'
  summary: string
  raw_preview?: unknown
  error?: string | null
  duration_ms?: number | null
  timestamp: string
}

export type ChartType =
  | 'price_history'
  | 'volume'
  | 'comparison'
  | 'market_breadth'
  | 'fifty_two_week'
  | 'movers_table'

export interface ChartPayload {
  id: string
  chart_type: ChartType
  title: string
  subtitle?: string | null
  unit?: string | null
  date_range?: string | null
  data_timestamp?: string | null
  source_server?: string | null
  series_keys: string[]
  data: Array<Record<string, unknown>>
  meta: Record<string, unknown>
}

export interface MessageRecord {
  id: string
  conversation_id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  tool_calls: ToolExecutionRecord[]
  charts: ChartPayload[]
  metadata: Record<string, unknown>
  created_at: string
}

export interface ConversationSummary {
  id: string
  title: string
  summary?: string | null
  provider_id?: string | null
  model?: string | null
  created_at: string
  updated_at: string
  message_count: number
}

export interface ConversationDetail extends ConversationSummary {
  messages: MessageRecord[]
}

export interface LLMProvider {
  id: string
  name: string
  provider_type: string
  base_url: string
  model: string
  temperature: number
  max_tokens: number
  supports_native_tools: boolean
  is_active: boolean
  has_api_key: boolean
  api_key_masked: string
  suggested_models: string[]
}

export interface LLMProviderPreset {
  id: string
  name: string
  provider_type: string
  base_url: string
  model: string
  supports_native_tools: boolean
  suggested_models: string[]
}

export interface LLMProviderUpsertPayload {
  id?: string
  name: string
  provider_type: string
  base_url: string
  api_key?: string
  model: string
  temperature: number
  max_tokens: number
  supports_native_tools: boolean
  activate: boolean
}

export interface RoutingInfo {
  route_mode: string
  selected_servers: ServerName[]
  recommended_tools: string[]
  reason: string
}
