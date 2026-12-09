import { useEffect, useLayoutEffect, useRef, type RefObject } from 'react'
import { motion } from 'motion/react'
import { TriangleAlert } from 'lucide-react'
import { Badge } from '@astryxdesign/core/Badge'
import { Button } from '@astryxdesign/core/Button'
import { Step, Stepper } from '@astryxdesign/core/Stepper'
import { Heading } from '@astryxdesign/core/Heading'
import { Text } from '@astryxdesign/core/Text'
import { cn } from '@/lib/utils'
import { riseItem, staggerList } from '../lib/reveal'
import { activeStep } from '../lib/steps'
import { PANEL_WIDTH } from '../scene/layout'
import { useTwin } from '../store'
import { S } from '../strings.en'
import { MOTION, REDUCED_MOTION } from '../theme'
import type { Neighborhood, Run } from '../types'
import { AttackCard } from './AttackCard'
import { ResultCard } from './ResultCard'
import { SelectionCard } from './SelectionCard'
import { VoteCard } from './VoteCard'
import { WatchingCard } from './WatchingCard'

export function SidePanel({
  nb,
  run,
  neighborhoods,
}: {
  nb: Neighborhood
  run: Run | null
  neighborhoods: Neighborhood[]
}) {
  const stageMode = useTwin((s) => s.stageMode)
  const sel = useTwin((s) => s.selection[nb.id] ?? null)
  const runState = useTwin((s) => s.runs[nb.id] ?? null)
  const step = activeStep(sel, runState)
  const aside = useRef<HTMLElement>(null)
  const verdict = useRef<HTMLDivElement>(null)
  // another neighborhood starts at the top of its panel
  useLayoutEffect(() => {
    if (aside.current) aside.current.scrollTop = 0
  }, [nb.id])
  useScrollToVerdict(aside, verdict, nb.id, runState?.status ?? null, run !== null)

  return (
    <motion.aside
      ref={aside}
      aria-label={nb.label}
      initial={{ x: PANEL_WIDTH + 20 }}
      animate={{ x: 0 }}
      exit={{ x: PANEL_WIDTH + 20 }}
      transition={{ duration: MOTION.panelSeconds }}
      style={{ width: PANEL_WIDTH }}
      className={cn(
        'absolute right-0 bottom-0 top-14 z-10 overflow-y-auto border-l border-slate-200/80 bg-white/95 p-4 shadow-[-12px_0_32px_-16px_rgb(10_43_69/0.25)] backdrop-blur-md',
        stageMode ? 'text-lg' : 'text-sm',
      )}
    >
      {/* keyed: each neighborhood's sections start fresh, and rise in one after another while the camera glides over */}
      <motion.div
        key={nb.id}
        variants={staggerList}
        initial="hidden"
        animate="show"
        className="flex flex-col gap-4"
      >
        <motion.div variants={riseItem}>
          <PanelHeader nb={nb} />
        </motion.div>
        {/* empty:hidden: these callouts render nothing most of the time and must not leave a gap */}
        <motion.div variants={riseItem} className="empty:hidden">
          <WatchingCard nb={nb} neighborhoods={neighborhoods} />
        </motion.div>
        <motion.div variants={riseItem} className="empty:hidden">
          <VoteCard nb={nb} neighborhoods={neighborhoods} />
        </motion.div>
        <motion.div variants={riseItem}>
          <Stepper orientation="vertical" density="compact" activeStep={step} label={S.steps.label}>
            <Step step={0} label={S.steps.pick}>
              <div className="flex flex-col gap-3 pt-2">
                <SelectionCard nb={nb} />
              </div>
            </Step>
            <Step step={1} label={S.steps.attack}>
              <div className="flex flex-col gap-3 pt-2">
                <AttackCard nb={nb} />
              </div>
            </Step>
            <Step step={2} label={S.steps.verdict} description={step < 3 ? S.steps.waiting : undefined}>
              <div ref={verdict} className="pt-2">
                <ResultCard nb={nb} run={run} />
              </div>
            </Step>
          </Stepper>
        </motion.div>
      </motion.div>
    </motion.aside>
  )
}

function PanelHeader({ nb }: { nb: Neighborhood }) {
  const setMode = useTwin((s) => s.setMode)
  const solar = nb.homes.filter((h) => h.hasPv).length
  const review = nb.openAlerts > 0
  return (
    <header className="flex flex-col gap-1.5">
      <Heading level={2}>{nb.label}</Heading>
      <div className="flex flex-wrap items-center gap-2">
        <Text color="secondary">{S.homes(nb.homes.length, solar)}</Text>
        {review ? (
          // the console opens on this neighborhood: setMode reads the expanded view
          <Button
            size="sm"
            variant="secondary"
            tooltip={S.ops.openQueue}
            icon={<TriangleAlert className="size-4 text-amber-600" />}
            label={S.badge.toReview(nb.openAlerts)}
            onClick={() => setMode('operator')}
          />
        ) : (
          <Badge variant="success" label={S.badge.allTrusted} />
        )}
      </div>
    </header>
  )
}

/**
 * The verdict lands below the fold. When a run of the open neighborhood goes from running to done,
 * scroll its step to the top of the panel once the run's data has arrived (App loads it after the run is
 * done, and the panel is too short to scroll that far before); switching to a neighborhood whose run is
 * already done does not.
 */
function useScrollToVerdict(
  aside: RefObject<HTMLElement | null>,
  target: RefObject<HTMLElement | null>,
  nid: string,
  status: 'running' | 'done' | null,
  ready: boolean,
) {
  const last = useRef({ nid, status })
  const armed = useRef(false)
  useEffect(() => {
    const prev = last.current
    last.current = { nid, status }
    if (prev.nid !== nid || status !== 'done') armed.current = false
    else if (prev.status === 'running') armed.current = true
    if (!armed.current || !ready) return
    armed.current = false
    const a = aside.current
    const t = target.current
    if (!a || !t) return
    const top = t.getBoundingClientRect().top - a.getBoundingClientRect().top + a.scrollTop - 48 // keep the step label in view
    a.scrollTo({ top, behavior: REDUCED_MOTION ? 'auto' : 'smooth' })
  }, [aside, target, nid, status, ready])
}
