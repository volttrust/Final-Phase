import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { getRun } from '../api'
import { attackDetail } from '../lib/format'
import { useTwin } from '../store'
import { ATTACK_GROUPS, S } from '../strings.en'
import { REDUCED_MOTION } from '../theme'
import type { Neighborhood, RunRef } from '../types'

export function AttackCard({ nb }: { nb: Neighborhood }) {
  const sel = useTwin((s) => s.selection[nb.id] ?? null)
  const run = useTwin((s) => s.runs[nb.id] ?? null)
  const startRun = useTwin((s) => s.startRun)
  const finishRun = useTwin((s) => s.finishRun)
  const cancelRun = useTwin((s) => s.cancelRun)
  const [chosenId, setChosenId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const available = nb.runs.filter((r) => r.meters.some((m) => sel?.ids.includes(m)))
  const chosen = available.find((r) => r.id === chosenId) ?? null // a new selection clears the choice
  const running = run?.status === 'running'

  async function inject(r: RunRef) {
    setError(null)
    startRun(nb.id, r.id, r.file)
    try {
      await getRun(r.file)
      // a short, honest pause: the result is recorded, not computed now
      window.setTimeout(() => finishRun(nb.id, r.id), REDUCED_MOTION ? 0 : 800)
    } catch (e) {
      cancelRun(nb.id, r.id)
      setError(e instanceof Error ? e.message : String(e)) // names the missing file
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{S.attack.title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-[length:inherit] text-slate-500">{S.attack.recordedNote}</p>
        {ATTACK_GROUPS.map((g) => (
          <div key={g.title}>
            <p className="text-[length:inherit] uppercase tracking-wide text-slate-500">{g.title}</p>
            <div className="mt-1 flex flex-wrap gap-1">
              {g.attacks.map((a) => {
                const r = available.find((x) => x.attack === a.id)
                return (
                  <Button
                    key={a.id}
                    size="sm"
                    variant={chosen && r && chosen.id === r.id ? 'default' : r ? 'secondary' : 'outline'}
                    aria-pressed={Boolean(chosen && r && chosen.id === r.id)}
                    disabled={!r || running}
                    title={r ? undefined : S.attack.notPreRun}
                    onClick={() => r && setChosenId(r.id)}
                  >
                    {a.label}
                    {r && <span className="opacity-70">{attackDetail(r)}</span>}
                  </Button>
                )
              })}
            </div>
          </div>
        ))}
        {sel && !available.length && <p className="text-slate-500">{S.attack.notPreRun}</p>}
        <Button className="w-full" disabled={!chosen || running} onClick={() => chosen && inject(chosen)}>
          {S.attack.inject}
        </Button>
        {running && (
          <p role="status" className="animate-pulse motion-reduce:animate-none">
            {S.attack.running}
          </p>
        )}
        {error && (
          <p role="alert" className="text-sm text-red-700">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
