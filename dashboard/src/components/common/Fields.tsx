import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from 'react'
import { Search } from 'lucide-react'
import { cn } from '@/utils/cn'

const base = 'rounded-lg border border-line bg-surface text-sm text-ink placeholder:text-ink-3 outline-none transition-colors focus:border-brand/60'
export const Input = ({ className, ...p }: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cn(base, 'h-9 px-3', className)} />
export function SearchInput({ className, ...p }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div className={cn('relative', className)}>
      <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" />
      <input {...p} type="search" className={cn(base, 'h-9 w-full pl-9 pr-3')} />
    </div>
  )
}
export function Select({ className, children, label, ...p }: SelectHTMLAttributes<HTMLSelectElement> & { label?: string }) {
  return (
    <label className="flex flex-col gap-1">
      {label && <span className="text-[11px] font-medium uppercase tracking-wide text-ink-3">{label}</span>}
      <select {...p} className={cn(base, 'h-9 px-2.5', className)}>{children}</select>
    </label>
  )
}
export const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="flex flex-col gap-1"><span className="text-[11px] font-medium uppercase tracking-wide text-ink-3">{label}</span>{children}</label>
)
