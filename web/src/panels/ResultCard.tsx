import { useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { band, flaggedMeters, pct, topAlert, valueAt } from '../lib/format'
import { useTwin } from '../store'
import { S } from '../strings.en'
import type { Neighborhood, Run } from '../types'
import { ReviewDrawer } from './ReviewDrawer'
import { VoltageChart } from './VoltageChart'

export function ResultCard({ nb, run }: { nb: Neighborhood; run: Run | null }) {
  const state = useTwin((s) => s.runs[nb.id] ?? null)
  const truth = useTwin((s) => s.truth)
  const [open, setOpen] = useState(false)
  if (!state || state.status !== 'done' || !run) return null

  const top = topAlert(run)
  if (!top) {
    return (
      <Card>
        <CardContent className="pt-4">{S.result.noAlert}</CardContent>
      </Card>
    )
  }
  const ex = run.explanations[top.alert_id]
  const flagged = flaggedMeters(run).size
  const routing = run.routing.find((r) => r.alert_id === top.alert_id)
  return (
    <Card>
      <CardHeader>
        <CardTitle>{S.result.title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="font-semibold">
          {ex?.headline ?? `${S.verdicts[top.verdict]} · ${pct(top.confidence)}`}
        </p>
        <div className="flex flex-wrap gap-1">
          {flagged > 0 && <Badge className="bg-flagged text-navy">{S.result.readingsToCheck(flagged)}</Badge>}
          <Badge variant="outline">
            {S.bands[band(top.confidence)]} {pct(top.confidence)}
          </Badge>
        </div>
        <div>
          <p className="uppercase tracking-wide text-slate-600">{S.result.whoDecides}</p>
          <p>
            {routing?.tier
              ? `${routing.tier} · ${routing.tier_description ?? ''}`
              : S.result.notRouted(routing?.error ?? S.result.noRouting)}
          </p>
        </div>
        {truth && <TruthValue run={run} />}
        <VoltageChart run={run} />
        <Button className="w-full" onClick={() => setOpen(true)}>
          {S.result.review}
        </Button>
        <ReviewDrawer open={open} onOpenChange={setOpen} nb={nb} run={run} alert={top} runId={state.runId} />
      </CardContent>
    </Card>
  )
}

/** The simulator's true voltage at the attacked home, half an hour into the attack. */
function TruthValue({ run }: { run: Run }) {
  const t = valueAt(run.true_series, run.meta.start, 2)
  const r = valueAt(run.reported_series, run.meta.start, 2)
  if (t === null || r === null) return null
  return (
    <div className="rounded-md bg-navy p-2 text-true">
      <p className="uppercase tracking-wide">{S.truth.title}</p>
      <p>{S.truth.value(t, r)}</p>
    </div>
  )
}
