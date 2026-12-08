import type { ReactNode } from 'react'
import type { ResourceState } from '@/hooks/useResource'
import { EmptyState } from './EmptyState'

/** Renders children only when real data has arrived; otherwise an honest loading / not-connected / error / empty state. */
export function ResourceGate<T>({ state, children, isEmpty, emptyTitle = 'No data yet', emptyHint, compact, what = 'data' }:
  { state: ResourceState<T>; children: (data: T) => ReactNode; isEmpty?: (d: T) => boolean; emptyTitle?: string; emptyHint?: string; compact?: boolean; what?: string }) {
  if (state.status === 'loading') return <EmptyState kind="loading" title="Loading…" compact={compact} />
  if (state.status === 'not_connected')
    return <EmptyState kind="not_connected" compact={compact} title="Backend not connected" description={`No ${what} to show. Set VITE_API_BASE_URL to your FastAPI server and this section will fill with live results.`} />
  if (state.status === 'error') return <EmptyState kind="error" compact={compact} title="Could not load" description={state.error} />
  if (state.data == null || (isEmpty && isEmpty(state.data))) return <EmptyState compact={compact} title={emptyTitle} description={emptyHint} />
  return <>{children(state.data)}</>
}
