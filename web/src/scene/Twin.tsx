import { Canvas } from '@react-three/fiber'
import { OrthographicCamera } from '@react-three/drei'
import { flaggedMeters } from '../lib/format'
import { useTwin } from '../store'
import { COLORS } from '../theme'
import type { Neighborhood as NeighborhoodData, Run, TunisiaMap, UpstreamEvent } from '../types'
import { CameraRig } from './CameraRig'
import { EXPANDED_SPAN, NB_SPACING, PANEL_WIDTH, homesOnPole, neighborhoodOrigin, type Vec3 } from './layout'
import { MapIntro } from './MapIntro'
import { Neighborhood } from './Neighborhood'
import { OverviewBadges } from './OverviewBadges'
import { PatternArcs } from './PatternArcs'

interface Props {
  neighborhoods: NeighborhoodData[]
  runsData: Record<string, Run | null>
  upstream: UpstreamEvent | null
  map: TunisiaMap | null
}

export function Twin({ neighborhoods, runsData, upstream, map }: Props) {
  const view = useTwin((s) => s.view)
  const truth = useTwin((s) => s.truth)
  const upstreamOn = useTwin((s) => s.upstreamOn)
  const selection = useTwin((s) => s.selection)
  const arcs = useTwin((s) => s.arcs)
  const select = useTwin((s) => s.select)
  const clearArcs = useTwin((s) => s.clearArcs)
  const skipIntro = useTwin((s) => s.skipIntro)
  const intro = useTwin((s) => (map && s.intro === 'playing' ? 'playing' : 'done'))

  const expandedId = view.kind === 'expanded' ? view.neighborhoodId : null
  const count = neighborhoods.length
  const index = expandedId ? neighborhoods.findIndex((n) => n.id === expandedId) : -1
  const target: Vec3 = index >= 0 ? neighborhoodOrigin(index, count) : [0, 0, 0]
  const span = index >= 0 ? EXPANDED_SPAN : count * NB_SPACING

  return (
    <div
      className="absolute bottom-0 left-0 top-14 transition-[right,background-color] duration-250 motion-reduce:transition-none"
      style={{ right: expandedId ? PANEL_WIDTH : 0, background: truth ? COLORS.navy : COLORS.dayBackground }}
    >
      <Canvas dpr={[1, 2]}>
        <OrthographicCamera makeDefault near={0.1} far={500} zoom={10} />
        <ambientLight intensity={1.4} />
        <directionalLight position={[20, 40, 10]} intensity={1.1} />
        <CameraRig target={target} span={span} paused={intro === 'playing'} />
        {map && intro === 'playing' && <MapIntro map={map} count={count} onDone={skipIntro} />}
        {neighborhoods.map((nb, i) => (
          <Neighborhood
            key={nb.id}
            nb={nb}
            index={i}
            count={count}
            visible={!expandedId || expandedId === nb.id}
            interactive={expandedId === nb.id}
            flagged={flaggedMeters(runsData[nb.id])}
            selectedIds={selection[nb.id]?.ids ?? []}
            truth={truth}
            upstreamOn={upstreamOn && Boolean(upstream?.neighborhoods[nb.id])}
            onPickHome={(h) => select(nb.id, { kind: 'home', ids: [h.meterId] })}
            onPickPole={(f, pole) =>
              select(nb.id, { kind: 'pole', ids: homesOnPole(nb.homes, f, pole).map((h) => h.meterId) })
            }
          />
        ))}
        {!expandedId && intro === 'done' && (
          <OverviewBadges neighborhoods={neighborhoods} runsData={runsData} upstream={upstream} />
        )}
        {!expandedId && arcs.length > 0 && (
          <PatternArcs
            key={arcs.map((a) => `${a.from}:${a.key}`).join('|')}
            arcs={arcs}
            neighborhoods={neighborhoods}
            onDone={clearArcs}
          />
        )}
      </Canvas>
    </div>
  )
}
