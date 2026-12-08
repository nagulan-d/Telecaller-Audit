import type { ReactNode } from 'react'
import { cn } from '@/utils/cn'
import { SEVERITY_TONE, STATUS_LABEL, STATUS_TONE, REVIEW_LABEL, type Tone } from '@/config/ui'
import type { ProcessingStatus, ReviewStatus, Severity } from '@/types'

const TONES: Record<Tone, string> = {
  neutral: 'bg-surface text-ink-2 border-line',
  brand: 'bg-brand/10 text-brand-2 border-brand/30',
  critical: 'bg-risk-critical/10 text-risk-critical border-risk-critical/30',
  high: 'bg-risk-high/10 text-risk-high border-risk-high/30',
  medium: 'bg-risk-medium/10 text-risk-medium border-risk-medium/30',
  low: 'bg-risk-low/10 text-risk-low border-risk-low/30',
  info: 'bg-sky-500/10 text-sky-300 border-sky-500/30',
}
export function Badge({ tone = 'neutral', children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return <span className={cn('inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] font-medium', TONES[tone], className)}>{children}</span>
}
export const StatusBadge = ({ status }: { status: ProcessingStatus }) => (
  <Badge tone={STATUS_TONE[status]}>
    <span className={cn('h-1.5 w-1.5 rounded-full bg-current', (status === 'processing' || status === 'queued') && 'animate-pulse')} />
    {STATUS_LABEL[status]}
  </Badge>
)
export const SeverityBadge = ({ severity }: { severity: Severity | null }) =>
  severity ? <Badge tone={SEVERITY_TONE[severity]} className="capitalize">{severity}</Badge> : <span className="text-ink-3">—</span>
export const ReviewBadge = ({ status }: { status: ReviewStatus }) => <Badge tone={status === 'confirmed' ? 'brand' : status === 'dismissed' ? 'neutral' : 'info'}>{REVIEW_LABEL[status]}</Badge>
