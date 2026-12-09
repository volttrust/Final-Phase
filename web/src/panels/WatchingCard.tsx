import { Banner } from '@astryxdesign/core/Banner'
import { useTwin } from '../store'
import { S, patternLabel } from '../strings.en'
import type { Neighborhood } from '../types'

/** Pattern cards this neighborhood received from others: what travelled, and what did not. */
export function WatchingCard({ nb, neighborhoods }: { nb: Neighborhood; neighborhoods: Neighborhood[] }) {
  const patterns = useTwin((s) => s.patterns)
  const items = Object.entries(patterns).flatMap(([key, p]) =>
    p.broadcastFrom.filter((from) => from !== nb.id).map((from) => ({ key, from })),
  )
  if (!items.length) return null
  const label = (id: string) => neighborhoods.find((n) => n.id === id)?.label ?? id
  return (
    <div className="flex flex-col gap-2">
      {items.map(({ key, from }) => (
        <Banner
          key={`${key}-${from}`}
          status="info"
          title={S.badge.watching(patternLabel(key))}
          description={S.watchingFrom(label(from))}
          collapsible={false}
        />
      ))}
    </div>
  )
}
