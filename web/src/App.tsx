import { useEffect, useState } from 'react'
import { getNeighborhoods, getUpstreamEvent } from './api'
import { Twin } from './scene/Twin'
import { useTwin } from './store'
import type { Neighborhood, UpstreamEvent } from './types'
import { useRunsData } from './useRunsData'

export default function App() {
  const [neighborhoods, setNeighborhoods] = useState<Neighborhood[] | null>(null)
  const [upstream, setUpstream] = useState<UpstreamEvent | null>(null)
  const runs = useTwin((s) => s.runs)
  const runsData = useRunsData(runs)
  useEffect(() => {
    getNeighborhoods().then(setNeighborhoods)
    getUpstreamEvent().then(setUpstream)
  }, [])
  if (!neighborhoods) return null
  return (
    <main className="relative h-screen w-screen overflow-hidden font-sans text-navy">
      <Twin neighborhoods={neighborhoods} runsData={runsData} upstream={upstream} />
    </main>
  )
}
