import type { ReactNode } from 'react'
import { cn } from '@/utils/cn'
import { Badge } from './Badge'
import type { DataOrigin } from '@/types'

export function ProgressBar({ value, max = 100, className }: { value: number; max?: number; className?: string }) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100))
  return <div className={cn('h-1.5 w-full overflow-hidden rounded-full bg-surface', className)}><div className="h-full rounded-full bg-brand" style={{ width: `${pct}%` }} /></div>
}
export const ConfidenceChip = ({ value }: { value: number | null | undefined }) =>
  value == null ? <Badge>confidence n/a</Badge> : <Badge tone="info" className="tabular-nums" >conf {(value * 100).toFixed(0)}% · uncalibrated</Badge>
export function OriginBanner({ origin }: { origin: DataOrigin }) {
  if (origin === 'live') return null
  return <div className="mb-4 rounded-lg border border-risk-medium/40 bg-risk-medium/10 px-3 py-2 text-xs text-risk-medium">Demonstration record — not produced by a live model run.</div>
}
export const Notice = ({ children, tone = 'info' }: { children: ReactNode; tone?: 'info' | 'warn' }) => (
  <div className={cn('rounded-lg border px-3 py-2 text-xs leading-relaxed', tone === 'warn' ? 'border-risk-medium/40 bg-risk-medium/10 text-risk-medium' : 'border-line bg-surface text-ink-2')}>{children}</div>
)
