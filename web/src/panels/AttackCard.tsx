import { useEffect, useState } from 'react'
import { Zap } from 'lucide-react'
import { Badge } from '@astryxdesign/core/Badge'
import { Button } from '@astryxdesign/core/Button'
import { ProgressBar } from '@astryxdesign/core/ProgressBar'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { Text } from '@astryxdesign/core/Text'
import { ToggleButton, ToggleButtonGroup } from '@astryxdesign/core/ToggleButton'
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

/** Step 2: pick an attack the selected home has a recorded run for (or any, when the live Arena runs). */
export function AttackCard({ nb }: { nb: Neighborhood }) {
  const sel = useTwin((s) => s.selection[nb.id] ?? null)
  const run = useTwin((s) => s.runs[nb.id] ?? null)
  const stageMode = useTwin((s) => s.stageMode)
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
    <>
      <div className="flex flex-col gap-1.5">
        <div>
          <Badge
            variant={liveHere ? 'success' : 'neutral'}
            label={liveHere ? S.attack.modeLive : S.attack.modeRecorded}
            icon={liveHere ? <StatusDot variant="success" isPulsing label={S.attack.modeLive} /> : undefined}
          />
        </div>
        <Text color="secondary">{liveHere ? S.attack.liveNote : S.attack.recordedNote}</Text>
        {!liveHere && !stageMode && <Text color="secondary">{S.attack.liveHint}</Text>}
        {!sel && <Text weight="medium">{S.attack.pickFirst}</Text>}
      </div>
      {ATTACK_GROUPS.map((g) => (
        <div key={g.title} className="flex flex-col gap-1.5">
          <Text type="supporting" color="secondary">
            {g.title}
          </Text>
          <ToggleButtonGroup
            label={g.title}
            type="single"
            size="sm"
            isDisabled={running}
            value={chosen && g.attacks.some((a) => a.id === chosen) ? chosen : null}
            onChange={(v) => {
              if (typeof v === 'string') setChosenAttack(v)
            }}
          >
            {g.attacks.map((a) => {
              const r = recordedFor(a.id)
              const ok = canLive(a.id) || Boolean(r)
              return (
                <ToggleButton
                  key={a.id}
                  value={a.id}
                  label={a.label}
                  isDisabled={!ok}
                  tooltip={ok ? undefined : S.attack.notPreRun}
                >
                  {a.label}
                  {r && !canLive(a.id) && (
                    <Text type="supporting" color="secondary">
                      {' '}
                      {attackDetail(r)}
                    </Text>
                  )}
                </ToggleButton>
              )
            })}
          </ToggleButtonGroup>
        </div>
      ))}
      {sel && !available.length && !(liveHere && home) && <Text color="secondary">{S.attack.notPreRun}</Text>}
      <Button
        variant="primary"
        size="lg"
        width="100%"
        icon={<Zap className="size-4" />}
        label={S.attack.inject}
        isDisabled={!chosen || running}
        onClick={() => {
          if (chosen) void inject(chosen)
        }}
      />
      {/* one status region only (no Button isLoading): the e2e suite reads it with getByRole('status') */}
      {running && (
        <div role="status">
          <ProgressBar isIndeterminate label={liveRunning ? S.attack.computing : S.attack.running} />
        </div>
      )}
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
    </>
  )
}
