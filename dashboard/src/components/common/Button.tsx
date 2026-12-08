import type { ButtonHTMLAttributes } from 'react'
import { cn } from '@/utils/cn'

type Variant = 'primary' | 'secondary' | 'ghost'
const V: Record<Variant, string> = {
  primary: 'bg-brand text-bg hover:bg-brand-2 disabled:bg-surface disabled:text-ink-3',
  secondary: 'border border-line bg-surface text-ink hover:border-brand/50 disabled:text-ink-3',
  ghost: 'text-ink-2 hover:bg-surface hover:text-ink disabled:text-ink-3',
}
export function Button({ variant = 'secondary', size = 'md', className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: 'sm' | 'md' }) {
  return <button {...p} className={cn('inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:cursor-not-allowed', size === 'sm' ? 'px-2.5 py-1.5 text-xs' : 'px-3.5 py-2 text-sm', V[variant], className)} />
}
