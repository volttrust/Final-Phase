import { useLayoutEffect, useRef } from 'react'
import { motion } from 'motion/react'
import { PANEL_WIDTH } from '../scene/layout'
import { useTwin } from '../store'
import { MOTION } from '../theme'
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
  const aside = useRef<HTMLElement>(null)
  // another neighborhood starts at the top of its panel
  useLayoutEffect(() => {
    if (aside.current) aside.current.scrollTop = 0
  }, [nb.id])
  return (
    <motion.aside
      ref={aside}
      aria-label={nb.label}
      initial={{ x: PANEL_WIDTH + 20 }}
      animate={{ x: 0 }}
      exit={{ x: PANEL_WIDTH + 20 }}
      transition={{ duration: MOTION.panelSeconds }}
      style={{ width: PANEL_WIDTH }}
      className={`absolute bottom-0 right-0 top-14 z-10 overflow-y-auto border-l border-slate-200 bg-white p-3 ${stageMode ? 'text-lg' : 'text-sm'}`}
    >
      {/* keyed: each neighborhood's cards start fresh, and fade in while the camera glides over */}
      <motion.div
        key={nb.id}
        className="space-y-3"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: MOTION.panelSeconds }}
      >
        <WatchingCard nb={nb} neighborhoods={neighborhoods} />
        <SelectionCard nb={nb} />
        <VoteCard nb={nb} neighborhoods={neighborhoods} />
        <AttackCard nb={nb} />
        <ResultCard nb={nb} run={run} />
      </motion.div>
    </motion.aside>
  )
}
