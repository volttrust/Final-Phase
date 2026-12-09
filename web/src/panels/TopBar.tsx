import { Map as MapIcon, Minimize2, RotateCcw, Zap } from 'lucide-react'
import { Button } from '@astryxdesign/core/Button'
import { SegmentedControl, SegmentedControlItem } from '@astryxdesign/core/SegmentedControl'
import { Switch } from '@astryxdesign/core/Switch'
import { Text } from '@astryxdesign/core/Text'
import { cn } from '@/lib/utils'
import { useTwin, type Mode } from '../store'
import { S } from '../strings.en'
import { REDUCED_MOTION } from '../theme'
import type { Neighborhood } from '../types'

export function TopBar({
  neighborhoods,
  upstreamAvailable,
  upstreamError,
}: {
  neighborhoods: Neighborhood[]
  upstreamAvailable: boolean
  upstreamError: string | null
}) {
  const mode = useTwin((s) => s.mode)
  const setMode = useTwin((s) => s.setMode)
  const deskNid = useTwin((s) => s.desk.nid)
  const openDesk = useTwin((s) => s.openDesk)
  const view = useTwin((s) => s.view)
  const expand = useTwin((s) => s.expand)
  const minimise = useTwin((s) => s.minimise)
  const reset = useTwin((s) => s.reset)
  const truth = useTwin((s) => s.truth)
  const setTruth = useTwin((s) => s.setTruth)
  const stageMode = useTwin((s) => s.stageMode)
  const setStageMode = useTwin((s) => s.setStageMode)
  const upstreamOn = useTwin((s) => s.upstreamOn)
  const setUpstream = useTwin((s) => s.setUpstream)
  const replayIntro = useTwin((s) => s.replayIntro)
  const asking = useTwin((s) => s.vote === 'asking')
  const ids = neighborhoods.map((n) => n.id)
  const nbItems = neighborhoods.map((n) => <SegmentedControlItem key={n.id} value={n.id} label={n.label} />)

  return (
    <header className="absolute inset-x-0 top-0 z-20 flex h-14 items-center gap-3 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur-md">
      <span className="mr-1 flex items-center gap-2">
        <span aria-hidden className="grid size-7 place-items-center rounded-md bg-navy text-true">
          <Zap className="size-4" />
        </span>
        <Text weight="semibold">{S.appTitle}</Text>
      </span>
      <SegmentedControl label={S.mode.label} size="sm" value={mode} onChange={(v) => setMode(v as Mode)}>
        <SegmentedControlItem value="twin" label={S.mode.twin} />
        <SegmentedControlItem value="operator" label={S.mode.operator} />
      </SegmentedControl>
      <span aria-hidden className="h-6 w-px bg-slate-200" />
      {mode === 'operator' ? (
        <SegmentedControl label={S.neighborhoods} size="sm" value={deskNid} onChange={openDesk}>
          {nbItems}
        </SegmentedControl>
      ) : view.kind === 'expanded' ? (
        <>
          <SegmentedControl label={S.neighborhoods} size="sm" value={view.neighborhoodId} onChange={expand}>
            {nbItems}
          </SegmentedControl>
          <Button
            size="sm"
            variant="secondary"
            icon={<Minimize2 className="size-4" />}
            label={S.minimise}
            onClick={() => minimise(ids)}
          />
          <Button
            size="sm"
            variant="ghost"
            isIconOnly
            tooltip={S.resetNeighborhood}
            icon={<RotateCcw className="size-4" />}
            label={S.resetNeighborhood}
            onClick={() => reset(view.neighborhoodId)}
          />
        </>
      ) : (
        <>
          <Button
            size="sm"
            variant={upstreamOn ? 'primary' : 'secondary'}
            aria-pressed={upstreamOn}
            isDisabled={!upstreamAvailable}
            icon={<Zap className="size-4" />}
            label={S.upstreamEvent}
            onClick={() => setUpstream(!upstreamOn)}
          />
          {upstreamError ? (
            <span role="alert" className="text-sm text-red-700">
              {upstreamError}
            </span>
          ) : (
            !upstreamAvailable && (
              <Text type="supporting" color="secondary">
                {S.upstreamComing}
              </Text>
            )
          )}
        </>
      )}
      <div className="ml-auto flex items-center gap-3">
        {mode === 'twin' && !REDUCED_MOTION && view.kind === 'overview' && !asking && (
          <Button
            size="sm"
            variant="ghost"
            icon={<MapIcon className="size-4" />}
            label={S.intro.map}
            onClick={(e) => {
              ;(e.currentTarget as HTMLElement).blur() // keep Space/Enter free to skip the intro
              replayIntro()
            }}
          />
        )}
        {/* the truth is the simulator's, a twin-only reveal: an operator never has it */}
        {mode === 'twin' && (
          <span
            className={cn(
              'rounded-full px-2.5 py-1 transition-colors duration-[175ms]',
              truth ? 'bg-true/40' : 'bg-transparent',
            )}
          >
            <Switch size="sm" label={S.showTruth} value={truth} onChange={setTruth} />
          </span>
        )}
        <Switch size="sm" label={S.stageMode} value={stageMode} onChange={setStageMode} />
      </div>
    </header>
  )
}
