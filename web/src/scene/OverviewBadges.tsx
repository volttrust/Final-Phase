import { Html } from '@react-three/drei'
import { useThree } from '@react-three/fiber'
import { useShallow } from 'zustand/react/shallow'
import { badgeFor, type Tone } from '../lib/badge'
import { upstreamLabel } from '../lib/format'
import { confirmedHere, decisionFor, useTwin, watchingKeys } from '../store'
import { S, patternLabel } from '../strings.en'
import type { Neighborhood, Run, UpstreamEvent } from '../types'
import { MOTION, REDUCED_MOTION } from '../theme'
import { BOARD } from './boardLayout'
import { neighborhoodOrigin } from './layout'

const TONE: Record<Tone, string> = {
  trusted: 'bg-confirmed',
  review: 'bg-true',
  confirmed: 'bg-flagged',
  watching: 'bg-true',
  event: 'bg-reported',
}

interface Props {
  neighborhoods: Neighborhood[]
  runsData: Record<string, Run | null>
  upstream: UpstreamEvent | null
  /** Off in a neighborhood's own view. They come back once the camera has nearly pulled back out. */
  shown: boolean
}

const ARRIVE_MS = MOTION.cameraSeconds * 1000 * 0.8

export function OverviewBadges({ neighborhoods, runsData, upstream, shown }: Props) {
  // fiber connects events after the first commit; an Html mounted before that sees its DOM target
  // change, re-creates its React root mid-render, and the old root's late unmount wipes the badge
  const connected = useThree((s) => Boolean(s.events.connected))
  if (!connected) return null
  return (
    <>
      {neighborhoods.map((nb, i) => {
        const [x, , z] = neighborhoodOrigin(i, neighborhoods.length)
        return (
          <Html key={nb.id} position={[x, BOARD.lift, z + 12]} center>
            {/* hidden, not just see-through, so a faded badge takes no clicks and leaves the accessibility tree */}
            <div
              style={{
                opacity: shown ? 1 : 0,
                visibility: shown ? 'visible' : 'hidden',
                transition: REDUCED_MOTION
                  ? 'none'
                  : shown
                    ? `opacity 300ms ease-out ${ARRIVE_MS}ms`
                    : 'opacity 150ms ease-in, visibility 0s linear 150ms',
              }}
            >
              <NeighborhoodBadge nb={nb} run={runsData[nb.id] ?? null} upstream={upstream} />
            </div>
          </Html>
        )
      })}
    </>
  )
}

function NeighborhoodBadge({
  nb,
  run,
  upstream,
}: {
  nb: Neighborhood
  run: Run | null
  upstream: UpstreamEvent | null
}) {
  const expand = useTwin((s) => s.expand)
  const runId = useTwin((s) => s.runs[nb.id]?.runId ?? null)
  const decided = useTwin((s) => (runId ? decisionFor(s, nb.id, runId) !== null : false))
  const confirmed = useTwin((s) => confirmedHere(s, nb.id))
  const watching = useTwin(useShallow((s) => watchingKeys(s, nb.id)))
  const upstreamOn = useTwin((s) => s.upstreamOn)
  const up = upstreamOn ? upstream?.neighborhoods[nb.id] : undefined
  const badge = badgeFor(nb, {
    newAlerts: run?.alerts.length ?? 0,
    decided,
    confirmedHere: confirmed,
    watching: watching.map(patternLabel),
    upstreamText: up ? upstreamLabel(up) : null,
  })
  const solar = nb.homes.filter((h) => h.hasPv).length
  return (
    <button
      type="button"
      onClick={() => expand(nb.id)}
      className="flex min-w-48 flex-col items-center gap-1 rounded-lg bg-white/95 px-3 py-2 text-navy shadow-md outline-none focus-visible:ring-2 focus-visible:ring-navy"
    >
      <span className="font-semibold">{nb.label}</span>
      <span className={`rounded-full px-2 py-0.5 text-xs ${TONE[badge.tone]}`}>{badge.text}</span>
      <span className="text-xs text-slate-500">{S.homes(nb.homes.length, solar)}</span>
    </button>
  )
}
