import { Suspense, lazy, useEffect, useMemo, useState, type ReactNode } from 'react'
import { AnimatePresence, MotionConfig } from 'motion/react'
import { getNeighborhoods, getTunisCity, getUpstreamEvent } from './api'
import { IntroOverlay } from './panels/IntroOverlay'
import { OperatorConsole } from './panels/operator/OperatorConsole'
import { introStats } from './lib/introStats'

// loaded only for the intro, so the twin itself stays light
const GlobeIntro = lazy(() => import('./panels/GlobeIntro'))
import { SidePanel } from './panels/SidePanel'
import { StegBanner } from './panels/StegBanner'
import { TopBar } from './panels/TopBar'
import { Twin } from './scene/Twin'
import { useTwin } from './store'
import { DASHBOARD_URL, S } from './strings.en'
import type { Neighborhood, TunisCity, UpstreamEvent } from './types'
import { useRunsData } from './useRunsData'
import { ArcLoader } from './panels/ArcLoader'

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
  const [city, setCity] = useState<TunisCity | null>(null)
  const webgl = useMemo(() => hasWebgl(), [])
  const runs = useTwin((s) => s.runs)
  const view = useTwin((s) => s.view)
  const mode = useTwin((s) => s.mode)
  const stageMode = useTwin((s) => s.stageMode)
  const skipIntro = useTwin((s) => s.skipIntro)
  const intro = useTwin((s) => s.intro)
  const revealIntro = useTwin((s) => s.revealIntro)
  const runsData = useRunsData(runs)

  useEffect(() => {
    getNeighborhoods().then(setNeighborhoods, (e: unknown) =>
      setError(e instanceof Error ? e.message : String(e)),
    )
    getUpstreamEvent().then(setUpstream, (e: unknown) =>
      setUpstreamError(e instanceof Error ? e.message : String(e)),
    )
    getTunisCity().then(setCity, () => setCity(null)) // the districts still stand without the city
  }, [])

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
        <ArcLoader size="large" label={S.loading} />
      </Centered>
    )
  }
  const expanded =
    view.kind === 'expanded' ? (neighborhoods.find((n) => n.id === view.neighborhoodId) ?? null) : null

  return (
    <MotionConfig reducedMotion="user">
      {/* clip, not hidden: hidden still lets a script scroll it, and the panel's home list scrolls its first
          row into view while the panel is still off-screen, which slid the whole page (twin too) sideways */}
      <main
        className={`relative h-screen w-screen overflow-clip font-sans text-navy ${stageMode ? 'text-lg' : 'text-sm'}`}
      >
        <Twin neighborhoods={neighborhoods} runsData={runsData} upstream={upstream} city={city} />
        {intro !== 'done' && (
          <Suspense fallback={null}>
            {/* the first time the side panel is painted costs the browser about 0.2 s, and that stall
                jerked the camera on the first open; paint one copy now, unseen behind the globe */}
            {intro === 'playing' && (
              <div aria-hidden inert className="pointer-events-none">
                <SidePanel nb={neighborhoods[0]} run={null} neighborhoods={neighborhoods} />
              </div>
            )}
            <GlobeIntro stats={introStats(neighborhoods)} onReveal={revealIntro} onDone={skipIntro} />
          </Suspense>
        )}
        <IntroOverlay />
        {city && (
          <p className="pointer-events-none absolute bottom-1 left-2 z-10 text-[11px] text-slate-500">
            {city.attribution}
          </p>
        )}
        <TopBar
          neighborhoods={neighborhoods}
          upstreamAvailable={upstream !== null}
          upstreamError={upstreamError}
        />
        <StegBanner total={neighborhoods.length} />
        <AnimatePresence>
          {expanded && mode === 'twin' && (
            // one panel for every neighborhood: switching swaps its contents, it doesn't slide out and back
            <SidePanel
              key="panel"
              nb={expanded}
              run={runsData[expanded.id] ?? null}
              neighborhoods={neighborhoods}
            />
          )}
        </AnimatePresence>
        <AnimatePresence>
          {mode === 'operator' && <OperatorConsole key="console" neighborhoods={neighborhoods} />}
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
