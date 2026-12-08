import { useEffect, useState } from 'react'
import { NotConnectedError, type DateRange } from '@/services/api'
import { useApp } from '@/context/AppContext'

export type ResourceState<T> = { data: T | null; status: 'loading' | 'ready' | 'not_connected' | 'error'; error?: string }
const POLL_INTERVAL_MS = 3000

/** Loads data through services/api.ts. Re-runs on date-range change and on the top-bar refresh button. */
export function useResource<T>(
  fetcher: (range: DateRange) => Promise<T>,
  deps: unknown[] = [],
  shouldPoll?: (data: T) => boolean,
): ResourceState<T> {
  const { range, refreshKey } = useApp()
  const [state, setState] = useState<ResourceState<T>>({ data: null, status: 'loading' })
  useEffect(() => {
    let alive = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const load = (showLoading: boolean) => {
      if (showLoading) setState(s => ({ ...s, status: 'loading' }))
      fetcher(range)
        .then(data => {
          if (!alive) return
          setState({ data, status: 'ready' })
          if (shouldPoll?.(data)) timer = setTimeout(() => load(false), POLL_INTERVAL_MS)
        })
        .catch((e: Error) => alive && setState({ data: null, status: e instanceof NotConnectedError ? 'not_connected' : 'error', error: e.message }))
    }
    load(true)
    return () => { alive = false; if (timer) clearTimeout(timer) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [range.preset, range.from, range.to, refreshKey, ...deps, shouldPoll])
  return state
}
