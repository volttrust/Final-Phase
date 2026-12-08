import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { getLiveStatus, getRun, injectLive, type LiveStatus } from '../api'
import { attackDetail } from '../lib/format'
import { useTwin } from '../store'
import { ATTACK_GROUPS, S } from '../strings.en'
import { REDUCED_MOTION } from '../theme'
import type { Neighborhood } from '../types'

const LIVE_POLL_MS = 3000

/** The live Arena's status, polled until it has loaded its year; null while it is not running. */
function useLiveStatus(): LiveStatus | null {
  const [status, setStatus] = useState<LiveStatus | null>(null)
  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    const poll = async () => {
      const s = await getLiveStatus()
      if (stopped) return
      setStatus(s)
      if (s && !s.ready && !s.error) timer = window.setTimeout(poll, LIVE_POLL_MS)
    }
    void poll()
    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [])
  return status
}

export function AttackCard({ nb }: { nb: Neighborhood }) {
  const sel = useTwin((s) => s.selection[nb.id] ?? null)
  const run = useTwin((s) => s.runs[nb.id] ?? null)
  const startRun = useTwin((s) => s.startRun)
  const finishRun = useTwin((s) => s.finishRun)
  const cancelRun = useTwin((s) => s.cancelRun)
  const live = useLiveStatus()
  const [chosenAttack, setChosenAttack] = useState<string | null>(null)
  const [liveRunning, setLiveRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const available = nb.runs.filter((r) => r.meters.some((m) => sel?.ids.includes(m)))
  const home = sel?.kind === 'home' ? sel.ids[0] : null
  const liveHere = Boolean(live?.ready && !live.error && live.neighborhood === nb.id)
  const recordedFor = (attack: string) => available.find((r) => r.attack === attack) ?? null
  const canLive = (attack: string) => Boolean(liveHere && home && live?.attacks.includes(attack))
  const chosen = chosenAttack && (canLive(chosenAttack) || recordedFor(chosenAttack)) ? chosenAttack : null // a new selection may clear it
  const running = run?.status === 'running'

  async function inject(attack: string) {
    setError(null)
    if (canLive(attack) && home) {
      const key = injectLive(nb.id, home, attack)
      setLiveRunning(true)
      startRun(nb.id, key, key)
      try {
        await getRun(key)
        finishRun(nb.id, key) // computed now: no pause needed
      } catch (e) {
        cancelRun(nb.id, key)
        setError(e instanceof Error ? e.message : String(e))
      } finally {
        setLiveRunning(false)
      }
      return
    }
    const r = recordedFor(attack)
    if (!r) return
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
        <p className="text-[length:inherit] text-slate-500">
          {liveHere ? S.attack.liveNote : S.attack.recordedNote}
        </p>
        {ATTACK_GROUPS.map((g) => (
          <div key={g.title}>
            <p className="text-[length:inherit] uppercase tracking-wide text-slate-500">{g.title}</p>
            <div className="mt-1 flex flex-wrap gap-1">
              {g.attacks.map((a) => {
                const r = recordedFor(a.id)
                const ok = canLive(a.id) || Boolean(r)
                const isChosen = chosen === a.id
                return (
                  <Button
                    key={a.id}
                    size="sm"
                    variant={isChosen ? 'default' : ok ? 'secondary' : 'outline'}
                    aria-pressed={isChosen}
                    disabled={!ok || running}
                    title={ok ? undefined : S.attack.notPreRun}
                    onClick={() => ok && setChosenAttack(a.id)}
                  >
                    {a.label}
                    {r && !canLive(a.id) && <span className="opacity-70">{attackDetail(r)}</span>}
                  </Button>
                )
              })}
            </div>
          </div>
        ))}
        {sel && !available.length && !(liveHere && home) && (
          <p className="text-slate-500">{S.attack.notPreRun}</p>
        )}
        <Button className="w-full" disabled={!chosen || running} onClick={() => chosen && inject(chosen)}>
          {S.attack.inject}
        </Button>
        {running && (
          <p role="status" className="animate-pulse motion-reduce:animate-none">
            {liveRunning ? S.attack.computing : S.attack.running}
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
