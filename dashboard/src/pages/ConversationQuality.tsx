import { useNavigate } from 'react-router-dom'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { ResourceGate } from '@/components/common/ResourceGate'
import { ProgressBar, Notice } from '@/components/common/Misc'
import { DataTable } from '@/components/tables/DataTable'
import { TrendChart } from '@/components/charts/Charts'
import { DateRangeSelect } from '@/components/layout/DateRangeSelect'
import { api } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { useApp } from '@/context/AppContext'
import type { CallRow } from '@/types'

export default function ConversationQuality() {
  const nav = useNavigate()
  const { criteria } = useApp()
  const state = useResource(r => api.qualityOverview(r))
  const cols = [{ key: 'id', header: 'Call', render: (r: CallRow) => <span className="font-medium text-ink">{r.call_id}</span> }, { key: 't', header: 'Telecaller', render: (r: CallRow) => r.telecaller }, { key: 'q', header: 'Quality', sortValue: (r: CallRow) => r.quality, render: (r: CallRow) => r.quality?.toFixed(0) ?? '—' }]
  return (
    <>
      <PageHeader title="Conversation Quality" subtitle="Weighted, evidence-backed evaluation. Weights are configurable in Settings." actions={<DateRangeSelect />} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card><CardHeader title="Average quality score" /><CardBody><ResourceGate state={state} compact what="quality data" isEmpty={d => d.average == null}>{d => <p className="text-4xl font-semibold tabular-nums text-brand-2">{d.average!.toFixed(1)}</p>}</ResourceGate></CardBody></Card>
        <Card className="lg:col-span-2"><CardHeader title="Quality trend" /><CardBody><ResourceGate state={state} compact what="quality data" isEmpty={d => !d.trend.length}>{d => <TrendChart data={d.trend} height={180} />}</ResourceGate></CardBody></Card>
      </div>
      <Card className="mt-4"><CardHeader title="Criterion breakdown" subtitle="Current weights from Settings; averages from the backend" />
        <CardBody className="space-y-4">
          {criteria.map(c => { const avg = state.data?.by_criterion.find(b => b.id === c.id)?.avg
            return <div key={c.id}><div className="mb-1 flex justify-between text-sm"><span className="text-ink-2">{c.label} <span className="text-ink-3">· weight {c.weight}%</span></span><span className="tabular-nums">{avg != null ? avg.toFixed(1) : '—'}</span></div><ProgressBar value={avg ?? 0} /></div> })}
        </CardBody></Card>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Low-scoring calls" /><ResourceGate state={state} compact what="calls" isEmpty={d => !d.low.length}>{d => <DataTable columns={cols} rows={d.low} rowKey={r => r.call_id} pageSize={5} onRowClick={r => nav(`/calls/${encodeURIComponent(r.call_id)}`)} />}</ResourceGate></Card>
        <Card><CardHeader title="High-performing calls" /><ResourceGate state={state} compact what="calls" isEmpty={d => !d.high.length}>{d => <DataTable columns={cols} rows={d.high} rowKey={r => r.call_id} pageSize={5} onRowClick={r => nav(`/calls/${encodeURIComponent(r.call_id)}`)} />}</ResourceGate></Card>
      </div>
      <div className="mt-4"><Notice>A low quality score is not a risk or a violation. Risk findings live in Risk & Anomaly Detection.</Notice></div>
    </>
  )
}
