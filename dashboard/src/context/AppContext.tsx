import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import type { DateRange } from '@/services/api'
import { DEFAULT_CRITERIA, type CriterionDef } from '@/config/quality'
import { useLocalStorage } from '@/hooks/useLocalStorage'

interface Ctx {
  range: DateRange; setRange: (r: DateRange) => void
  refreshKey: number; refresh: () => void
  globalSearch: string; setGlobalSearch: (s: string) => void
  criteria: CriterionDef[]; setCriteria: (c: CriterionDef[]) => void
}
const AppCtx = createContext<Ctx | null>(null)
export const useApp = () => { const c = useContext(AppCtx); if (!c) throw new Error('AppProvider missing'); return c }

export function AppProvider({ children }: { children: ReactNode }) {
  const [range, setRange] = useState<DateRange>({ preset: '30d' })
  const [refreshKey, setRefreshKey] = useState(0)
  const [globalSearch, setGlobalSearch] = useState('')
  const [criteria, setCriteria] = useLocalStorage<CriterionDef[]>('callaudit.criteria', DEFAULT_CRITERIA)
  const refresh = useCallback(() => setRefreshKey(k => k + 1), [])
  const value = useMemo(() => ({ range, setRange, refreshKey, refresh, globalSearch, setGlobalSearch, criteria, setCriteria }),
    [range, refreshKey, refresh, globalSearch, criteria, setCriteria])
  return <AppCtx.Provider value={value}>{children}</AppCtx.Provider>
}
