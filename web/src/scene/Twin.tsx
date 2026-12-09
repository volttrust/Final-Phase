import { Suspense } from 'react'
import { Canvas } from '@react-three/fiber'
import { Bloom, EffectComposer, ToneMapping } from '@react-three/postprocessing'
import { ToneMappingMode } from 'postprocessing'
import { OrthographicCamera } from '@react-three/drei'
import { flaggedMeters } from '../lib/format'
import { useTwin } from '../store'
import { COLORS, PIXEL_RATIO } from '../theme'
import type { Neighborhood as NeighborhoodData, Run, TunisCity, UpstreamEvent } from '../types'
import { CameraRig } from './CameraRig'
import { City } from './City'
import { EXPANDED_SPAN, NB_SPACING, neighborhoodOrigin, type Vec3 } from './layout'
import { Lighting } from './Lighting'
import { Neighborhood } from './Neighborhood'
import { OverviewBadges } from './OverviewBadges'
import { PatternArcs } from './PatternArcs'
import { Precompile } from './Precompile'
import { Rise } from './Rise'
import { Boards, OnBoards } from './Boards'
import { BOARD } from './boardLayout'

interface Props {
  neighborhoods: NeighborhoodData[]
  runsData: Record<string, Run | null>
  upstream: UpstreamEvent | null
  city: TunisCity | null
}

export function Twin({ neighborhoods, runsData, upstream, city }: Props) {
  const view = useTwin((s) => s.view)
  const truth = useTwin((s) => s.truth)
  const upstreamOn = useTwin((s) => s.upstreamOn)
  const selection = useTwin((s) => s.selection)
  const arcs = useTwin((s) => s.arcs)
  const clearArcs = useTwin((s) => s.clearArcs)
  const intro = useTwin((s) => s.intro)
  const mode = useTwin((s) => s.mode)
  const settled = useTwin((s) => s.settled)

  const expandedId = view.kind === 'expanded' ? view.neighborhoodId : null
  const count = neighborhoods.length
  const index = expandedId ? neighborhoods.findIndex((n) => n.id === expandedId) : -1
  const [tx, , tz] = index >= 0 ? neighborhoodOrigin(index, count) : [0, 0, 0]
  // once the boards have risen, the camera looks at them, not at the pits under them
  const target: Vec3 = [tx, settled ? BOARD.lift : 0, tz]
  const span = index >= 0 ? EXPANDED_SPAN : count * NB_SPACING

  return (
    <div
      // full width even with the panel open: the panel slides over it and the camera frames around it,
      // so opening and closing never resizes the view (a resize jumps the scene, a lag leaves a blank strip).
      // isolate: drei's Html labels carry z-indices in the millions; this keeps them under the panels and console
      className="isolate absolute bottom-0 left-0 right-0 top-14 transition-[background-color] duration-250 motion-reduce:transition-none"
      style={{ background: truth ? COLORS.navy : COLORS.dayBackground }}
    >
      {/* nothing is drawn while the opaque globe covers the twin: one renderer at a time */}
      <Canvas
        dpr={PIXEL_RATIO}
        // the operator console covers the twin: stop drawing it but keep it loaded, so coming back is instant
        frameloop={intro === 'playing' || mode === 'operator' ? 'never' : 'always'}
        shadows={{ enabled: true, autoUpdate: false }}
        // checking every shader for errors makes each compile wait for the GPU: the hand-off stalled on it
        onCreated={({ gl }) => {
          gl.debug.checkShaderErrors = false
        }}
      >
        <OrthographicCamera makeDefault near={0.1} far={500} zoom={10} />
        <Lighting truth={truth} fog />
        <Suspense fallback={null}>
          <City city={city} count={count} truth={truth} />
        </Suspense>
        <CameraRig target={target} span={span} panel={expandedId !== null} />
        <Precompile />
        <OnBoards>
          <Rise>
            <Boards count={count} truth={truth} />
          </Rise>
          <Rise>
            {neighborhoods.map((nb, i) => (
              <Neighborhood
                key={nb.id}
                nb={nb}
                index={i}
                count={count}
                interactive={expandedId === nb.id}
                flagged={flaggedMeters(runsData[nb.id])}
                selectedIds={selection[nb.id]?.ids ?? []}
                truth={truth}
                upstreamOn={upstreamOn && Boolean(upstream?.neighborhoods[nb.id])}
              />
            ))}
          </Rise>
        </OnBoards>
        {intro === 'done' && settled && (
          <OverviewBadges
            neighborhoods={neighborhoods}
            runsData={runsData}
            upstream={upstream}
            shown={!expandedId}
          />
        )}
        {!expandedId && arcs.length > 0 && (
          <PatternArcs
            key={arcs.map((a) => `${a.from}:${a.key}`).join('|')}
            arcs={arcs}
            neighborhoods={neighborhoods}
            onDone={clearArcs}
          />
        )}
        {truth && (
          // only the night view glows; by day the composer costs two thirds of the frame rate
          <EffectComposer>
            <Bloom luminanceThreshold={1} mipmapBlur intensity={1.2} />
            <ToneMapping mode={ToneMappingMode.ACES_FILMIC} />
          </EffectComposer>
        )}
      </Canvas>
    </div>
  )
}
