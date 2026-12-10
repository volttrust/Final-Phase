import { useState } from 'react'
import { motion } from 'motion/react'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { ProgressBar } from '@astryxdesign/core/ProgressBar'
import { Text } from '@astryxdesign/core/Text'
import { band, flaggedMeters, pct, topAlert, valueAt } from '../lib/format'
import { riseItem, staggerList } from '../lib/reveal'
import { useArrive } from '../lib/useArrive'
import { useTwin } from '../store'
import { S } from '../strings.en'
import { EASE, MOTION, REDUCED_MOTION } from '../theme'
import type { Neighborhood, Run, Verdict } from '../types'
import { ReviewDrawer } from './ReviewDrawer'
import { VoltageChart } from './VoltageChart'

// a lying meter is the alarm; a grid event is the network doing its job
const VERDICT_STATUS: Record<Verdict, 'info' | 'warning' | 'error'> = {
  grid_event: 'info',
  equipment_fault: 'warning',
  data_quality: 'error',
}

/** Step 3: what VoltTrust decided, revealed in reading order. */
export function ResultCard({ nb, run }: { nb: Neighborhood; run: Run | null }) {
  const state = useTwin((s) => s.runs[nb.id] ?? null)
  const truth = useTwin((s) => s.truth)
  const [open, setOpen] = useState(false)
  if (!state || state.status !== 'done' || !run) return null

  const top = topAlert(run)
  if (!top) return <Banner status="success" title={S.result.noAlert} collapsible={false} />
  const ex = run.explanations[top.alert_id]
  const flagged = flaggedMeters(run).size
  const routing = run.routing.find((r) => r.alert_id === top.alert_id)
  return (
    <motion.div variants={staggerList} initial="hidden" animate="show" className="flex flex-col gap-4">
      <motion.div variants={riseItem}>
        <Banner
          status={VERDICT_STATUS[top.verdict]}
          title={ex?.headline ?? `${S.verdicts[top.verdict]} · ${pct(top.confidence)}`}
          description={S.verdicts[top.verdict]}
          collapsible={false}
          endContent={
            flagged > 0 ? <Badge variant="error" label={S.result.readingsToCheck(flagged)} /> : undefined
          }
        />
      </motion.div>
      <motion.div variants={riseItem}>
        <ConfidenceMeter confidence={top.confidence} />
      </motion.div>
      <motion.div variants={riseItem} className="flex flex-col gap-1">
        <Text type="supporting" color="secondary">
          {S.result.whoDecides}
        </Text>
        {routing?.tier ? (
          <span className="flex items-center gap-1.5">
            <Badge variant="info" label={routing.tier} />
            <Text>{routing.tier_description}</Text>
          </span>
        ) : (
          <Text>{S.result.notRouted(routing?.error ?? S.result.noRouting)}</Text>
        )}
      </motion.div>
      {truth && (
        <motion.div variants={riseItem}>
          <TruthValue run={run} />
        </motion.div>
      )}
      <motion.div variants={riseItem}>
        {/* time runs left to right: wiping the chart in that way shows the attack as the wipe passes it */}
        <motion.div
          initial={{ clipPath: REDUCED_MOTION ? 'inset(0 0% 0 0)' : 'inset(0 100% 0 0)' }}
          animate={{ clipPath: 'inset(0 0% 0 0)' }}
          transition={{ duration: MOTION.revealSeconds, ease: EASE.move, delay: 0.25 }}
        >
          <VoltageChart run={run} />
        </motion.div>
      </motion.div>
      <motion.div variants={riseItem}>
        <Button
          variant="primary"
          size="lg"
          width="100%"
          label={S.result.review}
          onClick={() => setOpen(true)}
        />
      </motion.div>
      <ReviewDrawer open={open} onOpenChange={setOpen} nb={nb} run={run} alert={top} runId={state.runId} />
    </motion.div>
  )
}

/** How sure VoltTrust is, as a bar that fills when the verdict arrives. */
function ConfidenceMeter({ confidence }: { confidence: number }) {
  const shown = useArrive(confidence * 100)
  return (
    <ProgressBar
      label={S.result.confidence}
      value={shown}
      hasValueLabel
      formatValueLabel={() => `${S.bands[band(confidence)]} ${pct(confidence)}`}
    />
  )
}

/** The simulator's true voltage at the attacked home, half an hour into the attack. */
function TruthValue({ run }: { run: Run }) {
  const t = valueAt(run.true_series, run.meta.start, 2)
  const r = valueAt(run.reported_series, run.meta.start, 2)
  if (t === null || r === null) return null
  return (
    // on the children: the Astryx reset colours every <p> itself, which beats a colour inherited from here
    <div className="rounded-md bg-navy p-2 *:text-true">
      <p className="tracking-wide uppercase">{S.truth.title}</p>
      <p>{S.truth.value(t, r)}</p>
    </div>
  )
}
