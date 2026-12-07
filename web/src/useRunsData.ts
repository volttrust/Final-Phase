import { useEffect, useState } from 'react'
import { getRun } from './api'
import type { RunState } from './store'
import type { Run } from './types'

/** The loaded run of every neighborhood whose attack has finished; null while running or idle. */
export function useRunsData(runs: Record<string, RunState | null>): Record<string, Run | null> {
  const [data, setData] = useState<Record<string, Run | null>>({})
  useEffect(() => {
    let live = true
    Promise.all(
      Object.entries(runs).map(
        async ([id, r]) => [id, r && r.status === 'done' ? await getRun(r.file) : null] as const,
      ),
    ).then((pairs) => {
      if (live) setData(Object.fromEntries(pairs))
    })
    return () => {
      live = false
    }
  }, [runs])
  return data
}
