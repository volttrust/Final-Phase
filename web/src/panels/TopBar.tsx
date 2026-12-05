import { Map as MapIcon, Minimize2, RotateCcw, Zap } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { useTwin } from '../store'
import { S } from '../strings.en'
import { REDUCED_MOTION } from '../theme'
import type { Neighborhood } from '../types'

export function TopBar({
  neighborhoods,
  upstreamAvailable,
  upstreamError,
  mapAvailable,
}: {
  neighborhoods: Neighborhood[]
  upstreamAvailable: boolean
  upstreamError: string | null
  mapAvailable: boolean
}) {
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

  return (
    <header className="absolute inset-x-0 top-0 z-20 flex h-14 items-center gap-2 border-b border-slate-200 bg-white/95 px-4">
      <span className="mr-3 font-semibold">{S.appTitle}</span>
      {view.kind === 'expanded' ? (
        <>
          {neighborhoods.map((n) => (
            <Button
              key={n.id}
              size="sm"
              variant={n.id === view.neighborhoodId ? 'default' : 'secondary'}
              aria-pressed={n.id === view.neighborhoodId}
              onClick={() => expand(n.id)}
            >
              {n.label}
            </Button>
          ))}
          <Button size="sm" variant="outline" onClick={() => minimise(ids)}>
            <Minimize2 className="size-4" />
            {S.minimise}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => reset(view.neighborhoodId)}>
            <RotateCcw className="size-4" />
            {S.resetNeighborhood}
          </Button>
        </>
      ) : (
        <>
          <Button
            size="sm"
            variant={upstreamOn ? 'default' : 'outline'}
            aria-pressed={upstreamOn}
            disabled={!upstreamAvailable}
            onClick={() => setUpstream(!upstreamOn)}
          >
            <Zap className="size-4" />
            {S.upstreamEvent}
          </Button>
          {upstreamError ? (
            <span role="alert" className="text-sm text-red-700">
              {upstreamError}
            </span>
          ) : (
            !upstreamAvailable && <span className="text-xs text-slate-500">{S.upstreamComing}</span>
          )}
        </>
      )}
      <div className="ml-auto flex items-center gap-5">
        {mapAvailable && !REDUCED_MOTION && view.kind === 'overview' && !asking && (
          <Button
            size="sm"
            variant="ghost"
            onClick={(e) => {
              e.currentTarget.blur() // keep Space/Enter free to skip the intro
              replayIntro()
            }}
          >
            <MapIcon className="size-4" />
            {S.intro.map}
          </Button>
        )}
        <label className="flex items-center gap-2">
          <Switch checked={truth} onCheckedChange={setTruth} />
          {S.showTruth}
        </label>
        <label className="flex items-center gap-2">
          <Switch checked={stageMode} onCheckedChange={setStageMode} />
          {S.stageMode}
        </label>
      </div>
    </header>
  )
}
