import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { ResourceGate } from '@/components/common/ResourceGate'
import { Select } from '@/components/common/Fields'
import { Badge, ReviewBadge, SeverityBadge } from '@/components/common/Badge'
import { Button } from '@/components/common/Button'
import { Notice } from '@/components/common/Misc'
import { DataTable } from '@/components/tables/DataTable'
import { BarsChart } from '@/components/charts/Charts'
import { DateRangeSelect } from '@/components/layout/DateRangeSelect'
import { ReviewActions } from '@/components/ai-intelligence/FindingCard'
import { SEVERITIES } from '@/config/ui'
import { api } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { fmtTime } from '@/utils/format'

export default function RiskDetection() {
  const nav = useNavigate()
  const state = useResource(r => api.listRisks(r))
  const [sev, setSev] = useState(''), [cat, setCat] = useState(''), [sel, setSel] = useState<string | null>(null)
  const rows = state.data ?? []
  const filtered = rows.filter(r => (!sev || r.severity === sev) && (!cat || r.category === cat))
  const bySev = useMemo(() => SEVERITIES.map(s => ({ label: s, value: rows.filter(r => r.severity === s).length })), [rows])
  const byCat = useMemo(() => Array.from(new Set(rows.map(r => r.category))).map(c => ({ label: c, value: rows.filter(r => r.category === c).length })), [rows])
  const open = rows.find(r => r.finding_id === sel)
  return (
    <>
      <PageHeader title="Risk & Anomaly Detection" subtitle="Potential compliance, operational and conversational risks. Risks are separate from ordinary quality issues and always need human review." actions={<DateRangeSelect />} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Severity distribution" /><CardBody><ResourceGate state={state} compact what="risk findings" isEmpty={d => !d.length}>{() => <BarsChart data={bySev} />}</ResourceGate></CardBody></Card>
        <Card><CardHeader title="Risk categories" subtitle="Repeated patterns show up as taller bars" /><CardBody><ResourceGate state={state} compact what="risk findings" isEmpty={d => !d.length}>{() => <BarsChart data={byCat} color="#F97316" />}</ResourceGate></CardBody></Card>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1fr_380px]">
        <Card><CardHeader title="Review queue" />
          <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-2">
            <Select aria-label="Severity" value={sev} onChange={e => setSev(e.target.value)}><option value="">All severities</option>{SEVERITIES.map(s => <option key={s} value={s}>{s}</option>)}</Select>
            <Select aria-label="Category" value={cat} onChange={e => setCat(e.target.value)}><option value="">All categories</option>{Array.from(new Set(rows.map(r => r.category))).map(c => <option key={c}>{c}</option>)}</Select>
          </div>
          <ResourceGate state={state} what="risk findings" isEmpty={d => !d.length} emptyTitle="No risk findings" emptyHint="Alerts with severity, evidence and recommended review action will queue here.">
            {() => <DataTable rows={filtered} rowKey={r => r.finding_id} onRowClick={r => setSel(r.finding_id)} columns={[
              { key: 'sev', header: 'Severity', sortValue: r => SEVERITIES.indexOf(r.severity), render: r => <SeverityBadge severity={r.severity} /> },
              { key: 'cat', header: 'Category', render: r => <Badge>{r.category}</Badge> }, { key: 'call_id', header: 'Call', sortValue: r => r.call_id },
              { key: 'res', header: 'Finding', render: r => <span className="line-clamp-1 max-w-xs">{r.result}</span> }, { key: 'rv', header: 'Review', render: r => <ReviewBadge status={r.review_status} /> }]} />}
          </ResourceGate></Card>
        <Card className="h-fit"><CardHeader title="Investigation details" />
          <CardBody>{!open ? <p className="text-xs text-ink-3">Select a finding in the queue to see its evidence and take a review action.</p> : (
            <div className="space-y-3 text-sm">
              <div className="flex flex-wrap items-center gap-2"><SeverityBadge severity={open.severity} /><Badge>{open.category}</Badge></div>
              <p className="font-medium">{open.result}</p>
              {open.evidence && <blockquote className="rounded-md border-l-2 border-risk-high/60 bg-surface px-3 py-2 text-xs text-ink-2">“{open.evidence}”</blockquote>}
              {open.explanation && <p className="text-xs text-ink-2">{open.explanation}</p>}
              <dl className="grid grid-cols-2 gap-2 text-xs text-ink-3"><div><dt>Call</dt><dd className="text-ink-2">{open.call_id}</dd></div><div><dt>Timestamp</dt><dd className="text-ink-2">{fmtTime(open.timestamp)}</dd></div>
                <div><dt>Related policy</dt><dd className="text-ink-2">{open.policy_ref ?? '—'}</dd></div><div><dt>Confidence</dt><dd className="text-ink-2">{open.confidence != null ? `${(open.confidence * 100).toFixed(0)}% (uncalibrated)` : '—'}</dd></div></dl>
              {open.recommended_action && <p className="text-xs text-ink-2"><span className="text-ink-3">Recommended action: </span>{open.recommended_action}</p>}
              <ReviewActions findingId={open.finding_id} /><Button size="sm" onClick={() => nav(`/calls/${encodeURIComponent(open.call_id)}`)}>Open call workspace</Button>
            </div>)}</CardBody></Card>
      </div>
      <div className="mt-4"><Notice>Candidate detectors: Isolation Forest, LOF, One-Class SVM, Random Forest, XGBoost, autoencoders. Scores flag unusual patterns for review; they do not prove a violation.</Notice></div>
    </>
  )
}
