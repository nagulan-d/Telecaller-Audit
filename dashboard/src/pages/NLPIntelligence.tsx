import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { ResourceGate } from '@/components/common/ResourceGate'
import { Select, SearchInput } from '@/components/common/Fields'
import { Badge, ReviewBadge } from '@/components/common/Badge'
import { ConfidenceChip, Notice } from '@/components/common/Misc'
import { DataTable } from '@/components/tables/DataTable'
import { DateRangeSelect } from '@/components/layout/DateRangeSelect'
import { NLP_CAPABILITIES } from '@/config/nlp'
import { api } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { fmtTime } from '@/utils/format'

export default function NLPIntelligence() {
  const nav = useNavigate()
  const state = useResource(r => api.nlpFindings(r))
  const [cat, setCat] = useState(''), [minConf, setMinConf] = useState(''), [tc, setTc] = useState(''), [q, setQ] = useState('')
  const rows = state.data ?? []
  const counts = useMemo(() => Object.fromEntries(NLP_CAPABILITIES.map(c => [c.id, rows.filter(r => r.category === c.id).length])), [rows])
  const filtered = rows.filter(r => (!cat || r.category === cat) && (!minConf || (r.confidence ?? 0) >= Number(minConf)) && (!tc || r.telecaller === tc) &&
    (!q || [r.call_id, r.result, r.evidence ?? ''].some(v => v.toLowerCase().includes(q.toLowerCase()))))
  const label = (id: string) => NLP_CAPABILITIES.find(c => c.id === id)?.label ?? id
  return (
    <>
      <PageHeader title="NLP Intelligence" subtitle="Combined RoBERTa + DeBERTa contextual layer with classifiers, rules and LLM support — 14 capabilities reported separately." actions={<DateRangeSelect />} />
      <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
        {NLP_CAPABILITIES.map(c => (
          <button key={c.id} onClick={() => setCat(cat === c.id ? '' : c.id)} title={c.description}
            className={`rounded-xl border p-3 text-left transition-colors ${cat === c.id ? 'border-brand bg-brand/10' : 'border-line bg-card hover:border-brand/40'}`}>
            <p className="text-xs leading-snug text-ink-2">{c.label}</p><p className="mt-2 text-xl font-semibold tabular-nums">{state.status === 'ready' ? counts[c.id] : '—'}</p>
          </button>))}
      </div>
      <Card>
        <CardHeader title="Findings" subtitle="Confidence is a model score, not proof of correctness" />
        <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-2 lg:grid-cols-4">
          <SearchInput placeholder="Search call, result, evidence…" value={q} onChange={e => setQ(e.target.value)} />
          <Select aria-label="Detection type" value={cat} onChange={e => setCat(e.target.value)}><option value="">All detection types</option>{NLP_CAPABILITIES.map(c => <option key={c.id} value={c.id}>{c.label}</option>)}</Select>
          <Select aria-label="Confidence" value={minConf} onChange={e => setMinConf(e.target.value)}><option value="">Any confidence</option>{[0.5, 0.7, 0.9].map(v => <option key={v} value={v}>≥ {(v * 100).toFixed(0)}%</option>)}</Select>
          <Select aria-label="Telecaller" value={tc} onChange={e => setTc(e.target.value)}><option value="">All telecallers</option>{Array.from(new Set(rows.map(r => r.telecaller))).map(t => <option key={t}>{t}</option>)}</Select>
        </div>
        <ResourceGate state={state} what="NLP findings" isEmpty={d => d.length === 0} emptyTitle="No findings yet" emptyHint="Findings appear after calls pass through the NLP layer.">
          {() => <DataTable rows={filtered} rowKey={r => r.finding_id} pageSize={10} onRowClick={r => nav(`/calls/${encodeURIComponent(r.call_id)}`)} emptyTitle="No findings match these filters" columns={[
            { key: 'call', header: 'Call', sortValue: r => r.call_id, render: r => <span className="font-medium text-ink">{r.call_id}</span> },
            { key: 'cat', header: 'Capability', render: r => <Badge>{label(r.category)}</Badge> },
            { key: 'res', header: 'Result', render: r => <span className="text-ink">{r.result}</span> },
            { key: 'conf', header: 'Confidence', sortValue: r => r.confidence, render: r => <ConfidenceChip value={r.confidence} /> },
            { key: 'sp', header: 'Speaker', render: r => r.speaker_id ?? '—' },
            { key: 'ts', header: 'Time', render: r => fmtTime(r.timestamp) },
            { key: 'rv', header: 'Review', render: r => <ReviewBadge status={r.review_status} /> },
          ]} />}
        </ResourceGate>
      </Card>
      <div className="mt-4"><Notice>Do not read one capability from another: sentiment ≠ emotion ≠ satisfaction ≠ frustration; objection detection ≠ objection handling; script adherence ≠ compliance.</Notice></div>
    </>
  )
}
