import { useEffect, useState } from 'react'
import { CheckCircle2, Key, Loader2, RefreshCw, X, Zap } from 'lucide-react'
import { probeProviderModels } from '../services/api'
import type { LLMProvider, LLMProviderPreset, LLMProviderUpsertPayload } from '../types'

interface Props {
  isOpen: boolean
  onClose: () => void
  providers: LLMProvider[]
  presets: LLMProviderPreset[]
  onSaveProvider: (payload: LLMProviderUpsertPayload) => Promise<void>
  onTestProvider: (providerId: string) => Promise<{ ok: boolean; model: string; reply_preview: string }>
}

export function SettingsModal({
  isOpen,
  onClose,
  providers,
  presets,
  onSaveProvider,
  onTestProvider,
}: Props) {
  const [selectedId, setSelectedId] = useState<string>('openrouter')
  const [name, setName] = useState('')
  const [providerType, setProviderType] = useState('openrouter')
  const [baseUrl, setBaseUrl] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [model, setModel] = useState('')
  const [customModelMode, setCustomModelMode] = useState(false)
  const [availableModels, setAvailableModels] = useState<string[]>([])
  const [loadingModels, setLoadingModels] = useState(false)
  const [temperature, setTemperature] = useState(0.2)
  const [maxTokens, setMaxTokens] = useState(4096)
  const [supportsNativeTools, setSupportsNativeTools] = useState(true)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)

  const fetchModelsFor = async (pid: string, url: string, key?: string, currentModel?: string) => {
    if (!url.trim()) return
    setLoadingModels(true)
    try {
      const res = await probeProviderModels({
        provider_id: pid,
        base_url: url.trim(),
        api_key: key?.trim() || undefined,
      })
      const merged = Array.from(
        new Set([...(currentModel ? [currentModel] : []), ...(res.models || [])])
      ).filter(Boolean)
      setAvailableModels(merged)
      setCustomModelMode(merged.length === 0)
    } catch {
      const fallback = currentModel ? [currentModel] : []
      setAvailableModels(fallback)
    } finally {
      setLoadingModels(false)
    }
  }

  useEffect(() => {
    if (!isOpen) return
    const active = providers.find((p) => p.is_active) || providers[0]
    if (active) {
      loadProviderIntoForm(active)
    }
  }, [isOpen])

  const loadProviderIntoForm = (p: LLMProvider) => {
    setSelectedId(p.id)
    setName(p.name)
    setProviderType(p.provider_type)
    setBaseUrl(p.base_url)
    setApiKey('')
    setModel(p.model)
    setTemperature(p.temperature)
    setMaxTokens(p.max_tokens)
    setSupportsNativeTools(p.supports_native_tools)
    setFeedback(null)
    const initialModels = Array.from(new Set([p.model, ...(p.suggested_models || [])])).filter(Boolean)
    setAvailableModels(initialModels)
    setCustomModelMode(false)
    if (p.has_api_key || p.base_url.startsWith('http://127.0.0.1') || p.base_url.startsWith('http://localhost')) {
      fetchModelsFor(p.id, p.base_url, undefined, p.model)
    }
  }

  const applyPreset = (preset: LLMProviderPreset) => {
    const existing = providers.find((p) => p.id === preset.id)
    if (existing) {
      loadProviderIntoForm(existing)
      return
    }
    setSelectedId(preset.id)
    setName(preset.name)
    setProviderType(preset.provider_type)
    setBaseUrl(preset.base_url)
    setApiKey('')
    setModel(preset.model)
    setSupportsNativeTools(preset.supports_native_tools)
    setAvailableModels(preset.model ? [preset.model] : [])
    setCustomModelMode(true)
    setFeedback(null)
  }

  if (!isOpen) return null

  const currentExisting = providers.find((p) => p.id === selectedId)

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setFeedback(null)
    try {
      await onSaveProvider({
        id: selectedId,
        name,
        provider_type: providerType,
        base_url: baseUrl,
        api_key: apiKey.trim() || undefined,
        model,
        temperature,
        max_tokens: maxTokens,
        supports_native_tools: supportsNativeTools,
        activate: true,
      })
      setApiKey('')
      await fetchModelsFor(selectedId, baseUrl, undefined, model)
      setFeedback({ type: 'ok', text: 'Provider saved and activated.' })
    } catch (err) {
      setFeedback({ type: 'err', text: err instanceof Error ? err.message : 'Failed to save provider.' })
    } finally {
      setSaving(false)
    }
  }

  const handleTest = async () => {
    setTesting(true)
    setFeedback(null)
    try {
      await onSaveProvider({
        id: selectedId,
        name,
        provider_type: providerType,
        base_url: baseUrl,
        api_key: apiKey.trim() || undefined,
        model,
        temperature,
        max_tokens: maxTokens,
        supports_native_tools: supportsNativeTools,
        activate: true,
      })
      const res = await onTestProvider(selectedId)
      setFeedback({ type: 'ok', text: `Connected to ${res.model}: "${res.reply_preview}"` })
    } catch (err) {
      setFeedback({ type: 'err', text: err instanceof Error ? err.message : 'Connection test failed.' })
    } finally {
      setTesting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-2xl border border-surface-700 bg-surface-900 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between border-b border-surface-800 px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-100">LLM Provider Configuration</h2>
            <p className="text-xs text-slate-400">
              OpenAI-compatible providers. Keys stay on the local backend and are never exposed to React.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-surface-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSave} className="p-5 space-y-4 max-h-[80vh] overflow-y-auto">
          {/* Provider Tabs */}
          <div className="flex flex-wrap gap-2">
            {presets.map((preset) => {
              const p = providers.find((item) => item.id === preset.id)
              const active = selectedId === preset.id
              return (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => applyPreset(preset)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? 'border-emerald-500 bg-emerald-500/15 text-emerald-300'
                      : 'border-surface-700 bg-surface-950 text-slate-300 hover:bg-surface-800'
                  }`}
                >
                  {preset.name}
                  {p?.is_active && <span className="ml-1.5 text-[10px] text-emerald-400">●</span>}
                </button>
              )
            })}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Provider Name</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-lg border border-surface-700 bg-surface-950 px-3 py-2 text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs font-medium text-slate-300">Model Identifier</label>
                <div className="flex items-center gap-2">
                  {availableModels.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setCustomModelMode((v) => !v)}
                      className="text-[11px] text-emerald-400 hover:text-emerald-300"
                    >
                      {customModelMode ? 'Use dropdown' : 'Type custom'}
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={loadingModels}
                    onClick={() => fetchModelsFor(selectedId, baseUrl, apiKey, model)}
                    className="inline-flex items-center gap-1 text-[11px] text-slate-400 hover:text-emerald-400 disabled:opacity-50"
                    title="Fetch available models from provider /models endpoint"
                  >
                    <RefreshCw className={`h-3 w-3 ${loadingModels ? 'animate-spin' : ''}`} />
                    Fetch
                  </button>
                </div>
              </div>

              {!customModelMode && availableModels.length > 0 ? (
                <select
                  value={model}
                  onChange={(e) => {
                    if (e.target.value === '__custom__') {
                      setCustomModelMode(true)
                    } else {
                      setModel(e.target.value)
                    }
                  }}
                  className="w-full rounded-lg border border-surface-700 bg-surface-950 px-3 py-2 text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
                >
                  {availableModels.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                  <option value="__custom__">Enter custom model ID...</option>
                </select>
              ) : (
                <input
                  required
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  placeholder="e.g. openai/gpt-4o-mini"
                  className="w-full rounded-lg border border-surface-700 bg-surface-950 px-3 py-2 text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
                />
              )}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">API Base URL</label>
            <input
              required
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="https://openrouter.ai/api/v1"
              className="w-full rounded-lg border border-surface-700 bg-surface-950 px-3 py-2 text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="flex items-center gap-1 text-xs font-medium text-slate-300">
                <Key className="h-3.5 w-3.5 text-slate-400" />
                API Key
              </label>
              {currentExisting?.has_api_key && (
                <span className="text-[11px] text-emerald-400">
                  Saved: {currentExisting.api_key_masked}
                </span>
              )}
            </div>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={
                currentExisting?.has_api_key
                  ? 'Leave blank to keep existing key'
                  : 'Paste API key (or configure in backend/.env)'
              }
              className="w-full rounded-lg border border-surface-700 bg-surface-950 px-3 py-2 text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Temperature ({temperature.toFixed(2)})
              </label>
              <input
                type="range"
                min="0"
                max="1.5"
                step="0.05"
                value={temperature}
                onChange={(e) => setTemperature(parseFloat(e.target.value))}
                className="w-full accent-emerald-500"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Max Output Tokens</label>
              <input
                type="number"
                min={256}
                max={32768}
                step={256}
                value={maxTokens}
                onChange={(e) => setMaxTokens(parseInt(e.target.value || '4096', 10))}
                className="w-full rounded-lg border border-surface-700 bg-surface-950 px-3 py-2 text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
              />
            </div>
          </div>

          <label className="flex items-start gap-2.5 rounded-lg border border-surface-800 bg-surface-950/70 p-3 cursor-pointer">
            <input
              type="checkbox"
              checked={supportsNativeTools}
              onChange={(e) => setSupportsNativeTools(e.target.checked)}
              className="mt-0.5 accent-emerald-500"
            />
            <div className="text-xs">
              <div className="font-medium text-slate-200">Native OpenAI Tool Calling</div>
              <div className="text-slate-400">
                Uncheck if the provider/model does not support native `tools` — NSE Neo will automatically use its schema-validated JSON fallback protocol.
              </div>
            </div>
          </label>

          {feedback && (
            <div
              className={`rounded-lg border px-3 py-2 text-xs ${
                feedback.type === 'ok'
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                  : 'border-rose-500/40 bg-rose-500/10 text-rose-300'
              }`}
            >
              {feedback.text}
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-surface-800">
            <button
              type="button"
              disabled={testing || saving}
              onClick={handleTest}
              className="inline-flex items-center gap-1.5 rounded-lg border border-surface-700 bg-surface-800 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-surface-700 disabled:opacity-50"
            >
              {testing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Zap className="h-3.5 w-3.5 text-amber-400" />}
              Test Connection
            </button>
            <button
              type="submit"
              disabled={saving || testing}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
              Save & Activate
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
