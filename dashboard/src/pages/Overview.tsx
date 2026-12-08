import { useNavigate } from 'react-router-dom'
import { Activity, AlertTriangle, ArrowDownRight, ArrowUpRight, Clock, Gauge, Heart, PhoneCall, ShieldCheck, type LucideIcon } from 'lucide-react'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { ResourceGate } from '@/components/common/ResourceGate'
import { SeverityBadge } from '@/components/common/Badge'
import { Notice } from '@/components/common/Misc'
import { DateRangeSelect } from '@/components/layout/DateRangeSelect'
import { BarsChart, DonutChart, Sparkline, TrendChart } from '@/components/charts/Charts'
import { MechanismCard } from '@/components/ai-intelligence/MechanismCard'
import { CallList } from '@/components/call-analysis/CallList'
import { MECHANISMS } from '@/config/mechanisms'
import { api, isBackendConfigured } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { fmtDate } from '@/utils/format'
import { cn } from '@/utils/cn'

const KPIS: { id: string; label: string; icon: LucideIcon }[] = [
  { id: 'total_calls', label: 'Total Calls Analysed', icon: PhoneCall },
  { id: 'avg_quality', label: 'Average Call Quality', icon: Gauge },
  { id: 'compliance_rate', label: 'Compliance Rate', icon: ShieldCheck },
  { id: 'satisfaction', label: 'Customer Satisfaction', icon: Heart },
  { id: 'risk_alerts', label: 'Risk Alerts', icon: AlertTriangle },
  { id: 'avg_processing_time', label: 'Avg Processing Time', icon: Clock },
]

export default function Overview() {
  const nav = useNavigate()
  const ov = useResource(r => api.overview(r))
  const mech = useResource(() => api.mechanismStatus())
  const kpi = (id: string) => ov.data?.kpis.find(k => k.id === id)

  return (
    <>
      <PageHeader title="AI Call Intelligence Overview" subtitle="Monitor call quality, customer conversations, AI insights and telecaller performance." actions={<DateRangeSelect />} />
      {!isBackendConfigured && <div className="mb-5"><Notice>No backend is connected, so there is nothing to display yet and no placeholder numbers are shown. Set <code className="text-ink">VITE_API_BASE_URL</code> to your FastAPI server to load live results.</Notice></div>}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-6">
        {KPIS.map(({ id, label, icon: Icon }) => {
          const k = kpi(id)
          const up = (k?.delta_pct ?? 0) >= 0
          return (
            <Card key={id} className="p-4">
              <div className="flex items-center justify-between text-ink-3"><span className="text-xs">{label}</span><Icon size={16} className="text-brand-2" /></div>
              <p className="mt-2 text-2xl font-semibold tabular-nums">{k?.value ?? '—'}</p>
              <p className={cn('mt-1 flex items-center gap-1 text-xs', k?.delta_pct == null ? 'text-ink-3' : up ? 'text-brand-2' : 'text-risk-high')}>
                {k?.delta_pct == null ? 'No comparison available' : <>{up ? <ArrowUpRight size={13} /> : <ArrowDownRight size={13} />}{Math.abs(k.delta_pct).toFixed(1)}% vs previous period</>}
              </p>
              <div className="mt-1 h-[34px]">{k && <Sparkline values={k.trend} />}</div>
            </Card>
          )
        })}
      </div>

      <div className="mt-5 grid gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Calls analysed over time" /><CardBody><ResourceGate state={ov} compact what="call analytics" isEmpty={d => !d.calls_over_time.length}>{d => <TrendChart data={d.calls_over_time} />}</ResourceGate></CardBody></Card>
        <Card><CardHeader title="Call outcomes" /><CardBody><ResourceGate state={ov} compact what="call analytics" isEmpty={d => !d.outcomes.length}>{d => <DonutChart data={d.outcomes} />}</ResourceGate></CardBody></Card>
        <Card><CardHeader title="Language distribution" /><CardBody><ResourceGate state={ov} compact what="call analytics" isEmpty={d => !d.languages.length}>{d => <BarsChart data={d.languages} />}</ResourceGate></CardBody></Card>
        <Card><CardHeader title="Quality score distribution" /><CardBody><ResourceGate state={ov} compact what="call analytics" isEmpty={d => !d.quality_distribution.length}>{d => <BarsChart data={d.quality_distribution} color="#34D399" />}</ResourceGate></CardBody></Card>
      </div>

      <h2 className="mb-3 mt-8 text-sm font-semibold text-ink-2">AI intelligence summary</h2>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {MECHANISMS.map(d => <MechanismCard key={d.id} def={d} status={mech.data?.find(s => s.id === d.id)} />)}
      </div>

      <div className="mt-8 grid gap-4 xl:grid-cols-[1fr_340px]">
        <CallList title="Recent call activity" pageSize={6} compact />
        <Card className="h-fit"><CardHeader title="Recent alerts" subtitle="Click to open the call" icon={<Activity size={16} />} />
          <ResourceGate state={ov} compact what="alerts" isEmpty={d => !d.alerts.length} emptyTitle="No alerts" emptyHint="Compliance alerts, risky statements, script deviations, contradictions and unresolved objections will appear here.">
            {d => <ul className="divide-y divide-line">{d.alerts.map(a => (
              <li key={a.alert_id}><button className="w-full px-4 py-3 text-left hover:bg-surface" onClick={() => nav(`/calls/${encodeURIComponent(a.call_id)}`)}>
                <div className="mb-1 flex items-center justify-between"><SeverityBadge severity={a.severity} /><span className="text-[10px] text-ink-3">{fmtDate(a.time)}</span></div>
                <p className="text-xs text-ink-2"><span className="text-ink-3">{a.kind} · {a.call_id} — </span>{a.message}</p></button></li>))}</ul>}
          </ResourceGate></Card>
      </div>
    </>
  )
}
