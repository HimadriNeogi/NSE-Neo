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
import type { ChartPayload } from '../types'

const LINE_COLORS = ['#10b981', '#e4e4e7', '#38bdf8', '#f59e0b', '#f43f5e']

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
  const metaParts = [chart.unit, chart.date_range, chart.data_timestamp, chart.source_server].filter(Boolean)

  return (
    <div className="rounded-lg border border-surface-700 bg-surface-900 p-4">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2 border-b border-surface-800 pb-2.5">
        <div>
          <h4 className="text-sm font-semibold text-neutral-100">{chart.title}</h4>
          {chart.subtitle && <p className="mt-0.5 text-xs text-neutral-400">{chart.subtitle}</p>}
        </div>

        {metaParts.length > 0 && (
          <div className="font-mono text-[11px] text-neutral-400">
            {metaParts.join(' · ')}
          </div>
        )}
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

const tooltipStyle = {
  backgroundColor: '#131519',
  borderColor: '#2c303a',
  borderRadius: '6px',
  fontSize: '12px',
  color: '#f4f4f6',
}

function PriceHistoryChart({ chart }: { chart: ChartPayload }) {
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chart.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#21242b" />
          <XAxis dataKey="date" tick={{ fill: '#a1a1aa', fontSize: 11 }} minTickGap={24} />
          <YAxis
            domain={['auto', 'auto']}
            tick={{ fill: '#a1a1aa', fontSize: 11 }}
            width={65}
          />
          <Tooltip contentStyle={tooltipStyle} />
          <Area
            type="monotone"
            dataKey="close"
            name="Close"
            stroke="#10b981"
            strokeWidth={2}
            fill="#10b981"
            fillOpacity={0.14}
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
          <CartesianGrid strokeDasharray="3 3" stroke="#21242b" />
          <XAxis dataKey="date" tick={{ fill: '#a1a1aa', fontSize: 11 }} minTickGap={20} />
          <YAxis
            tick={{ fill: '#a1a1aa', fontSize: 11 }}
            width={70}
            tickFormatter={(v) =>
              typeof v === 'number' && v >= 1_000_000
                ? `${(v / 1_000_000).toFixed(1)}M`
                : typeof v === 'number' && v >= 1000
                  ? `${(v / 1000).toFixed(0)}K`
                  : String(v)
            }
          />
          <Tooltip contentStyle={tooltipStyle} />
          <Bar dataKey="volume" name="Volume" fill="#10b981" fillOpacity={0.85} radius={[2, 2, 0, 0]} />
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
            <CartesianGrid strokeDasharray="3 3" stroke="#21242b" />
            <XAxis dataKey="date" tick={{ fill: '#a1a1aa', fontSize: 11 }} minTickGap={24} />
            <YAxis tick={{ fill: '#a1a1aa', fontSize: 11 }} unit="%" width={55} />
            <Tooltip contentStyle={tooltipStyle} />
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
          <CartesianGrid strokeDasharray="3 3" stroke="#21242b" />
          <XAxis dataKey="name" tick={{ fill: '#a1a1aa', fontSize: 11 }} />
          <YAxis tick={{ fill: '#a1a1aa', fontSize: 11 }} unit="%" width={55} />
          <Tooltip contentStyle={tooltipStyle} />
          <Bar dataKey="return_pct" name="% Return" radius={[2, 2, 0, 0]}>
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
          <CartesianGrid strokeDasharray="3 3" stroke="#21242b" />
          <XAxis dataKey="category" tick={{ fill: '#e4e4e7', fontSize: 12 }} />
          <YAxis tick={{ fill: '#a1a1aa', fontSize: 11 }} width={55} />
          <Tooltip contentStyle={tooltipStyle} />
          <Bar dataKey="count" name="Stocks" radius={[2, 2, 0, 0]}>
            {chart.data.map((entry, idx) => (
              <Cell key={idx} fill={String(entry.fill || '#10b981')} />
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
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div>
          <span className="text-neutral-400">52W Low: </span>
          <span className="font-mono font-medium text-rose-400">
            {prefix}{low.toLocaleString('en-IN')}
          </span>
          {row.low_date ? <span className="text-neutral-500"> ({String(row.low_date)})</span> : null}
        </div>
        <div>
          <span className="text-neutral-400">Current: </span>
          <span className="font-mono font-semibold text-neutral-100">
            {prefix}{curr.toLocaleString('en-IN')}
          </span>
        </div>
        <div>
          <span className="text-neutral-400">52W High: </span>
          <span className="font-mono font-medium text-accent-400">
            {prefix}{high.toLocaleString('en-IN')}
          </span>
          {row.high_date ? <span className="text-neutral-500"> ({String(row.high_date)})</span> : null}
        </div>
      </div>

      <div className="relative h-2 w-full rounded bg-surface-800 border border-surface-700 overflow-hidden">
        <div
          className="h-full bg-accent-500"
          style={{ width: `${pos}%` }}
        />
      </div>

      <div className="flex flex-wrap justify-between gap-2 font-mono text-[11px] text-neutral-400">
        <span>Position: {pos.toFixed(1)}%</span>
        <span>From High: {String(row.from_52w_high_pct ?? 'N/A')}%</span>
        <span>From Low: +{String(row.from_52w_low_pct ?? 'N/A')}%</span>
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
            isGain ? 'text-accent-400' : 'text-rose-400'
          }`}
        >
          {title}
        </h5>
        <div className="overflow-x-auto rounded-md border border-surface-700 bg-surface-950">
          <table className="w-full text-left text-xs">
            <thead className="bg-surface-850 text-neutral-400">
              <tr>
                <th className="px-2.5 py-1.5 font-medium">Symbol</th>
                <th className="px-2.5 py-1.5 text-right font-medium">LTP (₹)</th>
                <th className="px-2.5 py-1.5 text-right font-medium">Prev (₹)</th>
                <th className="px-2.5 py-1.5 text-right font-medium">% Chg</th>
                <th className="px-2.5 py-1.5 text-right font-medium">Volume</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-800 font-mono">
              {rows.map((r, i) => {
                const ltp = r.ltp ?? r.close ?? '-'
                const prev = r.prev_price ?? r.prevClose ?? '-'
                const pct = Number(r.perChange ?? r.pct_change ?? 0)
                const qty = r.trade_quantity ?? r.volume ?? '-'
                return (
                  <tr key={i} className="hover:bg-surface-850/70">
                    <td className="px-2.5 py-1.5 font-sans font-medium text-neutral-100">{String(r.symbol || '')}</td>
                    <td className="px-2.5 py-1.5 text-right text-neutral-200">{String(ltp)}</td>
                    <td className="px-2.5 py-1.5 text-right text-neutral-400">{String(prev)}</td>
                    <td
                      className={`px-2.5 py-1.5 text-right font-semibold ${
                        pct >= 0 ? 'text-accent-400' : 'text-rose-400'
                      }`}
                    >
                      {pct >= 0 ? `+${pct.toFixed(2)}%` : `${pct.toFixed(2)}%`}
                    </td>
                    <td className="px-2.5 py-1.5 text-right text-neutral-300">{String(qty)}</td>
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
