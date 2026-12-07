import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import type { TunisCity } from '../types'
import { AVENUE_Z, neighborhoodOrigin, type Vec3 } from './layout'

/** A Kenney road tile is 1 × 1; the avenue uses them at this scale. */
export const TILE = 2
const PLOT_HALF = 18

export interface Tile {
  pos: Vec3
  kind: 'straight' | 'crossroad'
}

/** Road tiles along the avenue, from the first district's west edge to the last one's east edge. */
export function avenueTiles(count: number): Tile[] {
  const centres = Array.from({ length: count }, (_, i) => neighborhoodOrigin(i, count)[0])
  const from = Math.floor((centres[0] - PLOT_HALF) / TILE) * TILE
  const to = Math.ceil((centres[count - 1] + PLOT_HALF) / TILE) * TILE
  const tiles: Tile[] = []
  for (let x = from; x <= to; x += TILE) {
    tiles.push({ pos: [x, 0, AVENUE_Z], kind: centres.includes(x) ? 'crossroad' : 'straight' })
  }
  return tiles
}

/** Every footprint extruded to its height, standing on y = 0, merged into one geometry. */
export function cityMesh(city: TunisCity): THREE.BufferGeometry {
  const parts = city.buildings.map((b) => {
    // shape y = −z so that, once stood upright, the footprint lands where the ring says
    const shape = new THREE.Shape(b.ring.map(([x, z]) => new THREE.Vector2(x, -z)))
    const g = new THREE.ExtrudeGeometry(shape, { depth: b.h, bevelEnabled: false })
    g.rotateX(-Math.PI / 2)
    return g
  })
  const merged = mergeGeometries(parts)
  parts.forEach((g) => g.dispose())
  return merged ?? new THREE.BufferGeometry()
}

export interface Road {
  w: number
  pts: [number, number][]
}

/** Every road as flat ribbons on y = 0, one geometry: each segment a quad, run half a width past its ends. */
export function roadRibbons(roads: Road[]): THREE.BufferGeometry {
  const segments = roads.reduce((n, r) => n + Math.max(0, r.pts.length - 1), 0)
  const pos = new Float32Array(segments * 6 * 3)
  let i = 0
  const put = (x: number, z: number) => {
    pos[i++] = x
    pos[i++] = 0
    pos[i++] = z
  }
  for (const { w, pts } of roads) {
    const h = w / 2
    for (let k = 0; k + 1 < pts.length; k++) {
      const [x0, z0] = pts[k]
      const [x1, z1] = pts[k + 1]
      const len = Math.hypot(x1 - x0, z1 - z0) || 1
      const [dx, dz] = [((x1 - x0) / len) * h, ((z1 - z0) / len) * h]
      const [ax, az, bx, bz] = [x0 - dx, z0 - dz, x1 + dx, z1 + dz]
      // corners: a ± normal, b ± normal (normal = (−dz, dx))
      put(ax - dz, az + dx)
      put(ax + dz, az - dx)
      put(bx + dz, bz - dx)
      put(ax - dz, az + dx)
      put(bx + dz, bz - dx)
      put(bx - dz, bz + dx)
    }
  }
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3))
  return g
}

/** Water rings filled flat on y = 0, one geometry. */
export function waterAreas(rings: [number, number][][]): THREE.BufferGeometry {
  const parts = rings.map((ring) => {
    const g = new THREE.ShapeGeometry(new THREE.Shape(ring.map(([x, z]) => new THREE.Vector2(x, -z))))
    g.rotateX(-Math.PI / 2)
    return g
  })
  const merged = parts.length ? mergeGeometries(parts) : null
  parts.forEach((g) => g.dispose())
  return merged ?? new THREE.BufferGeometry()
}
