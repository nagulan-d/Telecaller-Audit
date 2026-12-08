import { useState } from 'react'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { Button } from '@/components/common/Button'
import { SearchInput } from '@/components/common/Fields'
import { Badge } from '@/components/common/Badge'
import { EmptyState } from '@/components/common/EmptyState'
import { Notice } from '@/components/common/Misc'
import { ResourceGate } from '@/components/common/ResourceGate'
import { DataTable } from '@/components/tables/DataTable'
import { PipelineFlow } from '@/components/ai-intelligence/PipelineFlow'
import { KnowledgeLibrary } from '@/components/policy/KnowledgeLibrary'
import { RAG_PIPELINE } from '@/config/mechanisms'
import { MATCH_LABEL, MATCH_TONE } from '@/config/ui'
import { api, NotConnectedError } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { useNavigate } from 'react-router-dom'
import type { MatchStatus } from '@/types'

export default function PolicyIntelligence() {
  const nav = useNavigate()
  const matches = useResource(r => api.policyMatches(r))
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Awaited<ReturnType<typeof api.searchPolicies>> | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const search = async () => {
    try { setHits(await api.searchPolicies(q)); setMsg(null) }
    catch (e) { setHits(null); setMsg(e instanceof NotConnectedError ? 'Backend not connected — retrieval needs the vector index.' : (e as Error).message) }
  }
  return (
    <>
      <PageHeader title="Policy & Script Intelligence" subtitle="Retrieval-augmented policy and script matching with page and section citations." />
      <div className="space-y-5">
        <Card><CardHeader title="Knowledge retrieval pipeline" /><CardBody><PipelineFlow steps={RAG_PIPELINE} /></CardBody></Card>
        <KnowledgeLibrary />
        <Card><CardHeader title="Retrieval preview" subtitle="Test what the index returns for a question" />
          <CardBody className="space-y-3">
            <form className="flex gap-2" onSubmit={e => { e.preventDefault(); if (q.trim()) void search() }}><SearchInput className="flex-1" placeholder="e.g. mandatory disclosure before quoting price" value={q} onChange={e => setQ(e.target.value)} /><Button variant="primary" disabled={!q.trim()}>Retrieve</Button></form>
            {msg && <Notice tone="warn">{msg}</Notice>}
            {hits && (hits.length === 0 ? <EmptyState compact title="Nothing retrieved" /> : hits.map((h, i) => (
              <div key={i} className="rounded-lg border border-line bg-surface/50 p-3"><div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-ink-3"><span className="text-ink-2">{h.document_name}</span>{h.page != null && <span>p.{h.page}</span>}{h.section && <span>{h.section}</span>}{h.score != null && <Badge tone="info">similarity {h.score.toFixed(2)}</Badge>}</div><p className="text-sm text-ink-2">{h.text}</p></div>)))}
          </CardBody></Card>
        <Card><CardHeader title="Policy matching results" subtitle={`Statuses: ${Object.values(MATCH_LABEL).join(' · ')}`} />
          <ResourceGate state={matches} what="policy matches" isEmpty={d => d.length === 0} emptyTitle="No policy matches yet">
            {rows => <DataTable rows={rows} rowKey={r => r.finding_id} onRowClick={r => nav(`/calls/${encodeURIComponent(r.call_id)}`)} columns={[
              { key: 'call_id', header: 'Call', sortValue: r => r.call_id }, { key: 'doc', header: 'Document', render: r => `${r.document_name}${r.page != null ? ` · p.${r.page}` : ''}` },
              { key: 'req', header: 'Requirement', render: r => <span className="line-clamp-2 max-w-md">{r.requirement}</span> },
              { key: 'st', header: 'Match', render: r => <Badge tone={MATCH_TONE[r.status as MatchStatus]}>{MATCH_LABEL[r.status as MatchStatus]}</Badge> }]} />}
          </ResourceGate></Card>
      </div>
    </>
  )
}
