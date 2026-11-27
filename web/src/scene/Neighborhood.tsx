import { useRef } from 'react'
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
  TRANSFORMER_POS,
  homePosition,
  neighborhoodOrigin,
  polePosition,
} from './layout'
import { useFade } from './useFade'

type Tinted = { color: THREE.Color }
const C = Object.fromEntries(Object.entries(COLORS).map(([k, v]) => [k, new THREE.Color(v)])) as Record<
  keyof typeof COLORS,
  THREE.Color
>
const FEEDERS = ['F1', 'F2'] as const
const POLES = FEEDERS.flatMap((f) => Array.from({ length: 12 }, (_, i) => [f, i + 1] as const))

interface Props {
  nb: NeighborhoodData
  index: number
  count: number
  visible: boolean
  interactive: boolean
  flagged: Set<string>
  selectedIds: string[]
  truth: boolean
  upstreamOn: boolean
  onPickHome: (h: Home) => void
  onPickPole: (feeder: Home['feeder'], pole: number) => void
}

export function Neighborhood(props: Props) {
  const { nb, index, count, visible, interactive, flagged, selectedIds, truth, upstreamOn } = props
  const group = useFade(visible)
  const homes = useRef<(Tinted | null)[]>([])
  const windows = useRef<(Tinted | null)[]>([])
  const roofs = useRef<(Tinted | null)[]>([])
  const ground = useRef<THREE.MeshStandardMaterial>(null)
  const progress = useRef(truth ? 1 : 0)
  const solar = nb.homes.filter((h) => h.hasPv)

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
      windows.current[i]?.color.copy(C.house).lerp(C.window, night)
    })
    solar.forEach((h, i) =>
      roofs.current[i]?.color.copy(C.roof).lerp(C.roofNight, sweepMix(p, homePosition(h)[0])),
    )
    ground.current?.color.copy(C.dayGround).lerp(C.nightGround, p)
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
    <group ref={group} position={neighborhoodOrigin(index, count)}>
      <mesh rotation-x={-Math.PI / 2} position={[-2, 0, 0]}>
        <planeGeometry args={[34, 20]} />
        <meshStandardMaterial ref={ground} color={COLORS.dayGround} />
      </mesh>
      <mesh position={[TRANSFORMER_POS[0], 1.5, TRANSFORMER_POS[2]]}>
        <boxGeometry args={[2.2, 3, 2.2]} />
        <meshStandardMaterial color={COLORS.transformer} />
      </mesh>
      {FEEDERS.map((f) => (
        <Line
          key={f}
          points={[
            [TRANSFORMER_POS[0], 2.6, 0],
            [-12, 2.6, FEEDER_Z[f]],
            [12, 2.6, FEEDER_Z[f]],
          ]}
          color={COLORS.line}
          lineWidth={1.5}
        />
      ))}
      {POLES.map(([f, pole]) => {
        const [x, , z] = polePosition(f, pole)
        return (
          <mesh
            key={`${f}-${pole}`}
            position={[x, 1.3, z]}
            onClick={pick(() => props.onPickPole(f, pole))}
            onPointerOver={hover(true)}
            onPointerOut={hover(false)}
          >
            <cylinderGeometry args={[0.15, 0.15, 2.6, 6]} />
            <meshStandardMaterial color={COLORS.line} />
          </mesh>
        )
      })}
      <Instances limit={nb.homes.length}>
        <boxGeometry args={HOME_SIZE} />
        <meshStandardMaterial />
        {nb.homes.map((h, i) => (
          <Instance
            key={h.meterId}
            ref={(el) => {
              homes.current[i] = el as unknown as Tinted | null
            }}
            position={homePosition(h)}
            color={COLORS.house}
            onClick={pick(() => props.onPickHome(h))}
            onPointerOver={hover(true)}
            onPointerOut={hover(false)}
          />
        ))}
      </Instances>
      <Instances limit={nb.homes.length}>
        <boxGeometry args={[0.05, 0.35, 0.45]} />
        <meshStandardMaterial />
        {nb.homes.map((h, i) => {
          const [x, y, z] = homePosition(h)
          return (
            <Instance
              key={h.meterId}
              ref={(el) => {
                windows.current[i] = el as unknown as Tinted | null
              }}
              position={[x + HOME_SIZE[0] / 2 + 0.03, y, z]}
              color={COLORS.house}
            />
          )
        })}
      </Instances>
      {solar.length > 0 && (
        <Instances limit={solar.length}>
          <boxGeometry args={[1.1, 0.08, 1.1]} />
          <meshStandardMaterial />
          {solar.map((h, i) => {
            const [x, y, z] = homePosition(h)
            return (
              <Instance
                key={h.meterId}
                ref={(el) => {
                  roofs.current[i] = el as unknown as Tinted | null
                }}
                position={[x, y + HOME_SIZE[1] / 2 + 0.05, z]}
                color={COLORS.roof}
              />
            )
          })}
        </Instances>
      )}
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
            const [x, y, z] = homePosition(h)
            return (
              <Html
                key={h.meterId}
                position={[x, y + HOME_SIZE[1] + 0.6, z]}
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
}
