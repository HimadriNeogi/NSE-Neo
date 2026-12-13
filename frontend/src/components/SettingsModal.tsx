import { useEffect, useState } from 'react'
import { CheckCircle2, Loader2, RefreshCw } from 'lucide-react'
import { probeProviderModels } from '../services/api'
import type { LLMProvider, LLMProviderPreset, LLMProviderUpsertPayload } from '../types'
import { Button, ModalShell, SelectInput, TextInput } from './ui'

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
    <ModalShell
      title="LLM Provider Configuration"
      subtitle="API keys remain on the local backend."
      onClose={onClose}
    >
      <form onSubmit={handleSave} className="p-5 space-y-4 max-h-[80vh] overflow-y-auto">
        <div className="flex flex-wrap gap-1.5">
          {presets.map((preset) => {
            const p = providers.find((item) => item.id === preset.id)
            const active = selectedId === preset.id
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => applyPreset(preset)}
                className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? 'border-accent-500 bg-accent-500/10 text-accent-400'
                    : 'border-surface-700 bg-surface-950 text-neutral-300 hover:bg-surface-850'
                }`}
              >
                {preset.name}
                {p?.is_active && <span className="ml-1.5 text-[10px] text-accent-400">●</span>}
              </button>
            )
          })}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-neutral-300 mb-1">Provider Name</label>
            <TextInput required value={name} onChange={(e) => setName(e.target.value)} />
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-medium text-neutral-300">Model Identifier</label>
              <div className="flex items-center gap-2">
                {availableModels.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setCustomModelMode((v) => !v)}
                    className="text-[11px] text-accent-400 hover:text-accent-500"
                  >
                    {customModelMode ? 'Dropdown' : 'Custom'}
                  </button>
                )}
                <button
                  type="button"
                  disabled={loadingModels}
                  onClick={() => fetchModelsFor(selectedId, baseUrl, apiKey, model)}
                  className="inline-flex items-center gap-1 text-[11px] text-neutral-400 hover:text-accent-400 disabled:opacity-50"
                  title="Fetch available models"
                >
                  <RefreshCw className={`h-3 w-3 ${loadingModels ? 'animate-spin' : ''}`} />
                  Fetch
                </button>
              </div>
            </div>

            {!customModelMode && availableModels.length > 0 ? (
              <SelectInput
                value={model}
                onChange={(e) => {
                  if (e.target.value === '__custom__') {
                    setCustomModelMode(true)
                  } else {
                    setModel(e.target.value)
                  }
                }}
              >
                {availableModels.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
                <option value="__custom__">Enter custom model ID...</option>
              </SelectInput>
            ) : (
              <TextInput
                required
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder="e.g. openai/gpt-4o-mini"
              />
            )}
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-neutral-300 mb-1">API Base URL</label>
          <TextInput
            required
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            placeholder="https://openrouter.ai/api/v1"
          />
        </div>

        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="text-xs font-medium text-neutral-300">API Key</label>
            {currentExisting?.has_api_key && (
              <span className="font-mono text-[11px] text-accent-400">
                {currentExisting.api_key_masked}
              </span>
            )}
          </div>
          <TextInput
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={
              currentExisting?.has_api_key
                ? 'Leave blank to keep existing key'
                : 'Paste API key'
            }
          />
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-neutral-300 mb-1">
              Temperature ({temperature.toFixed(2)})
            </label>
            <input
              type="range"
              min="0"
              max="1.5"
              step="0.05"
              value={temperature}
              onChange={(e) => setTemperature(parseFloat(e.target.value))}
              className="w-full accent-accent-500"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-neutral-300 mb-1">Max Output Tokens</label>
            <TextInput
              type="number"
              min={256}
              max={32768}
              step={256}
              value={maxTokens}
              onChange={(e) => setMaxTokens(parseInt(e.target.value || '4096', 10))}
            />
          </div>
        </div>

        <label className="flex items-start gap-2.5 rounded-md border border-surface-800 bg-surface-950 p-3 cursor-pointer">
          <input
            type="checkbox"
            checked={supportsNativeTools}
            onChange={(e) => setSupportsNativeTools(e.target.checked)}
            className="mt-0.5 accent-accent-500"
          />
          <div className="text-xs">
            <div className="font-medium text-neutral-200">Native OpenAI Tool Calling</div>
            <div className="text-neutral-400">
              Disable to use schema-validated JSON tool fallback.
            </div>
          </div>
        </label>

        {feedback && (
          <div
            className={`rounded-md border px-3 py-2 text-xs ${
              feedback.type === 'ok'
                ? 'border-accent-500/40 bg-accent-500/10 text-accent-400'
                : 'border-rose-500/40 bg-rose-500/10 text-rose-300'
            }`}
          >
            {feedback.text}
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-3 border-t border-surface-800">
          <Button type="button" variant="secondary" disabled={testing || saving} onClick={handleTest}>
            {testing && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Test Connection
          </Button>
          <Button type="submit" variant="primary" disabled={saving || testing}>
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
            Save & Activate
          </Button>
        </div>
      </form>
    </ModalShell>
  )
}
