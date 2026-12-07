import { type ComponentRef, memo, useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { Instance, Instances, Line, useGLTF, useTexture } from '@react-three/drei'
import { handoffSpan, tileOf, tileRect } from '../lib/geo'
import { stepToward } from '../lib/sweep'
import { COLORS, MOTION, REDUCED_MOTION } from '../theme'
import { getTunisStreets } from '../api'
import type { TunisCity, TunisStreets } from '../types'
import { TILE, avenueTiles, roadRibbons, waterAreas } from './cityLayout'
import { Rise } from './Rise'
import { Medina } from './Medina'
import { Pits } from './Boards'
import { lift } from './boardLayout'
import { useFormaPart } from './useParts'
import { AVENUE_Z, FIT, NB_SPACING, SUBSTATION_POS, TRANSFORMER_POS, neighborhoodOrigin } from './layout'

const MODELS = `${import.meta.env.BASE_URL}models/kenney/`
const ROAD = { straight: `${MODELS}roads/road-straight.glb`, crossroad: `${MODELS}roads/road-crossroad.glb` }
const MV_HEIGHT = 3.2

function firstMesh(scene: THREE.Object3D): THREE.Mesh {
  let mesh: THREE.Mesh | null = null
  scene.traverse((o) => {
    if (!mesh && (o as THREE.Mesh).isMesh) mesh = o as THREE.Mesh
  })
  if (!mesh) throw new Error('Kenney model has no mesh')
  return mesh
}

/** A satellite mosaic of bundled tiles: the files, where each sits, and the footprint in world units. */
function mosaic(z: number, north: number, south: number, west: number, east: number) {
  const nw = tileOf(north, west, z)
  const se = tileOf(south, east, z)
  const tiles = Array.from({ length: se.y - nw.y + 1 }, (_, j) =>
    Array.from({ length: se.x - nw.x + 1 }, (_, i) => ({ x: nw.x + i, y: nw.y + j })),
  ).flat()
  const a = tileRect(z, nw.x, nw.y)
  const b = tileRect(z, se.x, se.y)
  return {
    nw,
    cols: se.x - nw.x + 1,
    rows: se.y - nw.y + 1,
    tiles,
    urls: tiles.map((t) => `${import.meta.env.BASE_URL}tiles/sat/${z}/${t.x}/${t.y}.jpg`),
    rect: { x0: a.x0, z0: a.z0, x1: b.x1, z1: b.z1 },
  }
}
// sharp ground around the districts (zoom 14, as bundled by scripts/bundle_intro_tiles.py) ...
const NEAR = mosaic(14, 36.836, 36.763, 10.134, 10.224)
// ... over a wider, coarser ring (zoom 13), so the edge never shows at the hand-off zoom
const FAR = mosaic(13, 36.9, 36.7, 10.05, 10.31)

function toTexture(m: ReturnType<typeof mosaic>, images: THREE.Texture[]): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = m.cols * 256
  canvas.height = m.rows * 256
  const ctx = canvas.getContext('2d')
  m.tiles.forEach((t, i) =>
    ctx?.drawImage(images[i].image as CanvasImageSource, (t.x - m.nw.x) * 256, (t.y - m.nw.y) * 256),
  )
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.anisotropy = 8
  return tex
}

const DAY_TINT = new THREE.Color('#ffffff')
const HYBRID = { land: 0.85, water: 1, road: 1 }
// the street map the satellite fades into, under the whitewashed blocks: sand lanes between them
const MAP = {
  land: new THREE.Color('#d8cbb0'),
  road: new THREE.Color('#bfb197'),
  water: new THREE.Color('#9cc2cc'),
}

const NIGHT = new THREE.Color(COLORS.nightGround)

/** The medium-voltage line from the substation along the avenue, up `rise` to a district's transformer. */
function feederPoints(sx: number, sz: number, to: number, rise: number): [number, number, number][] {
  return [
    [sx, MV_HEIGHT, sz],
    [sx, MV_HEIGHT, AVENUE_Z + 1.4],
    [to, MV_HEIGHT, AVENUE_Z + 1.4],
    [to, MV_HEIGHT + rise, AVENUE_Z + 1.4],
    [to, MV_HEIGHT + rise, 1.2],
  ]
}

/** A medium-voltage line from the substation along the avenue, then up to a district's transformer on its board. */
function FeederLine({ from: [sx, sz], to }: { from: [number, number]; to: number }) {
  const line = useRef<ComponentRef<typeof Line>>(null)
  const at = useRef(-1)
  // the same array every render: drei's Line throws its material away (a shader rebuild) on new points
  const points = useMemo(() => feederPoints(sx, sz, to, 0), [sx, sz, to])
  useFrame(() => {
    if (!line.current || at.current === lift.y) return
    at.current = lift.y
    line.current.geometry.setPositions(feederPoints(sx, sz, to, lift.y).flat())
  })
  return <Line ref={line} points={points} color={COLORS.line} lineWidth={1.5} />
}

/** The city the districts belong to: real Tunis streets built up white, one avenue, the substation, the pits. */
// memo: opening or switching a district re-renders the twin, and the city never changes with it
export const City = memo(function City({
  city,
  count,
  truth,
}: {
  city: TunisCity | null
  count: number
  truth: boolean
}) {
  const ground = useRef<THREE.MeshBasicMaterial>(null)
  const farGround = useRef<THREE.MeshBasicMaterial>(null)
  const progress = useRef(truth ? 1 : 0)
  const [streets, setStreets] = useState<TunisStreets | null>(null)
  useEffect(() => {
    getTunisStreets().then(setStreets, () => setStreets(null))
  }, [])
  const roads = useMemo(() => (streets ? roadRibbons(streets.roads) : null), [streets])
  const waters = useMemo(() => (streets ? waterAreas(streets.water) : null), [streets])
  // one material per layer of the map, faded together
  const mapMats = useMemo(
    () =>
      (['land', 'water', 'road'] as const).map(
        (k) =>
          new THREE.MeshBasicMaterial({
            color: MAP[k],
            transparent: true,
            opacity: 0,
            depthWrite: false,
            toneMapped: false,
            side: THREE.DoubleSide, // road quads are wound either way
          }),
      ),
    [],
  )
  useFrame((state, dt) => {
    // the 10 m imagery blurs as the camera glides in: fade it into the crisp street map on the way
    const w = state.size.width
    const handoffZoom = w / (handoffSpan(w) * FIT)
    const overviewZoom = w / (count * NB_SPACING * FIT)
    // progress in proportion (log of zoom), like the camera's glide, and early: pixels blur from the first zoom-in
    const settled = THREE.MathUtils.clamp(
      Math.log(state.camera.zoom / handoffZoom) / Math.log(overviewZoom / handoffZoom) / 0.6,
      0,
      1,
    )
    const fade = streets ? settled : 0
    ;(['land', 'water', 'road'] as const).forEach((k, i) => {
      // hybrid: the satellite stays; only a light wash of land, the water and crisp roads go on top
      mapMats[i].opacity = fade * HYBRID[k]
      mapMats[i].color.copy(MAP[k]).lerp(NIGHT, progress.current * (k === 'road' ? 0.75 : 0.9))
    })
    const goal = truth ? 1 : 0
    progress.current = REDUCED_MOTION ? goal : stepToward(progress.current, goal, dt / MOTION.truthSeconds)
    ground.current?.color.copy(DAY_TINT).lerp(NIGHT, progress.current)
    farGround.current?.color.copy(DAY_TINT).lerp(NIGHT, progress.current)
  })
  // one instanced draw per model instead of one draw per tile
  const straight = firstMesh(useGLTF(ROAD.straight).scene)
  const crossroad = firstMesh(useGLTF(ROAD.crossroad).scene)
  const lamp = useFormaPart('lamp')
  const substation = useFormaPart('substation')
  const tiles = useMemo(() => avenueTiles(count), [count])
  const nearImages = useTexture(NEAR.urls)
  const farImages = useTexture(FAR.urls)
  const near = useMemo(() => toTexture(NEAR, nearImages), [nearImages])
  const far = useMemo(() => toTexture(FAR, farImages), [farImages])
  const lamps = tiles.filter((t, i) => t.kind === 'straight' && i % 4 === 0).map((t) => t.pos[0])
  const transformers = Array.from({ length: count }, (_, i) => {
    const [x] = neighborhoodOrigin(i, count)
    return x + TRANSFORMER_POS[0]
  })
  const [sx, , sz] = SUBSTATION_POS

  return (
    <group>
      {/* fills the screen: a cheap material, and no shadows (the boards take those) */}
      {[
        { m: FAR, tex: far, y: -0.04, ref: farGround },
        { m: NEAR, tex: near, y: -0.03, ref: ground },
      ].map(({ m, tex, y, ref }) => (
        <mesh
          key={y}
          rotation-x={-Math.PI / 2}
          position={[(m.rect.x0 + m.rect.x1) / 2, y, (m.rect.z0 + m.rect.z1) / 2]}
        >
          <planeGeometry args={[m.rect.x1 - m.rect.x0, m.rect.z1 - m.rect.z0]} />
          {/* unlit, untoned, unhazed: the exact pixels the map showed a moment ago */}
          <meshBasicMaterial ref={ref} map={tex} toneMapped={false} fog={false} />
        </mesh>
      ))}
      <mesh
        rotation-x={-Math.PI / 2}
        position={[(FAR.rect.x0 + FAR.rect.x1) / 2, -0.025, (FAR.rect.z0 + FAR.rect.z1) / 2]}
        material={mapMats[0]}
        renderOrder={1}
      >
        <planeGeometry args={[FAR.rect.x1 - FAR.rect.x0, FAR.rect.z1 - FAR.rect.z0]} />
      </mesh>
      {/* see-through layers don't hide each other by depth: draw land, then water, then roads */}
      {waters && <mesh geometry={waters} material={mapMats[1]} position-y={-0.022} renderOrder={2} />}
      {roads && <mesh geometry={roads} material={mapMats[2]} position-y={-0.02} renderOrder={3} />}
      <Pits count={count} truth={truth} />
      {(['straight', 'crossroad'] as const).map((kind) => {
        const part = kind === 'straight' ? straight : crossroad
        const list = tiles.filter((t) => t.kind === kind)
        return (
          <Instances
            key={kind}
            limit={list.length}
            geometry={part.geometry}
            material={part.material}
            receiveShadow
          >
            {list.map((t) => (
              <Instance key={t.pos[0]} position={t.pos} scale={TILE} />
            ))}
          </Instances>
        )
      })}
      <Instances limit={lamps.length} geometry={lamp.geometry} material={lamp.material} castShadow>
        {lamps.map((x) => (
          <Instance key={x} position={[x, 0, AVENUE_Z + TILE / 2 + 0.2]} rotation-y={Math.PI} />
        ))}
      </Instances>
      <mesh
        geometry={substation.geometry}
        material={substation.material}
        position={SUBSTATION_POS}
        castShadow
        receiveShadow
      />
      {transformers.map((tx) => (
        <FeederLine key={tx} from={[sx, sz - 1.5]} to={tx} />
      ))}
      {streets && (
        <Rise>
          <Medina streets={streets} city={city} count={count} truth={truth} />
        </Rise>
      )}
    </group>
  )
})

for (const url of [ROAD.straight, ROAD.crossroad]) useGLTF.preload(url)
