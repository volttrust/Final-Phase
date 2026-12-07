import { memo, useMemo, useRef, type ReactNode } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { stepToward } from '../lib/sweep'
import { useTwin } from '../store'
import { COLORS, MOTION, REDUCED_MOTION } from '../theme'
import { BOARD, boardRect, lift, liftStep, pitPolygons } from './boardLayout'

const NIGHT = new THREE.Color(COLORS.nightGround)
const SOIL = { floor: '#3a2b1e', west: '#6e5238', north: '#56412c' }

let strata: THREE.Texture | null = null
/** Soil in layers, like a cut through the ground: topsoil, darker earth, then stones. */
function soilTexture(): THREE.Texture {
  if (strata) return strata
  const c = document.createElement('canvas')
  c.width = 64
  c.height = 64
  const ctx = c.getContext('2d')
  if (ctx) {
    const layers: [number, string][] = [
      [0, '#d9c9a6'],
      [4, '#8a6a48'],
      [22, '#74573a'],
      [44, '#5f4730'],
    ]
    layers.forEach(([y, colour], i) => {
      ctx.fillStyle = colour
      ctx.fillRect(0, y, 64, (layers[i + 1]?.[0] ?? 64) - y)
    })
    ctx.fillStyle = 'rgba(40, 28, 18, 0.35)'
    for (let i = 0; i < 40; i++) ctx.fillRect((i * 37) % 64, 26 + ((i * 53) % 36), 3, 2)
  }
  strata = new THREE.CanvasTexture(c)
  strata.colorSpace = THREE.SRGBColorSpace
  strata.wrapS = THREE.RepeatWrapping
  strata.repeat.set(6, 1)
  return strata
}

/** Eases the shared lift once the camera has glided in from the globe, and back down for a replay. */
function useLift() {
  useFrame((state, dt) => {
    const { intro, settled } = useTwin.getState()
    const goal = intro === 'done' && settled ? BOARD.lift : 0
    if (lift.y === goal) return
    lift.y = REDUCED_MOTION ? goal : liftStep(lift.y, goal, dt)
    // the shadows move with the boards
    state.gl.shadowMap.needsUpdate = true
  })
}

/** The districts ride on this: everything inside rises with the boards. */
export function OnBoards({ children }: { children: ReactNode }) {
  const group = useRef<THREE.Group>(null)
  useLift()
  useFrame(() => {
    if (group.current) group.current.position.y = lift.y
  })
  return <group ref={group}>{children}</group>
}

function useNight(truth: boolean, apply: (p: number) => void) {
  const progress = useRef(truth ? 1 : 0)
  useFrame((_, dt) => {
    const goal = truth ? 1 : 0
    progress.current = REDUCED_MOTION ? goal : stepToward(progress.current, goal, dt / MOTION.truthSeconds)
    apply(progress.current)
  })
}

/** The soil boards under the districts: a sand plot on top, layered earth on the sides. Ride inside OnBoards. */
export const Boards = memo(function Boards({ count, truth }: { count: number; truth: boolean }) {
  const top = useMemo(() => new THREE.MeshLambertMaterial({ color: COLORS.sand }), [])
  const side = useMemo(() => new THREE.MeshLambertMaterial({ map: soilTexture() }), [])
  const materials = useMemo(() => [side, side, top, side, side, side], [side, top])
  const sand = useMemo(() => new THREE.Color(COLORS.sand), [])
  useNight(truth, (p) => {
    top.color.copy(sand).lerp(NIGHT, p)
    side.color.set('#ffffff').lerp(NIGHT, p * 0.85)
  })
  return (
    <>
      {Array.from({ length: count }, (_, i) => {
        const [x0, x1, z0, z1] = boardRect(i, count)
        return (
          <mesh
            key={i}
            // the top sits just under the districts' street planes and gardens
            position={[(x0 + x1) / 2, -0.015 - BOARD.depth / 2, (z0 + z1) / 2]}
            material={materials}
            receiveShadow
            castShadow
          >
            <boxGeometry args={[x1 - x0, BOARD.depth, z1 - z0]} />
          </mesh>
        )
      })}
    </>
  )
})

/** The holes the boards rise out of, drawn flat on the ground for the fixed isometric camera. */
export function Pits({ count, truth }: { count: number; truth: boolean }) {
  const geometries = useMemo(
    () =>
      ([0, 1, 2] as const).map((k) => {
        const shapes = Array.from({ length: count }, (_, i) => {
          const poly = pitPolygons(boardRect(i, count), BOARD.depth)[k]
          // shape y = −z, so the shape lands where the polygon says once laid flat
          return new THREE.Shape(poly.map(([x, z]) => new THREE.Vector2(x, -z)))
        })
        return new THREE.ShapeGeometry(shapes).rotateX(-Math.PI / 2)
      }),
    [count],
  )
  const materials = useMemo(
    () => [SOIL.floor, SOIL.west, SOIL.north].map((c) => new THREE.MeshBasicMaterial({ color: c })),
    [],
  )
  const day = useMemo(() => [SOIL.floor, SOIL.west, SOIL.north].map((c) => new THREE.Color(c)), [])
  useNight(truth, (p) => materials.forEach((m, k) => m.color.copy(day[k]).lerp(NIGHT, p * 0.85)))
  return (
    <>
      {geometries.map((g, k) => (
        // under the boards' tops at rest (−0.015), over the street map (−0.02)
        <mesh key={k} geometry={g} material={materials[k]} position-y={-0.018} />
      ))}
    </>
  )
}
