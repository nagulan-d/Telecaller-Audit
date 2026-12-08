import { useNavigate } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { Card } from '@/components/common/Card'
import { StatusBadge } from '@/components/common/Badge'
import type { MechanismDef } from '@/config/mechanisms'
import type { MechanismStatus } from '@/types'
import { fmtDate } from '@/utils/format'

export function MechanismCard({ def, status }: { def: MechanismDef; status?: MechanismStatus }) {
  const nav = useNavigate()
  return (
    <Card className="flex flex-col gap-3 p-4 transition-colors hover:border-brand/40">
      <div className="flex items-start justify-between gap-2"><h4 className="text-sm font-semibold">{def.name}</h4><StatusBadge status={status?.status ?? 'not_connected'} /></div>
      <p className="text-xs leading-relaxed text-ink-3">{def.purpose}</p>
      <div className="mt-auto space-y-1 text-xs text-ink-2">
        <p><span className="text-ink-3">Last run:</span> {status?.last_run ? fmtDate(status.last_run) : '—'}</p>
        <p><span className="text-ink-3">Latest result:</span> {status?.indicator ?? '—'}</p>
      </div>
      <button onClick={() => nav(def.route)} className="inline-flex items-center gap-1 text-xs font-medium text-brand-2 hover:text-brand-3">View details <ArrowRight size={13} /></button>
    </Card>
  )
}
