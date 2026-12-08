import { useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { Badge, ReviewBadge } from '@/components/common/Badge'
import { ConfidenceChip, Notice } from '@/components/common/Misc'
import { Button } from '@/components/common/Button'
import { api, NotConnectedError } from '@/services/api'
import { fmtTime } from '@/utils/format'
import { cn } from '@/utils/cn'
import type { Finding, ReviewStatus } from '@/types'

export function ReviewActions({ findingId, onChange }: { findingId: string; onChange?: (s: ReviewStatus) => void }) {
  const [msg, setMsg] = useState<string | null>(null)
  const set = async (s: ReviewStatus) => {
    try { await api.updateReview(findingId, s); onChange?.(s); setMsg(null) }
    catch (e) { setMsg(e instanceof NotConnectedError ? 'Backend not connected — review status was not saved.' : (e as Error).message) }
  }
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={() => set('in_review')}>Mark in review</Button>
        <Button size="sm" variant="primary" onClick={() => set('confirmed')}>Confirm finding</Button>
        <Button size="sm" onClick={() => set('dismissed')}>Dismiss</Button>
      </div>
      {msg && <Notice tone="warn">{msg}</Notice>}
    </div>
  )
}

export function FindingCard({ finding, label, onSeek }: { finding: Finding; label?: string; onSeek?: (t: number) => void }) {
  const [open, setOpen] = useState(false)
  const [review, setReview] = useState<ReviewStatus>(finding.review_status)
  return (
    <div className="rounded-lg border border-line bg-surface/50">
      <button className="flex w-full items-start gap-3 px-3.5 py-3 text-left" onClick={() => setOpen(o => !o)} aria-expanded={open}>
        <div className="min-w-0 flex-1">
          <p className="text-[11px] uppercase tracking-wide text-ink-3">{label ?? finding.category}</p>
          <p className="mt-0.5 text-sm font-medium text-ink">{finding.result}</p>
          <div className="mt-2 flex flex-wrap items-center gap-1.5"><ConfidenceChip value={finding.confidence} /><ReviewBadge status={review} />
            {finding.speaker_id && <Badge>{finding.speaker_id}</Badge>}</div>
        </div>
        <ChevronDown size={16} className={cn('mt-1 shrink-0 text-ink-3 transition-transform', open && 'rotate-180')} />
      </button>
      {open && (
        <div className="space-y-3 border-t border-line px-3.5 py-3 text-xs">
          {finding.evidence && <blockquote className="rounded-md border-l-2 border-brand/60 bg-card px-3 py-2 text-ink-2">“{finding.evidence}”</blockquote>}
          {finding.timestamp != null && (
            <p className="text-ink-3">At <button className="text-brand-2 hover:underline disabled:no-underline disabled:text-ink-2" disabled={!onSeek} onClick={() => onSeek?.(finding.timestamp!)}>{fmtTime(finding.timestamp)}</button>
              {finding.source?.model && <> · model {finding.source.model}{finding.source.version ? ` ${finding.source.version}` : ''}</>}</p>
          )}
          {finding.explanation && <p className="leading-relaxed text-ink-2">{finding.explanation}</p>}
          <p className="text-ink-3">A confidence score is not proof the finding is correct. Important findings need human review.</p>
          <ReviewActions findingId={finding.finding_id} onChange={setReview} />
        </div>
      )}
    </div>
  )
}
