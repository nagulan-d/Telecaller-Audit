import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { SeriesPoint } from '@/types'
import { CHART_COLORS } from '@/config/ui'
import { EmptyState } from '@/components/common/EmptyState'

const axis = { stroke: '#6B7871', fontSize: 11, tickLine: false, axisLine: false } as const
const tip = { contentStyle: { background: '#151D1A', border: '1px solid #27342E', borderRadius: 8, fontSize: 12 }, labelStyle: { color: '#A1ADA6' }, itemStyle: { color: '#F3F7F4' }, cursor: { fill: 'rgba(16,185,129,.06)' } }
const none = <EmptyState compact title="No data for this period" />

export function TrendChart({ data, height = 230 }: { data: SeriesPoint[] | null | undefined; height?: number }) {
  if (!data?.length) return none
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ left: -18, right: 8, top: 8 }}>
        <defs><linearGradient id="g1" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#10B981" stopOpacity={0.3} /><stop offset="100%" stopColor="#10B981" stopOpacity={0} /></linearGradient></defs>
        <CartesianGrid stroke="#27342E" strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="label" {...axis} /><YAxis {...axis} /><Tooltip {...tip} />
        <Area type="monotone" dataKey="value" stroke="#10B981" strokeWidth={2} fill="url(#g1)" />
      </AreaChart>
    </ResponsiveContainer>
  )
}
export function BarsChart({ data, height = 230, color = '#10B981' }: { data: SeriesPoint[] | null | undefined; height?: number; color?: string }) {
  if (!data?.length) return none
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ left: -18, right: 8, top: 8 }}>
        <CartesianGrid stroke="#27342E" strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="label" {...axis} /><YAxis {...axis} /><Tooltip {...tip} />
        <Bar dataKey="value" fill={color} radius={[4, 4, 0, 0]} maxBarSize={36} />
      </BarChart>
    </ResponsiveContainer>
  )
}
export function DonutChart({ data, height = 230 }: { data: SeriesPoint[] | null | undefined; height?: number }) {
  if (!data?.length) return none
  return (
    <div className="flex items-center gap-4">
      <ResponsiveContainer width="55%" height={height}>
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="label" innerRadius="58%" outerRadius="85%" paddingAngle={2} stroke="none">
            {data.map((_, i) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}
          </Pie>
          <Tooltip {...tip} />
        </PieChart>
      </ResponsiveContainer>
      <ul className="space-y-1.5 text-xs">
        {data.map((d, i) => <li key={d.label} className="flex items-center gap-2 text-ink-2"><span className="h-2 w-2 rounded-full" style={{ background: CHART_COLORS[i % CHART_COLORS.length] }} />{d.label}<span className="ml-1 text-ink-3">{d.value}</span></li>)}
      </ul>
    </div>
  )
}
export function Sparkline({ values }: { values: number[] }) {
  if (!values || values.length < 2) return null
  return (
    <ResponsiveContainer width="100%" height={34}>
      <LineChart data={values.map((v, i) => ({ i, v }))}><Line type="monotone" dataKey="v" stroke="#34D399" strokeWidth={1.8} dot={false} /></LineChart>
    </ResponsiveContainer>
  )
}
