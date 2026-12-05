import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { AnimatePresence, MotionConfig } from 'motion/react'
import { getNeighborhoods, getTunisiaMap, getUpstreamEvent } from './api'
import { IntroOverlay } from './panels/IntroOverlay'
import { SidePanel } from './panels/SidePanel'
import { StegBanner } from './panels/StegBanner'
import { TopBar } from './panels/TopBar'
import { Twin } from './scene/Twin'
import { useTwin } from './store'
import { DASHBOARD_URL, S } from './strings.en'
import type { Neighborhood, TunisiaMap, UpstreamEvent } from './types'
import { useRunsData } from './useRunsData'

function hasWebgl(): boolean {
  try {
    const c = document.createElement('canvas')
    return Boolean(c.getContext('webgl2') ?? c.getContext('webgl'))
  } catch {
    return false
  }
}

export default function App() {
  const [neighborhoods, setNeighborhoods] = useState<Neighborhood[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [upstream, setUpstream] = useState<UpstreamEvent | null>(null)
  const [upstreamError, setUpstreamError] = useState<string | null>(null)
  const [map, setMap] = useState<TunisiaMap | null>(null)
  const webgl = useMemo(() => hasWebgl(), [])
  const runs = useTwin((s) => s.runs)
  const view = useTwin((s) => s.view)
  const stageMode = useTwin((s) => s.stageMode)
  const skipIntro = useTwin((s) => s.skipIntro)
  const runsData = useRunsData(runs)

  useEffect(() => {
    getNeighborhoods().then(setNeighborhoods, (e: unknown) =>
      setError(e instanceof Error ? e.message : String(e)),
    )
    getUpstreamEvent().then(setUpstream, (e: unknown) =>
      setUpstreamError(e instanceof Error ? e.message : String(e)),
    )
    // no map, no intro: the app starts in the overview
    getTunisiaMap().then((m) => (m ? setMap(m) : skipIntro()), skipIntro)
  }, [skipIntro])

  if (!webgl) {
    return (
      <Centered>
        <p>{S.noWebgl}</p>
        <a className="underline" href={DASHBOARD_URL}>
          {S.openDashboard}
        </a>
      </Centered>
    )
  }
  if (error) {
    return (
      <Centered>
        <p role="alert">{error}</p>
      </Centered>
    )
  }
  if (!neighborhoods) {
    return (
      <Centered>
        <p>{S.loading}</p>
      </Centered>
    )
  }
  const expanded =
    view.kind === 'expanded' ? (neighborhoods.find((n) => n.id === view.neighborhoodId) ?? null) : null

  return (
    <MotionConfig reducedMotion="user">
      <main
        className={`relative h-screen w-screen overflow-hidden font-sans text-navy ${stageMode ? 'text-lg' : 'text-sm'}`}
      >
        <Twin neighborhoods={neighborhoods} runsData={runsData} upstream={upstream} map={map} />
        <IntroOverlay source={map?.source ?? null} />
        <TopBar
          neighborhoods={neighborhoods}
          upstreamAvailable={upstream !== null}
          upstreamError={upstreamError}
          mapAvailable={map !== null}
        />
        <StegBanner total={neighborhoods.length} />
        <AnimatePresence>
          {expanded && (
            <SidePanel
              key={expanded.id}
              nb={expanded}
              run={runsData[expanded.id] ?? null}
              neighborhoods={neighborhoods}
            />
          )}
        </AnimatePresence>
      </main>
    </MotionConfig>
  )
}

function Centered({ children }: { children: ReactNode }) {
  return (
    <main className="flex h-screen flex-col items-center justify-center gap-2 font-sans text-navy">
      {children}
    </main>
  )
}
