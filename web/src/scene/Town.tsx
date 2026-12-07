import { useMemo, type RefObject } from 'react'
import * as THREE from 'three'
import { useFrame, type ThreeEvent } from '@react-three/fiber'
import { Instance, Instances, useGLTF } from '@react-three/drei'
import { COLORS } from '../theme'
import type { Home } from '../types'
import {
  GARDENS,
  HOUSE_MODELS,
  OLIVES,
  PALMS,
  PALM_MODELS,
  PLANTERS,
  SHRUBS,
  STREET,
  homeModel,
} from './layout'
import { type Part, formaUrl, useParts } from './useParts'
import { roofSpot } from './roofSpot'
import { TUNIS_FAMILIES, recolorFamilies } from '../lib/tunisify'

const ROAD = `${import.meta.env.BASE_URL}models/kenney/roads/road-straight.glb`

export interface HomeSlot {
  home: Home
  index: number
  position: [number, number, number]
  facing: 1 | -1
}

const SUBURBAN = `${import.meta.env.BASE_URL}models/kenney/suburban/`
const HOME_URLS = HOUSE_MODELS.map((m) => `${SUBURBAN}${m.file}.glb`)
const tunisified = new WeakSet<THREE.Texture>()

/** Repaints a Kenney palette texture once: green roofs whitewashed, purple trim in Tunis blue. */
function tunisify(material: THREE.Material): THREE.Material {
  const map = (material as THREE.MeshStandardMaterial).map
  const image = map?.image as CanvasImageSource | undefined
  if (!map || !image || tunisified.has(map)) return material
  const { width, height } = image as { width: number; height: number }
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) return material
  ctx.drawImage(image, 0, 0)
  const pixels = ctx.getImageData(0, 0, width, height)
  recolorFamilies(pixels.data, TUNIS_FAMILIES)
  ctx.putImageData(pixels, 0, 0)
  const next = new THREE.CanvasTexture(canvas)
  next.colorSpace = THREE.SRGBColorSpace
  next.flipY = map.flipY
  next.magFilter = map.magFilter
  next.minFilter = map.minFilter
  tunisified.add(next)
  ;(material as THREE.MeshStandardMaterial).map = next
  material.needsUpdate = true
  return material
}

const UP = new THREE.Vector3(0, 1, 0)
/** The world camera looks from +x +z; a home turned to face −z sees it from −x −z. */
const TOWARD = { 1: new THREE.Vector3(1, 1, 1), [-1]: new THREE.Vector3(-1, 1, -1) } as const

let cells: THREE.Texture | null = null
/** A 6 × 3 grid of cells in a light frame, in greys, so the panel instance's colour tints it. */
function panelTexture(): THREE.Texture {
  if (cells) return cells
  const c = document.createElement('canvas')
  c.width = 192
  c.height = 96
  const ctx = c.getContext('2d')
  if (ctx) {
    ctx.fillStyle = '#e8edf2'
    ctx.fillRect(0, 0, c.width, c.height)
    ctx.fillStyle = '#7d8a99'
    for (let i = 0; i < 6; i++) for (let j = 0; j < 3; j++) ctx.fillRect(8 + i * 30, 8 + j * 27, 26, 23)
  }
  cells = new THREE.CanvasTexture(c)
  cells.colorSpace = THREE.SRGBColorSpace
  cells.anisotropy = 4
  return cells
}

export interface PanelSlot {
  meterId: string
  index: number
}

/**
 * The homes: one instanced draw per house model, each instance tintable for flags and the truth view.
 * Solar panels lie flush on the roof slope that faces the camera, sized to that slope.
 */
export function Homes({
  slots,
  panels,
  register,
  registerPanel,
  onPick,
  onHover,
}: {
  slots: HomeSlot[]
  panels: PanelSlot[]
  register: (index: number, instance: unknown) => void
  registerPanel: (index: number, instance: unknown) => void
  onPick: (h: Home) => (e: ThreeEvent<MouseEvent>) => void
  onHover: (on: boolean) => () => void
}) {
  const gltfs = useGLTF(HOME_URLS)
  const parts = useMemo(
    () =>
      gltfs.map((g) => {
        let mesh: THREE.Mesh | null = null
        g.scene.traverse((o) => {
          if (!mesh && (o as THREE.Mesh).isMesh) mesh = o as THREE.Mesh
        })
        const m = mesh as THREE.Mesh | null
        // each neighborhood fades its own materials, so it needs its own copies
        return m ? { geometry: m.geometry, material: tunisify(m.material as THREE.Material).clone() } : null
      }),
    [gltfs],
  )
  const byModel = useMemo(() => {
    const groups: HomeSlot[][] = HOUSE_MODELS.map(() => [])
    slots.forEach((s) => groups[homeModel(s.home.meterId)].push(s))
    return groups
  }, [slots])
  const panelMaterial = useMemo(
    () => new THREE.MeshStandardMaterial({ map: panelTexture(), metalness: 0.3, roughness: 0.35 }),
    [],
  )
  const placed = useMemo(() => {
    const bySlot = new Map(slots.map((s) => [s.home.meterId, s]))
    const turn = new THREE.Quaternion()
    return panels.flatMap((p) => {
      const slot = bySlot.get(p.meterId)
      const part = slot && parts[homeModel(p.meterId)]
      const spot = slot && part ? roofSpot(part.geometry, TOWARD[slot.facing]) : null
      if (!slot || !spot) return []
      turn.setFromAxisAngle(UP, slot.facing === 1 ? 0 : Math.PI)
      const position = spot.position
        .clone()
        .applyQuaternion(turn)
        .add(new THREE.Vector3(...slot.position))
      const quaternion = turn.clone().multiply(spot.quaternion)
      return [{ ...p, position, quaternion, scale: [spot.size[0], 1, spot.size[1]] as const }]
    })
  }, [panels, slots, parts])

  return (
    <>
      {byModel.map((group, m) => {
        const part = parts[m]
        if (!part || group.length === 0) return null
        return (
          <Instances
            key={m}
            limit={group.length}
            geometry={part.geometry}
            material={part.material}
            castShadow
            receiveShadow
          >
            {group.map((s) => (
              <Instance
                key={s.home.meterId}
                ref={(el) => register(s.index, el)}
                position={s.position}
                rotation-y={s.facing === 1 ? 0 : Math.PI}
                color={COLORS.house}
                onClick={onPick(s.home)}
                onPointerOver={onHover(true)}
                onPointerOut={onHover(false)}
              />
            ))}
          </Instances>
        )
      })}
      {placed.length > 0 && (
        <Instances limit={placed.length} material={panelMaterial} castShadow>
          <boxGeometry args={[1, 0.025, 1]} />
          {placed.map((p) => (
            <Instance
              key={p.meterId}
              ref={(el) => registerPanel(p.index, el)}
              position={p.position}
              quaternion={p.quaternion}
              scale={[...p.scale]}
              color={COLORS.roof}
            />
          ))}
        </Instances>
      )}
    </>
  )
}

const STREET_URLS = [ROAD, formaUrl('pole'), formaUrl('lamp'), formaUrl('sidewalk')]
const TILE_XS = Array.from({ length: 13 }, (_, i) => -12 + i * 2)
const WALK_XS = Array.from({ length: 14 }, (_, i) => -13 + i * 2)
const LAMP_XS = [-10, -6, -2, 2, 6, 10]
const WALK_Z = (STREET.roadHalf + STREET.walkHalf) / 2

export interface PoleSlot {
  key: string
  position: [number, number, number]
  onPick: (e: ThreeEvent<MouseEvent>) => void
}

/** Each feeder street: road tiles, kerbed pavements, concrete poles carrying the feeder, lamps opposite. */
export function Streets({
  streets,
  poles,
  lampZ,
  onHover,
}: {
  streets: number[]
  poles: PoleSlot[]
  lampZ: number
  onHover: (on: boolean) => () => void
}) {
  const [road, pole, lamp, walk] = useParts(STREET_URLS)
  if (!road || !pole || !lamp || !walk) return null
  return (
    <>
      <Instances
        limit={streets.length * TILE_XS.length}
        geometry={road.geometry}
        material={road.material}
        receiveShadow
      >
        {streets.flatMap((z) =>
          TILE_XS.map((x) => <Instance key={`${x},${z}`} position={[x, 0.03, z]} scale={[2, 1, 1.3]} />),
        )}
      </Instances>
      {/* the pavement's kerb faces the road on both sides */}
      <Instances
        limit={streets.length * WALK_XS.length * 2}
        geometry={walk.geometry}
        material={walk.material}
        receiveShadow
      >
        {streets.flatMap((z) =>
          WALK_XS.flatMap((x) => [
            <Instance key={`${x},${z},-`} position={[x, 0.02, z - WALK_Z]} />,
            <Instance key={`${x},${z},+`} position={[x, 0.02, z + WALK_Z]} rotation-y={Math.PI} />,
          ]),
        )}
      </Instances>
      <Instances limit={poles.length} geometry={pole.geometry} material={pole.material} castShadow>
        {poles.map((p) => (
          <Instance
            key={p.key}
            position={p.position}
            onClick={p.onPick}
            onPointerOver={onHover(true)}
            onPointerOut={onHover(false)}
          />
        ))}
      </Instances>
      <Instances
        limit={streets.length * LAMP_XS.length}
        geometry={lamp.geometry}
        material={lamp.material}
        castShadow
      >
        {streets.flatMap((z) =>
          LAMP_XS.map((x) => <Instance key={`${x},${z}`} position={[x, 0, z - lampZ]} />),
        )}
      </Instances>
    </>
  )
}

const GREEN_URLS = [...PALM_MODELS, 'olive', 'shrub', 'planter', 'garden'].map(formaUrl)

function Many({ part, at, shadow = true }: { part: Part | null; at: [number, number][]; shadow?: boolean }) {
  if (!part || at.length === 0) return null
  return (
    <Instances
      limit={at.length}
      geometry={part.geometry}
      material={part.material}
      castShadow={shadow}
      receiveShadow
    >
      {at.map(([x, z]) => (
        // a stable turn per spot, so repeated trees don't look stamped
        <Instance key={`${x},${z}`} position={[x, 0, z]} rotation-y={((x * 7 + z * 13) % 6) * 1.05} />
      ))}
    </Instances>
  )
}

/** Palms in three heights, olives, shrubs, potted plants between the homes, and walled courtyard gardens. */
const DAY = new THREE.Color('#ffffff')
const NIGHT = new THREE.Color(COLORS.houseNight)

/** `night` runs 0 (day) to 1 (truth view): the pale garden paving dims with the homes. */
export function Greenery({ night }: { night: RefObject<number> }) {
  const parts = useParts(GREEN_URLS)
  const [olive, shrub, planter, garden] = parts.slice(PALM_MODELS.length)
  useFrame(() => {
    const m = garden?.material as THREE.MeshStandardMaterial | undefined
    m?.color.copy(DAY).lerp(NIGHT, night.current ?? 0)
  })
  return (
    <>
      {PALM_MODELS.map((_, k) => (
        <Many key={k} part={parts[k]} at={PALMS.filter((_, i) => i % PALM_MODELS.length === k)} />
      ))}
      <Many part={olive} at={OLIVES} />
      <Many part={shrub} at={SHRUBS} shadow={false} />
      <Many part={planter} at={PLANTERS} shadow={false} />
      {garden && (
        <Instances
          limit={GARDENS.length}
          geometry={garden.geometry}
          material={garden.material}
          receiveShadow
          castShadow
        >
          {GARDENS.map(([x, z]) => (
            <Instance key={`${x},${z}`} position={[x, 0, z]} />
          ))}
        </Instances>
      )}
    </>
  )
}

HOME_URLS.forEach((u) => useGLTF.preload(u))
STREET_URLS.forEach((u) => useGLTF.preload(u))
GREEN_URLS.forEach((u) => useGLTF.preload(u))
