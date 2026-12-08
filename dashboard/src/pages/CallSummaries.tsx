import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardHeader } from '@/components/common/Card'
import { ResourceGate } from '@/components/common/ResourceGate'
import { SearchInput, Select } from '@/components/common/Fields'
import { DataTable } from '@/components/tables/DataTable'
import { DateRangeSelect } from '@/components/layout/DateRangeSelect'
import { api } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { fmtDate } from '@/utils/format'

export default function CallSummaries() {
  const nav = useNavigate()
  const state = useResource(r => api.listSummaries(r))
  const [q, setQ] = useState(''), [out, setOut] = useState('')
  const rows = state.data ?? []
  const outcomes = Array.from(new Set(rows.map(r => r.outcome).filter((x): x is string => !!x)))
  return (
    <>
      <PageHeader title="Call Summaries" subtitle="Structured summaries: needs, objections, commitments, follow-ups and outcomes." actions={<DateRangeSelect />} />
      <Card><CardHeader title="Recent summaries" subtitle="Open a call → Summary tab for the full structured view" />
        <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-2"><SearchInput placeholder="Search summaries…" value={q} onChange={e => setQ(e.target.value)} />
          <Select aria-label="Outcome" value={out} onChange={e => setOut(e.target.value)}><option value="">All outcomes</option>{outcomes.map(o => <option key={o}>{o}</option>)}</Select></div>
        <ResourceGate state={state} what="summaries" isEmpty={d => !d.length} emptyTitle="No summaries yet">
          {() => <DataTable rows={rows.filter(r => (!q || (r.short + r.call_id).toLowerCase().includes(q.toLowerCase())) && (!out || r.outcome === out))} rowKey={r => r.call_id} onRowClick={r => nav(`/calls/${encodeURIComponent(r.call_id)}`)} columns={[
            { key: 'call_id', header: 'Call', sortValue: r => r.call_id, render: r => <span className="font-medium text-ink">{r.call_id}</span> },
            { key: 'short', header: 'Summary', render: r => <span className="line-clamp-2 max-w-xl">{r.short}</span> }, { key: 'outcome', header: 'Outcome', sortValue: r => r.outcome },
            { key: 'f', header: 'Follow-ups', sortValue: r => r.follow_ups, render: r => r.follow_ups }, { key: 'date', header: 'Date', sortValue: r => r.date, render: r => fmtDate(r.date) }]} />}
        </ResourceGate></Card>
    </>
  )
}
