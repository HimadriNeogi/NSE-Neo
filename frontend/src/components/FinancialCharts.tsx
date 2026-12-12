import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { BarChart3, Clock, Database } from 'lucide-react'
import type { ChartPayload } from '../types'

const LINE_COLORS = ['#10b981', '#38bdf8', '#f59e0b', '#a855f7', '#f43f5e']

interface Props {
  charts: ChartPayload[]
}

export function FinancialCharts({ charts }: Props) {
  if (!charts || charts.length === 0) return null

  return (
    <div className="mt-4 space-y-4">
      {charts.map((chart) => (
        <ChartCard key={chart.id} chart={chart} />
      ))}
    </div>
  )
}

function ChartCard({ chart }: { chart: ChartPayload }) {
  return (
    <div className="rounded-xl border border-surface-700/80 bg-surface-900/90 p-4 shadow-sm">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-emerald-400" />
            <h4 className="text-sm font-semibold text-slate-100">{chart.title}</h4>
          </div>
          {chart.subtitle && <p className="mt-0.5 text-xs text-slate-400">{chart.subtitle}</p>}
        </div>

        <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
          {chart.unit && (
            <span className="rounded bg-surface-800 px-2 py-0.5 border border-surface-700">
              Unit: {chart.unit}
            </span>
          )}
          {chart.date_range && (
            <span className="rounded bg-surface-800 px-2 py-0.5 border border-surface-700">
              {chart.date_range}
            </span>
          )}
          {chart.data_timestamp && (
            <span className="inline-flex items-center gap-1 rounded bg-surface-800 px-2 py-0.5 border border-surface-700">
              <Clock className="h-3 w-3 text-slate-400" />
              {chart.data_timestamp}
            </span>
          )}
          {chart.source_server && (
            <span className="inline-flex items-center gap-1 rounded bg-emerald-500/10 px-2 py-0.5 text-emerald-300 border border-emerald-500/30">
              <Database className="h-3 w-3" />
              {chart.source_server}
            </span>
          )}
        </div>
      </div>

      {chart.chart_type === 'price_history' && <PriceHistoryChart chart={chart} />}
      {chart.chart_type === 'volume' && <VolumeBarChart chart={chart} />}
      {chart.chart_type === 'comparison' && <ComparisonChart chart={chart} />}
      {chart.chart_type === 'market_breadth' && <MarketBreadthChart chart={chart} />}
      {chart.chart_type === 'fifty_two_week' && <FiftyTwoWeekIndicator chart={chart} />}
      {chart.chart_type === 'movers_table' && <MoversTable chart={chart} />}
    </div>
  )
}

function PriceHistoryChart({ chart }: { chart: ChartPayload }) {
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chart.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id={`grad-${chart.id}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
              <stop offset="95%" stopColor="#10b981" stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 11 }} minTickGap={24} />
          <YAxis
            domain={['auto', 'auto']}
            tick={{ fill: '#94a3b8', fontSize: 11 }}
            width={65}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#0f172a',
              borderColor: '#334155',
              borderRadius: '0.5rem',
              fontSize: '12px',
            }}
          />
          <Area
            type="monotone"
            dataKey="close"
            name="Close"
            stroke="#10b981"
            strokeWidth={2}
            fill={`url(#grad-${chart.id})`}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}

function VolumeBarChart({ chart }: { chart: ChartPayload }) {
  return (
    <div className="h-52 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chart.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 11 }} minTickGap={20} />
          <YAxis
            tick={{ fill: '#94a3b8', fontSize: 11 }}
            width={70}
            tickFormatter={(v) =>
              typeof v === 'number' && v >= 1_000_000
                ? `${(v / 1_000_000).toFixed(1)}M`
                : typeof v === 'number' && v >= 1000
                  ? `${(v / 1000).toFixed(0)}K`
                  : String(v)
            }
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#0f172a',
              borderColor: '#334155',
              borderRadius: '0.5rem',
              fontSize: '12px',
            }}
          />
          <Bar dataKey="volume" name="Volume" fill="#38bdf8" radius={[3, 3, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function ComparisonChart({ chart }: { chart: ChartPayload }) {
  const isTimeSeries = chart.data.length > 0 && 'date' in chart.data[0]
  if (isTimeSeries) {
    return (
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chart.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 11 }} minTickGap={24} />
            <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} unit="%" width={55} />
            <Tooltip
              contentStyle={{
                backgroundColor: '#0f172a',
                borderColor: '#334155',
                borderRadius: '0.5rem',
                fontSize: '12px',
              }}
            />
            <Legend />
            {chart.series_keys.map((key, idx) => (
              <Line
                key={key}
                type="monotone"
                dataKey={key}
                stroke={LINE_COLORS[idx % LINE_COLORS.length]}
                strokeWidth={2}
                dot={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    )
  }

  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chart.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }} />
          <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} unit="%" width={55} />
          <Tooltip
            contentStyle={{
              backgroundColor: '#0f172a',
              borderColor: '#334155',
              borderRadius: '0.5rem',
              fontSize: '12px',
            }}
          />
          <Bar dataKey="return_pct" name="% Return" radius={[4, 4, 0, 0]}>
            {chart.data.map((entry, i) => {
              const val = Number(entry.return_pct ?? 0)
              return <Cell key={i} fill={val >= 0 ? '#10b981' : '#ef4444'} />
            })}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function MarketBreadthChart({ chart }: { chart: ChartPayload }) {
  return (
    <div className="h-52 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chart.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="category" tick={{ fill: '#cbd5e1', fontSize: 12 }} />
          <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} width={55} />
          <Tooltip
            contentStyle={{
              backgroundColor: '#0f172a',
              borderColor: '#334155',
              borderRadius: '0.5rem',
              fontSize: '12px',
            }}
          />
          <Bar dataKey="count" name="Stocks" radius={[4, 4, 0, 0]}>
            {chart.data.map((entry, idx) => (
              <Cell key={idx} fill={String(entry.fill || '#38bdf8')} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function FiftyTwoWeekIndicator({ chart }: { chart: ChartPayload }) {
  const row = chart.data[0] || {}
  const low = Number(row.low_52w ?? 0)
  const high = Number(row.high_52w ?? 0)
  const curr = Number(row.current ?? 0)
  const pos = Math.max(0, Math.min(100, Number(row.position_in_range_pct ?? 50)))
  const prefix = chart.unit === 'Index Points' ? '' : '₹'

  return (
    <div className="space-y-3 pt-1">
      <div className="flex items-center justify-between text-xs">
        <div>
          <span className="text-slate-400">52W Low: </span>
          <span className="font-semibold text-rose-300">{prefix}{low.toLocaleString('en-IN')}</span>
          {row.low_date ? <span className="text-slate-500"> ({String(row.low_date)})</span> : null}
        </div>
        <div>
          <span className="text-slate-400">Current: </span>
          <span className="font-bold text-emerald-300">{prefix}{curr.toLocaleString('en-IN')}</span>
        </div>
        <div>
          <span className="text-slate-400">52W High: </span>
          <span className="font-semibold text-emerald-300">{prefix}{high.toLocaleString('en-IN')}</span>
          {row.high_date ? <span className="text-slate-500"> ({String(row.high_date)})</span> : null}
        </div>
      </div>

      <div className="relative h-3 w-full rounded-full bg-surface-800 border border-surface-700 overflow-hidden">
        <div
          className="h-full bg-gradient-to-r from-rose-500 via-amber-400 to-emerald-500"
          style={{ width: `${pos}%` }}
        />
      </div>

      <div className="flex justify-between text-[11px] text-slate-400">
        <span>Position in range: {pos.toFixed(1)}%</span>
        <span>From 52W High: {String(row.from_52w_high_pct ?? 'N/A')}%</span>
        <span>From 52W Low: +{String(row.from_52w_low_pct ?? 'N/A')}%</span>
      </div>
    </div>
  )
}

function MoversTable({ chart }: { chart: ChartPayload }) {
  const gainers = chart.data.filter((d) => d._direction === 'gainer')
  const losers = chart.data.filter((d) => d._direction === 'loser')

  const renderHalf = (title: string, rows: Array<Record<string, unknown>>, isGain: boolean) => {
    if (rows.length === 0) return null
    return (
      <div>
        <h5
          className={`mb-2 text-xs font-semibold uppercase tracking-wider ${
            isGain ? 'text-emerald-400' : 'text-rose-400'
          }`}
        >
          {title}
        </h5>
        <div className="overflow-x-auto rounded-lg border border-surface-700/70">
          <table className="w-full text-left text-xs">
            <thead className="bg-surface-950/80 text-slate-400">
              <tr>
                <th className="px-2.5 py-1.5">Symbol</th>
                <th className="px-2.5 py-1.5 text-right">LTP (₹)</th>
                <th className="px-2.5 py-1.5 text-right">Prev (₹)</th>
                <th className="px-2.5 py-1.5 text-right">% Chg</th>
                <th className="px-2.5 py-1.5 text-right">Volume / Qty</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-800">
              {rows.map((r, i) => {
                const ltp = r.ltp ?? r.close ?? '-'
                const prev = r.prev_price ?? r.prevClose ?? '-'
                const pct = Number(r.perChange ?? r.pct_change ?? 0)
                const qty = r.trade_quantity ?? r.volume ?? '-'
                return (
                  <tr key={i} className="hover:bg-surface-800/40">
                    <td className="px-2.5 py-1.5 font-medium text-slate-100">{String(r.symbol || '')}</td>
                    <td className="px-2.5 py-1.5 text-right text-slate-200">{String(ltp)}</td>
                    <td className="px-2.5 py-1.5 text-right text-slate-400">{String(prev)}</td>
                    <td
                      className={`px-2.5 py-1.5 text-right font-semibold ${
                        pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                      }`}
                    >
                      {pct >= 0 ? `+${pct.toFixed(2)}%` : `${pct.toFixed(2)}%`}
                    </td>
                    <td className="px-2.5 py-1.5 text-right text-slate-300">{String(qty)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    )
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {renderHalf('Top Gainers', gainers, true)}
      {renderHalf('Top Losers', losers, false)}
    </div>
  )
}
