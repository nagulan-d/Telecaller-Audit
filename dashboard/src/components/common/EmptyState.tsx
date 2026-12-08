import type { ReactNode } from 'react'
import { Inbox, PlugZap, AlertTriangle, Loader2 } from 'lucide-react'
import { cn } from '@/utils/cn'

type Kind = 'empty' | 'not_connected' | 'error' | 'loading'
const ICON = { empty: Inbox, not_connected: PlugZap, error: AlertTriangle, loading: Loader2 }

export function EmptyState({ kind = 'empty', title, description, action, compact, className }:
  { kind?: Kind; title: string; description?: string; action?: ReactNode; compact?: boolean; className?: string }) {
  const Icon = ICON[kind]
  return (
    <div className={cn('flex flex-col items-center justify-center text-center', compact ? 'gap-1.5 px-4 py-8' : 'gap-2 px-6 py-14', className)}>
      <span className={cn('flex h-10 w-10 items-center justify-center rounded-full border border-line bg-surface', kind === 'error' ? 'text-risk-high' : 'text-ink-3')}>
        <Icon size={18} className={kind === 'loading' ? 'animate-spin' : ''} />
      </span>
      <p className="text-sm font-medium text-ink-2">{title}</p>
      {description && <p className="max-w-md text-xs leading-relaxed text-ink-3">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}
