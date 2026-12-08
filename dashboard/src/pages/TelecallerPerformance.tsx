import { useState } from 'react'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { ResourceGate } from '@/components/common/ResourceGate'
import { Notice } from '@/components/common/Misc'
import { DataTable } from '@/components/tables/DataTable'
import { Sparkline, BarsChart } from '@/components/charts/Charts'
import { DateRangeSelect } from '@/components/layout/DateRangeSelect'
import { api } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { fmtDuration } from '@/utils/format'

export default function TelecallerPerformance() {
  const state = useResource(r => api.listTelecallers(r))
  const [sel, setSel] = useState<string | null>(null)
  const rows = state.data ?? []
  const open = rows.find(r => r.id === sel)
  return (
    <>
      <PageHeader title="Telecaller Performance" subtitle="Trends across many calls, with coaching recommendations. A single call never defines a telecaller." actions={<DateRangeSelect />} />
      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <div className="space-y-4">
          <Card><CardHeader title="Quality comparison" /><CardBody><ResourceGate state={state} compact what="telecallers" isEmpty={d => !d.length}>{d => <BarsChart data={d.filter(t => t.avg_quality != null).map(t => ({ label: t.name, value: t.avg_quality! }))} />}</ResourceGate></CardBody></Card>
          <Card><CardHeader title="Team overview" />
            <ResourceGate state={state} what="telecallers" isEmpty={d => !d.length} emptyTitle="No telecaller data" emptyHint="Profiles appear once calls have been analysed.">
              {() => <DataTable rows={rows} rowKey={r => r.id} onRowClick={r => setSel(r.id)} columns={[
                { key: 'name', header: 'Telecaller', sortValue: r => r.name, render: r => <span className="font-medium text-ink">{r.name}</span> },
                { key: 'calls', header: 'Calls', sortValue: r => r.calls }, { key: 'q', header: 'Avg quality', sortValue: r => r.avg_quality, render: r => r.avg_quality?.toFixed(1) ?? '—' },
                { key: 'd', header: 'Avg duration', sortValue: r => r.avg_duration_s, render: r => fmtDuration(r.avg_duration_s) }, { key: 'tr', header: 'Trend', render: r => <div className="w-24"><Sparkline values={r.trend} /></div> }]} />}
            </ResourceGate></Card>
        </div>
        <Card className="h-fit"><CardHeader title="Telecaller profile" />
          <CardBody>{!open ? <p className="text-xs text-ink-3">Select a telecaller to see strengths, weaknesses and repeated issues.</p> : (
            <div className="space-y-3 text-sm"><p className="text-base font-semibold">{open.name}</p><p className="text-xs text-ink-3">{open.calls} calls analysed</p>
              <div><h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-3">Strengths</h4><ul className="list-disc space-y-0.5 pl-4 text-ink-2">{open.strengths.length ? open.strengths.map((s, i) => <li key={i}>{s}</li>) : <li className="list-none text-xs text-ink-3">None recorded</li>}</ul></div>
              <div><h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-3">Weaknesses / repeated issues</h4><ul className="list-disc space-y-0.5 pl-4 text-ink-2">{open.weaknesses.length ? open.weaknesses.map((s, i) => <li key={i}>{s}</li>) : <li className="list-none text-xs text-ink-3">None recorded</li>}</ul></div>
            </div>)}</CardBody></Card>
      </div>
      <div className="mt-4"><Notice>Voice and emotion measurements must not be used alone for disciplinary or employment decisions.</Notice></div>
    </>
  )
}
