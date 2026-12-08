import { useState } from 'react'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { Button } from '@/components/common/Button'
import { Input } from '@/components/common/Fields'
import { Notice } from '@/components/common/Misc'
import { StatusBadge } from '@/components/common/Badge'
import { useApp } from '@/context/AppContext'
import { DEFAULT_CRITERIA } from '@/config/quality'
import { API_BASE, api, isBackendConfigured } from '@/services/api'
import type { ProcessingStatus } from '@/types'

export default function Settings() {
  const { criteria, setCriteria } = useApp()
  const [draft, setDraft] = useState(criteria)
  const [health, setHealth] = useState<{ s: ProcessingStatus; text: string } | null>(null)
  const sum = draft.reduce((a, c) => a + c.weight, 0)
  const valid = sum === 100 && draft.every(c => c.weight >= 0)
  const check = async () => {
    try { const r = await api.health(); setHealth({ s: 'completed', text: r.status }) }
    catch (e) { setHealth({ s: isBackendConfigured ? 'failed' : 'not_connected', text: (e as Error).message }) }
  }
  return (
    <>
      <PageHeader title="Settings" subtitle="Preferences are stored in this browser. There is no login in this prototype." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Quality scoring weights" subtitle="Must total 100%" />
          <CardBody className="space-y-3">
            {draft.map((c, i) => (
              <label key={c.id} className="flex items-center justify-between gap-3 text-sm"><span className="text-ink-2">{c.label}</span>
                <span className="flex items-center gap-1"><Input type="number" min={0} max={100} className="w-20 text-right" value={c.weight} onChange={e => setDraft(draft.map((x, j) => j === i ? { ...x, weight: Number(e.target.value) } : x))} /><span className="text-ink-3">%</span></span></label>))}
            <p className={`text-xs ${valid ? 'text-brand-2' : 'text-risk-high'}`}>Total: {sum}% {valid ? '' : '— must equal 100%'}</p>
            <div className="flex gap-2"><Button variant="primary" disabled={!valid} onClick={() => setCriteria(draft)}>Save weights</Button><Button onClick={() => { setDraft(DEFAULT_CRITERIA); setCriteria(DEFAULT_CRITERIA) }}>Reset to defaults</Button></div>
          </CardBody></Card>
        <Card><CardHeader title="Backend connection" />
          <CardBody className="space-y-3 text-sm">
            <p className="text-ink-2">API base URL: <code className="rounded bg-surface px-1.5 py-0.5 text-xs text-ink">{API_BASE || 'not set'}</code></p>
            <p className="text-xs text-ink-3">Set <code>VITE_API_BASE_URL</code> in a <code>.env</code> file and restart the dev server.</p>
            <Button onClick={check}>Test connection</Button>
            {health && <div className="flex items-center gap-2 text-xs"><StatusBadge status={health.s} /><span className="text-ink-3">{health.text}</span></div>}
            <Notice>Expected endpoints are listed in <code>src/services/api.ts</code>. Audio analysis uses <code>/api/audio-analysis/*</code>.</Notice>
          </CardBody></Card>
      </div>
    </>
  )
}
