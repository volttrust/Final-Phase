import { Suspense, memo, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useFrame, type ThreeEvent } from '@react-three/fiber'
import { Html, Instance, Instances, Line } from '@react-three/drei'
import { S } from '../strings.en'
import { COLORS, MOTION, REDUCED_MOTION } from '../theme'
import { stepToward, sweepMix } from '../lib/sweep'
import type { Home, Neighborhood as NeighborhoodData } from '../types'
import {
  FEEDER_Z,
  HOME_SIZE,
  HOUSE_MODELS,
  STREET,
  TRANSFORMER_POS,
  homeHeight,
  homeModel,
  homePosition,
  homesOnPole,
  neighborhoodOrigin,
  polePosition,
  streetSide,
} from './layout'
import { useTwin } from '../store'
import { Greenery, Homes, Streets } from './Town'
import { useFormaPart } from './useParts'

type Tinted = { color: THREE.Color }
const C = Object.fromEntries(Object.entries(COLORS).map(([k, v]) => [k, new THREE.Color(v)])) as Record<
  keyof typeof COLORS,
  THREE.Color
>
/** Above 1 so the bloom pass makes them glow; day colours stay below 1 and never bloom. */
const GLOW = new THREE.Color(COLORS.window).multiplyScalar(4)
const LINE_GLOW = new THREE.Color(COLORS.lineGlow).multiplyScalar(3)
const FEEDERS = ['F1', 'F2'] as const
const DEPTH = 1.1
/** Front-to-back depth of the homes; the night window glow sits on their street wall. */
const HOME_DEPTH = 1.02
const PULSES = [0, 0.2, 0.4, 0.6, 0.8]
/** Each feeder from the transformer along its street. Built once: drei's Line rebuilds its shader on new points. */
const FEEDER_LINES = Object.fromEntries(
  FEEDERS.map((f) => [
    f,
    [
      [TRANSFORMER_POS[0], 2.6, 0],
      [-12, 2.6, FEEDER_Z[f] + STREET.poleOffset],
      [12, 2.6, FEEDER_Z[f] + STREET.poleOffset],
    ] as [number, number, number][],
  ]),
) as Record<(typeof FEEDERS)[number], [number, number, number][]>
type Line2Ref = { material: { color: THREE.Color } } | null
const POLES = FEEDERS.flatMap((f) => Array.from({ length: 12 }, (_, i) => [f, i + 1] as const))

interface Props {
  nb: NeighborhoodData
  index: number
  count: number
  interactive: boolean
  flagged: Set<string>
  selectedIds: string[]
  truth: boolean
  upstreamOn: boolean
}

/** The home's centre at its own height, with its street-facing wall at `front`. */
function body(h: Home) {
  const [x, , z0] = homePosition(h)
  const hgt = homeHeight(h.meterId)
  // shallower than the plot and pushed back from the street, so the road and sidewalk show
  const z = z0 - streetSide(h) * ((HOME_SIZE[2] - DEPTH) / 2)
  return { x, z, hgt, front: z + streetSide(h) * (HOME_DEPTH / 2 + 0.02) }
}

const sameItems = <T,>(a: Iterable<T>, b: Iterable<T>) => {
  const [x, y] = [[...a], [...b]]
  return x.length === y.length && x.every((v, i) => v === y[i])
}

/**
 * Re-render only when what is drawn changes: opening or switching a district re-renders the twin, and
 * redrawing three districts' worth of instances costs a long frame in development builds. `flagged` and
 * `selectedIds` are rebuilt on every render of the twin, so they are compared by content.
 */
function sameDrawing(a: Props, b: Props): boolean {
  return (
    a.nb === b.nb &&
    a.index === b.index &&
    a.count === b.count &&
    a.interactive === b.interactive &&
    a.truth === b.truth &&
    a.upstreamOn === b.upstreamOn &&
    sameItems(a.selectedIds, b.selectedIds) &&
    sameItems(a.flagged, b.flagged)
  )
}

export const Neighborhood = memo(function Neighborhood(props: Props) {
  const { nb, index, count, interactive, flagged, selectedIds, truth, upstreamOn } = props
  const select = useTwin((s) => s.select)
  const homes = useRef<(Tinted | null)[]>([])
  const windows = useRef<(Tinted | null)[]>([])
  const roofs = useRef<(Tinted | null)[]>([])
  const progress = useRef(truth ? 1 : 0)
  const solar = useMemo(() => nb.homes.filter((h) => h.hasPv), [nb])
  // stable between renders: the homes re-fit their roof panels whenever these change
  const panelSlots = useMemo(() => solar.map((h, i) => ({ meterId: h.meterId, index: i })), [solar])
  const homeSlots = useMemo(
    () =>
      nb.homes.map((h, i) => ({
        home: h,
        index: i,
        position: [body(h).x, 0, body(h).z] as [number, number, number],
        facing: streetSide(h),
      })),
    [nb],
  )
  const lines = useRef<Line2Ref[]>([])
  const pulses = useRef<(THREE.Mesh | null)[]>([])
  const clock = useRef(0)

  useFrame((_, dt) => {
    const goal = truth ? 1 : 0
    progress.current = REDUCED_MOTION ? goal : stepToward(progress.current, goal, dt / MOTION.truthSeconds)
    const p = progress.current
    nb.homes.forEach((h, i) => {
      const night = sweepMix(p, homePosition(h)[0])
      // a lying meter changes nothing physical, so at night it looks like its neighbors;
      // a real upstream event changed the truth too, so it keeps its colour at night
      const day = upstreamOn ? C.reported : flagged.has(h.meterId) ? C.flagged : C.house
      homes.current[i]?.color.copy(day).lerp(upstreamOn ? C.eventNight : C.houseNight, night)
      windows.current[i]?.color.copy(C.shutter).lerp(GLOW, night)
    })
    lines.current.forEach((l) => l?.material.color.copy(C.line).lerp(LINE_GLOW, p))
    clock.current = (clock.current + dt * 0.12) % 1
    pulses.current.forEach((m, i) => {
      if (!m) return
      const k = (clock.current + PULSES[i % PULSES.length]) % 1
      m.position.x = -12 + 24 * k
      m.scale.setScalar(p)
      m.visible = p > 0.01
    })
    solar.forEach((h, i) =>
      roofs.current[i]?.color.copy(C.roof).lerp(C.roofNight, sweepMix(p, homePosition(h)[0])),
    )
  })

  const pick = (fn: () => void) => (e: ThreeEvent<MouseEvent>) => {
    if (!interactive) return
    e.stopPropagation()
    fn()
  }
  const hover = (on: boolean) => () => {
    if (interactive) document.body.style.cursor = on ? 'pointer' : 'auto'
  }

  return (
    <group position={neighborhoodOrigin(index, count)}>
      {FEEDERS.map((f) => (
        <mesh key={f} rotation-x={-Math.PI / 2} position={[0, 0.015, FEEDER_Z[f]]} receiveShadow>
          <planeGeometry args={[28, STREET.walkHalf * 2]} />
          <meshStandardMaterial color={COLORS.sidewalk} />
        </mesh>
      ))}
      {FEEDERS.map((f, fi) => (
        <group key={f}>
          <Line
            ref={(el) => {
              lines.current[fi] = el as unknown as Line2Ref
            }}
            points={FEEDER_LINES[f]}
            color={COLORS.line}
            lineWidth={1.5}
            toneMapped={false}
          />
          {PULSES.map((_, k) => (
            <mesh
              key={k}
              ref={(el) => {
                pulses.current[fi * PULSES.length + k] = el
              }}
              position={[0, 2.6, FEEDER_Z[f] + STREET.poleOffset]}
              visible={false}
            >
              <sphereGeometry args={[0.12, 8, 8]} />
              <meshBasicMaterial color={LINE_GLOW} toneMapped={false} />
            </mesh>
          ))}
        </group>
      ))}
      <Suspense fallback={null}>
        <Transformer />
        <Greenery night={progress} />
        <Streets
          streets={FEEDERS.map((f) => FEEDER_Z[f])}
          lampZ={STREET.poleOffset}
          onHover={hover}
          poles={POLES.map(([f, pole]) => {
            const [x, , z] = polePosition(f, pole)
            return {
              key: `${f}-${pole}`,
              position: [x, 0, z + STREET.poleOffset] as [number, number, number],
              onPick: pick(() =>
                select(nb.id, { kind: 'pole', ids: homesOnPole(nb.homes, f, pole).map((h) => h.meterId) }),
              ),
            }
          })}
        />
        <Homes
          panels={panelSlots}
          registerPanel={(i, el) => {
            roofs.current[i] = el as Tinted | null
          }}
          slots={homeSlots}
          register={(i, el) => {
            homes.current[i] = el as Tinted | null
          }}
          onPick={(h) => pick(() => select(nb.id, { kind: 'home', ids: [h.meterId] }))}
          onHover={hover}
        />
      </Suspense>
      <Instances limit={nb.homes.length}>
        <boxGeometry args={[0.32, 0.26, 0.03]} />
        <meshBasicMaterial toneMapped={false} />
        {nb.homes.map((h, i) => (
          <Instance
            key={h.meterId}
            ref={(el) => {
              windows.current[i] = el as unknown as Tinted | null
            }}
            position={[body(h).x + 0.3, 0.42, body(h).front]}
            color={COLORS.shutter}
          />
        ))}
      </Instances>
      {nb.homes
        .filter((h) => selectedIds.includes(h.meterId))
        .map((h) => {
          const [x, , z] = homePosition(h)
          return (
            <mesh key={h.meterId} position={[x, 0.03, z]} rotation-x={-Math.PI / 2}>
              <ringGeometry args={[1.05, 1.35, 32]} />
              <meshBasicMaterial color={COLORS.true} />
            </mesh>
          )
        })}
      {interactive &&
        !truth &&
        nb.homes
          .filter((h) => flagged.has(h.meterId))
          .map((h) => {
            const [x, , z] = homePosition(h)
            return (
              <Html
                key={h.meterId}
                position={[x, HOUSE_MODELS[homeModel(h.meterId)].top + 0.6, z]}
                center
                className="pointer-events-none"
              >
                <span className="whitespace-nowrap rounded bg-flagged px-1 text-[10px] text-navy">
                  {S.result.readingToCheck}
                </span>
              </Html>
            )
          })}
    </group>
  )
}, sameDrawing)

/** The district's MV/LV transformer: the MV line lands on its back pole, the feeders leave its gantry at 2.6. */
function Transformer() {
  const { geometry, material } = useFormaPart('transformer')
  return <mesh geometry={geometry} material={material} position={TRANSFORMER_POS} castShadow receiveShadow />
}
