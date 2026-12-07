import type { Road } from './cityLayout'

export interface Lot {
  x: number
  z: number
  w: number
  d: number
  h: number
  shade: number
  tank: boolean
  dome: boolean
}

export interface Tree {
  x: number
  z: number
  s: number
}

export interface MedinaOptions {
  half: number
  cell: number
  /** Rectangles [x0, x1, z0, z1] left empty: the districts' pits. */
  clear: [number, number, number, number][]
}

const STOREY = 3 / 7

/** A stable pseudo-random number in [0, 1) for a grid cell. */
export function hash(i: number, j: number, salt = 0): number {
  let h = (i * 374761393 + j * 668265263 + salt * 2147483647) | 0
  h = Math.imul(h ^ (h >>> 13), 1274126177)
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296
}

function segDist(px: number, pz: number, ax: number, az: number, bx: number, bz: number): number {
  const dx = bx - ax
  const dz = bz - az
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (pz - az) * dz) / (dx * dx + dz * dz || 1)))
  return Math.hypot(px - ax - t * dx, pz - az - t * dz)
}

function inRing(x: number, z: number, ring: [number, number][]): boolean {
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, zi] = ring[i]
    const [xj, zj] = ring[j]
    if (zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) inside = !inside
  }
  return inside
}

/**
 * A dense whitewashed city on the real street network: one box per free grid cell, taller along the
 * main roads (the colonial grid) and low in between (the medina), with courtyards and roof tanks.
 */
export function medinaLots(
  roads: Road[],
  water: [number, number][][],
  taken: [number, number][][],
  o: MedinaOptions,
): { lots: Lot[]; trees: Tree[] } {
  const n = Math.ceil((2 * o.half) / o.cell)
  const at = (v: number) => Math.floor((v + o.half) / o.cell)
  const road = new Uint8Array(n * n)
  const main = new Float32Array(n * n).fill(Infinity)
  for (const { w, pts } of roads) {
    for (let k = 0; k + 1 < pts.length; k++) {
      const [ax, az] = pts[k]
      const [bx, bz] = pts[k + 1]
      const r = w / 2 + 0.35
      const reach = w >= 1.6 ? 6 : r
      const [i0, i1] = [at(Math.min(ax, bx) - reach), at(Math.max(ax, bx) + reach)]
      const [j0, j1] = [at(Math.min(az, bz) - reach), at(Math.max(az, bz) + reach)]
      if (i1 < 0 || j1 < 0 || i0 >= n || j0 >= n) continue
      for (let i = Math.max(0, i0); i <= Math.min(n - 1, i1); i++)
        for (let j = Math.max(0, j0); j <= Math.min(n - 1, j1); j++) {
          const cx = -o.half + (i + 0.5) * o.cell
          const cz = -o.half + (j + 0.5) * o.cell
          const d = segDist(cx, cz, ax, az, bx, bz)
          if (d < r) road[i * n + j] = 1
          if (w >= 1.6 && d < main[i * n + j]) main[i * n + j] = d
        }
    }
  }
  const boxed = (ring: [number, number][]) => {
    const xs = ring.map((p) => p[0])
    const zs = ring.map((p) => p[1])
    return { ring, box: [Math.min(...xs), Math.max(...xs), Math.min(...zs), Math.max(...zs)] }
  }
  // water, and the buildings OpenStreetMap does know, which are drawn as they are
  const blocked = [...water, ...taken].map(boxed)
  const lots: Lot[] = []
  const trees: Tree[] = []
  for (let i = 0; i < n; i++)
    for (let j = 0; j < n; j++) {
      if (road[i * n + j]) continue
      const x = -o.half + (i + 0.5) * o.cell
      const z = -o.half + (j + 0.5) * o.cell
      if (o.clear.some(([x0, x1, z0, z1]) => x > x0 && x < x1 && z > z0 && z < z1)) continue
      if (
        blocked.some(
          ({ ring, box }) => x > box[0] && x < box[1] && z > box[2] && z < box[3] && inRing(x, z, ring),
        )
      )
        continue
      // the city thins out towards a ragged edge instead of stopping in a square
      const edge = Math.hypot(x, z) / o.half
      if (edge > 0.7 && hash(i, j, 5) < (edge - 0.7) / 0.3) continue
      const r = hash(i, j)
      if (r < 0.1) {
        // a courtyard, often with a tree
        if (hash(i, j, 6) < 0.55) trees.push({ x, z, s: 0.7 + hash(i, j, 7) * 0.6 })
        continue
      }
      const nearMain = main[i * n + j] < 4
      const tall = hash(i, j, 8) < 0.015
      const storeys = tall
        ? 8 + Math.floor(hash(i, j, 1) * 6)
        : nearMain
          ? 3 + Math.floor(hash(i, j, 1) * 5)
          : 1 + Math.floor(hash(i, j, 1) * 3)
      const inset = 0.04 + hash(i, j, 2) * 0.12
      lots.push({
        x,
        z,
        w: o.cell - inset,
        d: o.cell - inset,
        h: storeys * STOREY,
        shade: hash(i, j, 3),
        tank: hash(i, j, 4) < 0.22,
        dome: !nearMain && hash(i, j, 9) < 0.008,
      })
    }
  return { lots, trees }
}
