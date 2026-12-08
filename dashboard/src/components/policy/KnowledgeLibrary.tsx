import { useRef, useState } from 'react'
import { FileUp } from 'lucide-react'
import { Card, CardHeader } from '@/components/common/Card'
import { Button } from '@/components/common/Button'
import { Select, SearchInput } from '@/components/common/Fields'
import { Notice } from '@/components/common/Misc'
import { ResourceGate } from '@/components/common/ResourceGate'
import { StatusBadge, Badge } from '@/components/common/Badge'
import { DataTable } from '@/components/tables/DataTable'
import { api, NotConnectedError } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { useApp } from '@/context/AppContext'
import { DOC_RULE, validateFile } from '@/utils/files'
import { fmtDate } from '@/utils/format'

export function KnowledgeLibrary() {
  const { refresh } = useApp()
  const state = useResource(() => api.listDocuments())
  const input = useRef<HTMLInputElement>(null)
  const [msg, setMsg] = useState<{ tone: 'info' | 'warn'; text: string } | null>(null)
  const [q, setQ] = useState(''), [cat, setCat] = useState('')

  const upload = async (files: FileList | null) => {
    if (!files?.length) return
    for (const f of Array.from(files)) {
      const e = validateFile(f, DOC_RULE)
      if (e) { setMsg({ tone: 'warn', text: `${f.name}: ${e}` }); continue }
      const fd = new FormData(); fd.append('file', f)
      try { await api.uploadDocument(fd); setMsg({ tone: 'info', text: `${f.name} uploaded; indexing started.` }); refresh() }
      catch (err) { setMsg({ tone: 'warn', text: err instanceof NotConnectedError ? `${f.name} passed validation, but the backend is not connected, so it was not uploaded or indexed.` : `${f.name}: ${(err as Error).message}` }) }
    }
  }
  const docs = state.data ?? []
  const cats = Array.from(new Set(docs.map(d => d.category)))
  return (
    <Card>
      <CardHeader title="Document library" subtitle="Policies, scripts and guidelines used as retrieval context" action={<>
        <Button variant="primary" size="sm" onClick={() => input.current?.click()}><FileUp size={14} /> Upload documents</Button>
        <input ref={input} type="file" multiple accept=".pdf,.docx,.txt,.md" className="hidden" onChange={e => { void upload(e.target.files); e.target.value = '' }} /></>} />
      {msg && <div className="border-b border-line p-3"><Notice tone={msg.tone}>{msg.text}</Notice></div>}
      <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-2"><SearchInput placeholder="Search documents…" value={q} onChange={e => setQ(e.target.value)} />
        <Select aria-label="Category" value={cat} onChange={e => setCat(e.target.value)}><option value="">All categories</option>{cats.map(c => <option key={c}>{c}</option>)}</Select></div>
      <ResourceGate state={state} what="documents" isEmpty={d => d.length === 0} emptyTitle="No documents uploaded" emptyHint="PDF, DOCX, TXT or MD. Documents are extracted, chunked, embedded and indexed by the backend.">
        {() => <DataTable rows={docs.filter(d => (!q || d.name.toLowerCase().includes(q.toLowerCase())) && (!cat || d.category === cat))} rowKey={d => d.document_id} emptyTitle="No documents match" columns={[
          { key: 'name', header: 'Document', sortValue: d => d.name, render: d => <span className="font-medium text-ink">{d.name}</span> },
          { key: 'type', header: 'Type', render: d => <Badge>{d.type}</Badge> }, { key: 'category', header: 'Category', sortValue: d => d.category },
          { key: 'pages', header: 'Pages', render: d => d.pages ?? '—' }, { key: 'status', header: 'Indexing', render: d => <StatusBadge status={d.status} /> },
          { key: 'at', header: 'Uploaded', sortValue: d => d.uploaded_at, render: d => fmtDate(d.uploaded_at) }]} />}
      </ResourceGate>
    </Card>
  )
}
