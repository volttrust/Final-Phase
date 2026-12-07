import { useLayoutEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { stepToward } from '../lib/sweep'
import { COLORS, MOTION, REDUCED_MOTION } from '../theme'
import type { TunisCity, TunisStreets } from '../types'
import { boardRect } from './boardLayout'
import { cityMesh } from './cityLayout'
import { medinaLots, type Lot, type MedinaOptions, type Tree } from './medinaLayout'

const PALETTE = ['#f4f1ea', '#efe9dd', '#f7f5f0', '#e9e0cf', '#e6dccb', '#ddd0b8', '#f1ede4', '#d9cdb5'].map(
  (c) => new THREE.Color(c),
)
const NIGHT = new THREE.Color(COLORS.nightGround)
/** How far the built-up city reaches from the districts, and the grid its blocks stand on (about 10 m). */
const EXTENT = { half: 170, cell: 1.5 }

/** Nothing is built on the boards' pits, the avenue joining them, or the substation's yard. */
function clearings(count: number): MedinaOptions['clear'] {
  return [
    ...Array.from({ length: count }, (_, i) => boardRect(i, count)),
    [-62, 62, 11.4, 14.6],
    [-5, 5, 15, 23],
  ]
}

/**
 * A unit block standing on y = 0 with the sun's shading baked into its faces: lit roofs, the sunny east
 * walls a little darker, the south walls darker still. Drawn unlit, it costs no light or sky lookups per pixel.
 */
function shadedBox(): THREE.BufferGeometry {
  const g = new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0)
  // BoxGeometry's faces, 4 vertices each: +x, −x, +y, −y, +z, −z
  const shade = [0.9, 0.72, 1, 0.6, 0.8, 0.72]
  const colours = new Float32Array(24 * 3)
  shade.forEach((k, face) => colours.fill(k, face * 12, face * 12 + 12))
  g.setAttribute('color', new THREE.BufferAttribute(colours, 3))
  return g
}

/** Squares the city is split into, so the camera skips the ones out of view (one draw per square in view). */
const CHUNK = 80

function chunked<T extends { x: number; z: number }>(items: T[]): T[][] {
  const groups = new Map<string, T[]>()
  for (const it of items) {
    const k = `${Math.floor(it.x / CHUNK)},${Math.floor(it.z / CHUNK)}`
    const g = groups.get(k)
    if (g) g.push(it)
    else groups.set(k, [it])
  }
  return [...groups.values()]
}

function Instanced<T>({
  items,
  geometry,
  material,
  place,
  colour,
  shadow = false,
}: {
  items: T[]
  geometry: THREE.BufferGeometry
  material: THREE.Material
  place: (item: T, m: THREE.Matrix4) => void
  colour?: (item: T) => THREE.Color
  shadow?: boolean
}) {
  const ref = useRef<THREE.InstancedMesh>(null)
  useLayoutEffect(() => {
    const mesh = ref.current
    if (!mesh) return
    const m = new THREE.Matrix4()
    items.forEach((it, i) => {
      place(it, m)
      mesh.setMatrixAt(i, m)
      if (colour) mesh.setColorAt(i, colour(it))
    })
    mesh.instanceMatrix.needsUpdate = true
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
    // bounds from the instances, so frustum culling can skip this square
    mesh.computeBoundingSphere()
  }, [items, place, colour])
  if (items.length === 0) return null
  return <instancedMesh ref={ref} args={[geometry, material, items.length]} castShadow={shadow} />
}

const placeBlock = (l: Lot, m: THREE.Matrix4) => m.makeScale(l.w, l.h, l.d).setPosition(l.x, 0, l.z)
const placeTank = (l: Lot, m: THREE.Matrix4) => m.makeTranslation(l.x + l.w * 0.25, l.h, l.z - l.d * 0.2)
const placeDome = (l: Lot, m: THREE.Matrix4) => m.makeTranslation(l.x, l.h, l.z)
const placeTree = (t: Tree, m: THREE.Matrix4) => m.makeScale(t.s, t.s, t.s).setPosition(t.x, 0, t.z)
const blockColour = (l: Lot) => PALETTE[Math.floor(l.shade * PALETTE.length)]

/**
 * The real streets of Tunis built up with whitewashed blocks, low in the medina and taller along the
 * boulevards, with courtyard trees, roof tanks and domes; the buildings OpenStreetMap maps stand as mapped.
 */
export function Medina({
  streets,
  city,
  count,
  truth,
}: {
  streets: TunisStreets
  city: TunisCity | null
  count: number
  truth: boolean
}) {
  const { lots, trees } = useMemo(
    () =>
      medinaLots(streets.roads, streets.water, city?.buildings.map((b) => b.ring) ?? [], {
        ...EXTENT,
        clear: clearings(count),
      }),
    [streets, city, count],
  )
  const mapped = useMemo(() => (city ? cityMesh(city) : null), [city])
  const tanked = useMemo(() => lots.filter((l) => l.tank), [lots])
  const domed = useMemo(() => lots.filter((l) => l.dome), [lots])

  const geo = useMemo(
    () => ({
      block: shadedBox(),
      tank: new THREE.CylinderGeometry(0.16, 0.16, 0.3, 8).translate(0, 0.15, 0),
      dome: new THREE.SphereGeometry(0.62, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2),
      tree: new THREE.IcosahedronGeometry(0.55, 0).scale(1, 0.85, 1).translate(0, 0.75, 0),
    }),
    [],
  )
  // each material with its daylight colour; night dims them all together
  const mats = useMemo(
    () =>
      ({
        block: [new THREE.MeshBasicMaterial({ vertexColors: true }), '#ffffff'],
        tank: [new THREE.MeshLambertMaterial(), '#c9ccd0'],
        dome: [new THREE.MeshLambertMaterial(), '#f8f6f1'],
        tree: [new THREE.MeshLambertMaterial(), '#6f8f4e'],
        mapped: [new THREE.MeshLambertMaterial(), COLORS.cityBlock],
      }) as const,
    [],
  )
  const progress = useRef(-1)
  useFrame((_, dt) => {
    const goal = truth ? 1 : 0
    if (progress.current === goal) return
    progress.current =
      REDUCED_MOTION || progress.current < 0
        ? goal
        : stepToward(progress.current, goal, dt / MOTION.truthSeconds)
    for (const [m, day] of Object.values(mats)) m.color.set(day).lerp(NIGHT, progress.current * 0.8)
  })

  const chunks = useMemo(() => chunked(lots), [lots])
  const groves = useMemo(() => chunked(trees), [trees])

  return (
    <>
      {/* the boards cast their shadows onto the city; the blocks don't take them: a full screen of shadow lookups */}
      {chunks.map((c, i) => (
        <Instanced
          key={i}
          items={c}
          geometry={geo.block}
          material={mats.block[0]}
          place={placeBlock}
          colour={blockColour}
          shadow
        />
      ))}
      {groves.map((c, i) => (
        <Instanced key={i} items={c} geometry={geo.tree} material={mats.tree[0]} place={placeTree} shadow />
      ))}
      <Instanced items={tanked} geometry={geo.tank} material={mats.tank[0]} place={placeTank} />
      <Instanced items={domed} geometry={geo.dome} material={mats.dome[0]} place={placeDome} shadow />
      {mapped && <mesh geometry={mapped} material={mats.mapped[0]} castShadow receiveShadow />}
    </>
  )
}
