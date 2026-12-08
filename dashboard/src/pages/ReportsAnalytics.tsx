import { useState } from 'react'
import { Download, Printer } from 'lucide-react'
import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody } from '@/components/common/Card'
import { Button } from '@/components/common/Button'
import { Notice } from '@/components/common/Misc'
import { DateRangeSelect } from '@/components/layout/DateRangeSelect'
import { api, NotConnectedError } from '@/services/api'
import { useApp } from '@/context/AppContext'
import { downloadCsv } from '@/utils/csv'

const REPORTS = [
  { id: 'call-volume', title: 'Call volume', desc: 'Calls analysed per day, language and campaign.' },
  { id: 'quality', title: 'Quality', desc: 'Criterion-level scores and trends.' },
  { id: 'compliance', title: 'Compliance', desc: 'Policy and script match outcomes.' },
  { id: 'sentiment', title: 'Customer sentiment', desc: 'Sentiment, satisfaction and frustration, kept separate.' },
  { id: 'risk', title: 'Risk', desc: 'Findings by severity, category and review status.' },
  { id: 'telecaller-performance', title: 'Telecaller performance', desc: 'Multi-call performance per telecaller.' },
]

export default function ReportsAnalytics() {
  const { range } = useApp()
  const [busy, setBusy] = useState<string | null>(null)
  const [msg, setMsg] = useState<{ id: string; text: string } | null>(null)
  const run = async (id: string, print = false) => {
    setBusy(id); setMsg(null)
    try {
      const rep = await api.report(id, range)
      if (!rep.rows.length) { setMsg({ id, text: 'The report is empty for this date range.' }); return }
      if (print) window.print(); else downloadCsv(`${id}-${range.preset}.csv`, rep.columns, rep.rows)
    } catch (e) { setMsg({ id, text: e instanceof NotConnectedError ? 'Backend not connected — there is no data to export.' : (e as Error).message }) }
    finally { setBusy(null) }
  }
  return (
    <>
      <PageHeader title="Reports & Analytics" subtitle="Export reports for the selected date range as CSV, or print them." actions={<DateRangeSelect />} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {REPORTS.map(r => (
          <Card key={r.id}><CardBody className="space-y-3"><div><h3 className="text-sm font-semibold">{r.title}</h3><p className="mt-1 text-xs text-ink-3">{r.desc}</p></div>
            <div className="flex gap-2"><Button size="sm" variant="primary" disabled={busy === r.id} onClick={() => run(r.id)}><Download size={14} /> Export CSV</Button><Button size="sm" disabled={busy === r.id} onClick={() => run(r.id, true)}><Printer size={14} /> Print</Button></div>
            {msg?.id === r.id && <Notice tone="warn">{msg.text}</Notice>}</CardBody></Card>))}
      </div>
    </>
  )
}
