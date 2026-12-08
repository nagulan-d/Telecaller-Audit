import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Trash2 } from 'lucide-react'
import { Card, CardHeader } from '@/components/common/Card'
import { SearchInput, Select } from '@/components/common/Fields'
import { ResourceGate } from '@/components/common/ResourceGate'
import { SeverityBadge, StatusBadge } from '@/components/common/Badge'
import { Button } from '@/components/common/Button'
import { Notice } from '@/components/common/Misc'
import { DataTable, type Column } from '@/components/tables/DataTable'
import { api } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { useApp } from '@/context/AppContext'
import { SEVERITIES, STATUS_LABEL } from '@/config/ui'
import { fmtDate, fmtDuration } from '@/utils/format'
import type { CallRow, ProcessingStatus } from '@/types'

const uniq = (a: (string | null)[]) => Array.from(new Set(a.filter((x): x is string => !!x))).sort()
const hasProcessingCalls = (rows: CallRow[]) => rows.some(row => row.status === 'processing')

export function CallList({ title = 'Calls', pageSize = 8, compact = false }: { title?: string; pageSize?: number; compact?: boolean }) {
  const nav = useNavigate()
  const { refresh } = useApp()
  const [removingCallId, setRemovingCallId] = useState<string | null>(null)
  const [removeError, setRemoveError] = useState<string | null>(null)
  const state = useResource(r => api.listCalls(r), [], hasProcessingCalls)
  const removeCall = async (row: CallRow) => {
    if (!window.confirm(`Permanently remove call "${row.call_id}", its recording, and all audit results? This cannot be undone.`)) return
    setRemovingCallId(row.call_id)
    setRemoveError(null)
    try {
      await api.deleteCall(row.call_id)
      refresh()
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Unexpected error'
      setRemoveError(`Could not remove call ${row.call_id}: ${message}`)
    } finally {
      setRemovingCallId(null)
    }
  }
  const cols: Column<CallRow>[] = [
    { key: 'call_id', header: 'Call ID', sortValue: r => r.call_id, render: r => <span className="font-medium text-ink">{r.call_id}</span> },
    { key: 'recording_name', header: 'Recording', className: compact ? 'hidden' : '', render: r => <span className="max-w-[160px] truncate">{r.recording_name}</span> },
    { key: 'telecaller', header: 'Telecaller', sortValue: r => r.telecaller },
    { key: 'customer', header: 'Customer', sortValue: r => r.customer },
    { key: 'duration', header: 'Duration', sortValue: r => r.duration_s, render: r => fmtDuration(r.duration_s) },
    { key: 'date', header: 'Date', className: compact ? 'hidden' : '', sortValue: r => r.date, render: r => fmtDate(r.date) },
    { key: 'language', header: 'Language', sortValue: r => r.language },
    { key: 'quality', header: 'Quality', sortValue: r => r.quality, render: r => r.quality == null ? '—' : <span className="tabular-nums">{r.quality.toFixed(0)}</span> },
    { key: 'risk', header: 'Risk', sortValue: r => (r.risk ? SEVERITIES.indexOf(r.risk) : 99), render: r => <SeverityBadge severity={r.risk} /> },
    { key: 'status', header: 'Status', render: r => <StatusBadge status={r.status} /> },
    { key: 'action', header: '', render: r => (
      <div className="flex items-center gap-2">
        <Button size="sm" onClick={e => { e.stopPropagation(); nav(`/calls/${encodeURIComponent(r.call_id)}`) }}>View analysis</Button>
        <Button
          variant="ghost"
          size="sm"
          className="text-risk-critical hover:bg-risk-critical/10"
          aria-label={`Remove call ${r.call_id}`}
          title={r.status === 'processing' ? 'Wait for processing to finish before removing this call' : 'Remove this call and its recording'}
          disabled={r.status === 'processing' || removingCallId === r.call_id}
          onClick={e => { e.stopPropagation(); void removeCall(r) }}
        >
          <Trash2 size={14} />{removingCallId === r.call_id ? 'Removing…' : 'Remove'}
        </Button>
      </div>
    ) },
  ]
  return (
    <Card>
      <CardHeader title={title} subtitle="Click a row to open its full analysis workspace" />
      <ResourceGate state={state} what="calls" isEmpty={d => d.length === 0} emptyTitle="No calls yet" emptyHint="Upload a recording. Analysed calls will be listed here.">
        {rows => <CallListBody rows={rows} cols={cols} pageSize={pageSize} removeError={removeError} />}
      </ResourceGate>
    </Card>
  )
}

function CallListBody({ rows, cols, pageSize, removeError }: { rows: CallRow[]; cols: Column<CallRow>[]; pageSize: number; removeError: string | null }) {
  const { globalSearch, setGlobalSearch } = useApp()
  const nav = useNavigate()
  const [tc, setTc] = useState(''), [lang, setLang] = useState(''), [st, setSt] = useState(''), [risk, setRisk] = useState(''), [minQ, setMinQ] = useState('')
  const filtered = useMemo(() => {
    const q = globalSearch.trim().toLowerCase()
    return rows.filter(r =>
      (!q || [r.call_id, r.telecaller, r.customer, r.recording_name].some(v => (v ?? '').toLowerCase().includes(q))) &&
      (!tc || r.telecaller === tc) && (!lang || r.language === lang) && (!st || r.status === st) && (!risk || r.risk === risk) &&
      (!minQ || (r.quality ?? -1) >= Number(minQ)))
  }, [rows, globalSearch, tc, lang, st, risk, minQ])
  return (
    <>
      {removeError && <div className="px-4 pt-4"><Notice tone="warn">{removeError}</Notice></div>}
      <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-2 lg:grid-cols-6">
        <SearchInput className="lg:col-span-2" placeholder="Search call, telecaller, customer…" value={globalSearch} onChange={e => setGlobalSearch(e.target.value)} />
        <Select aria-label="Telecaller" value={tc} onChange={e => setTc(e.target.value)}><option value="">All telecallers</option>{uniq(rows.map(r => r.telecaller)).map(x => <option key={x}>{x}</option>)}</Select>
        <Select aria-label="Language" value={lang} onChange={e => setLang(e.target.value)}><option value="">All languages</option>{uniq(rows.map(r => r.language)).map(x => <option key={x}>{x}</option>)}</Select>
        <Select aria-label="Status" value={st} onChange={e => setSt(e.target.value)}><option value="">All statuses</option>{(Object.keys(STATUS_LABEL) as ProcessingStatus[]).map(x => <option key={x} value={x}>{STATUS_LABEL[x]}</option>)}</Select>
        <Select aria-label="Risk" value={risk} onChange={e => setRisk(e.target.value)}><option value="">All risk levels</option>{SEVERITIES.map(x => <option key={x} value={x}>{x}</option>)}</Select>
        <Select aria-label="Minimum quality" value={minQ} onChange={e => setMinQ(e.target.value)}><option value="">Any quality</option>{[50, 60, 70, 80, 90].map(x => <option key={x} value={x}>Quality ≥ {x}</option>)}</Select>
      </div>
      <DataTable columns={cols} rows={filtered} rowKey={r => r.call_id} pageSize={pageSize} onRowClick={r => nav(`/calls/${encodeURIComponent(r.call_id)}`)} emptyTitle="No calls match these filters" />
    </>
  )
}
