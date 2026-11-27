import { Card, CardContent } from '@/components/ui/card'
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
    <Card className="border-true">
      <CardContent className="space-y-2 pt-4">
        {items.map(({ key, from }) => (
          <p key={`${key}-${from}`}>
            <span className="font-semibold">{S.badge.watching(patternLabel(key))}</span>
            <br />
            <span className="text-slate-600">{S.watchingFrom(label(from))}</span>
          </p>
        ))}
      </CardContent>
    </Card>
  )
}
