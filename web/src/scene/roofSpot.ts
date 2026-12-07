import * as THREE from 'three'

/** Where a solar panel lies on a house: its centre, its turn, and its width × depth, in the house's own frame. */
export interface RoofSpot {
  position: THREE.Vector3
  quaternion: THREE.Quaternion
  size: [number, number]
}

const UP = new THREE.Vector3(0, 1, 0)
/** Slopes steeper than this are walls or dormer cheeks; flatter ones are flat roofs. */
const PITCHED = { min: 0.3, max: 0.97 }
/** A slope smaller than this is a dormer or porch, not a roof that can carry a panel. */
const MIN_AREA = 0.15
const MAX_PANEL: [number, number] = [0.95, 0.6]
const FLAT_TILT = 0.3
const LIFT = 0.015
/** Anything this far above a slope stands on it and would poke through a panel. */
const CLEAR = 0.03
const MIN_WIDTH = 0.3

interface Group {
  normal: THREE.Vector3
  area: number
  points: THREE.Vector3[]
}

type Tri = THREE.Vector3[]

function triangles(geometry: THREE.BufferGeometry): Tri[] {
  const pos = geometry.getAttribute('position')
  const index = geometry.getIndex()
  const count = index ? index.count : pos.count
  const at = (i: number) => new THREE.Vector3().fromBufferAttribute(pos, index ? index.getX(i) : i)
  const out: Tri[] = []
  for (let i = 0; i < count; i += 3) out.push([at(i), at(i + 1), at(i + 2)])
  return out
}

function faces(all: Tri[], keep: (n: THREE.Vector3) => boolean): Group[] {
  const key = (v: THREE.Vector3, digits: number) =>
    v
      .toArray()
      .map((x) => x.toFixed(digits))
      .join()
  // triangles sharing a normal, then split into pieces that touch: an L-shaped roof's
  // two wings both face +x, but a panel must lie on one of them, not across the valley
  const byNormal = new Map<string, { normal: THREE.Vector3; tris: THREE.Vector3[][] }>()
  const tri = new THREE.Triangle()
  for (const t of all) {
    const n = tri.set(t[0], t[1], t[2]).getNormal(new THREE.Vector3())
    if (!keep(n)) continue
    const k = key(n, 2)
    const g = byNormal.get(k) ?? { normal: n, tris: [] }
    g.tris.push(t)
    byNormal.set(k, g)
  }
  const groups: Group[] = []
  for (const { normal, tris } of byNormal.values()) {
    const parent = tris.map((_, i) => i)
    const root = (i: number): number => (parent[i] === i ? i : (parent[i] = root(parent[i])))
    const owner = new Map<string, number>()
    tris.forEach((t, i) =>
      t.forEach((p) => {
        const k = key(p, 3)
        const j = owner.get(k)
        if (j === undefined) owner.set(k, i)
        else parent[root(i)] = root(j)
      }),
    )
    const pieces = new Map<number, Group>()
    tris.forEach((t, i) => {
      const g = pieces.get(root(i)) ?? { normal, area: 0, points: [] }
      g.area += tri.set(t[0], t[1], t[2]).getArea()
      g.points.push(...t)
      pieces.set(root(i), g)
    })
    groups.push(...pieces.values())
  }
  return groups
}

/** The widest stretch of [lo, hi] that none of the blocked intervals cover. */
export function widestGap(lo: number, hi: number, blocked: [number, number][]): [number, number] {
  let best: [number, number] = [lo, lo]
  let from = lo
  for (const [a, b] of [...blocked].sort((x, y) => x[0] - y[0])) {
    if (a - from > best[1] - best[0]) best = [from, a]
    from = Math.max(from, b)
  }
  if (hi - from > best[1] - best[0]) best = [from, hi]
  return [Math.max(lo, best[0]), Math.min(hi, best[1])]
}

/**
 * A panel lying in the face group's plane, a little above it, centred on the widest stretch
 * across the slope that nothing rising out of the roof (a dormer, a chimney) crosses.
 */
function onPlane(g: Group, fill: [number, number], all: Tri[] = []): RoofSpot {
  const n = g.normal
  // across the slope (level), and up the slope; with n they make a right-handed frame (x, y, z) = (s, n, d)
  const s = new THREE.Vector3().crossVectors(UP, n)
  if (s.lengthSq() < 1e-6) s.set(1, 0, 0)
  s.normalize()
  const d = new THREE.Vector3().crossVectors(s, n).normalize()
  const range = (axis: THREE.Vector3) => {
    const v = g.points.map((p) => p.dot(axis))
    return [Math.min(...v), Math.max(...v)]
  }
  const [d0, d1] = range(d)
  const plane = g.points[0].dot(n)
  const [r0, r1] = range(s)
  const blocked = all
    .filter((t) => t.some((p) => p.dot(n) - plane > CLEAR))
    .filter((t) => t.some((p) => p.dot(d) > d0) && t.some((p) => p.dot(d) < d1))
    .map(
      (t) => [Math.min(...t.map((p) => p.dot(s))), Math.max(...t.map((p) => p.dot(s)))] as [number, number],
    )
    .filter(([a, b]) => b > r0 && a < r1)
  const gap = widestGap(r0, r1, blocked)
  // a roof cluttered end to end still carries a panel, over the whole slope
  const [s0, s1] = gap[1] - gap[0] >= MIN_WIDTH ? gap : [r0, r1]
  const position = new THREE.Vector3()
    .addScaledVector(s, (s0 + s1) / 2)
    .addScaledVector(d, (d0 + d1) / 2)
    .addScaledVector(n, plane + LIFT)
  const quaternion = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(s, n, d))
  const size: [number, number] = [
    Math.min(MAX_PANEL[0], (s1 - s0) * fill[0]),
    Math.min(MAX_PANEL[1], (d1 - d0) * fill[1]),
  ]
  return { position, quaternion, size }
}

/**
 * The best place for a solar panel on a house model: the largest roof slope that faces `toward`
 * (a direction in the house's own frame, e.g. the camera), weighted by how squarely it faces it.
 * A house with no usable slope gets a panel on its highest flat roof, tilted toward `toward`.
 */
export function roofSpot(geometry: THREE.BufferGeometry, toward: THREE.Vector3): RoofSpot | null {
  const view = toward.clone().setY(0).normalize()
  const all = triangles(geometry)
  const slopes = faces(all, (n) => n.y > PITCHED.min && n.y < PITCHED.max).filter((g) => g.area >= MIN_AREA)
  if (slopes.length > 0) {
    const score = (g: Group) => g.area * (0.3 + Math.max(0, g.normal.dot(view)))
    const best = slopes.reduce((a, b) => (score(b) > score(a) ? b : a))
    return onPlane(best, [0.85, 0.6], all)
  }
  const flats = faces(all, (n) => n.y >= PITCHED.max)
  if (flats.length === 0) return null
  const top = Math.max(...flats.flatMap((g) => g.points.map((p) => p.y)))
  const roof = flats.flatMap((g) => g.points).filter((p) => p.y > top - 0.02)
  const spot = onPlane({ normal: UP.clone(), area: 0, points: roof }, [0.6, 0.5])
  // tilt it to face `toward`, resting on its low edge
  const axis = new THREE.Vector3().crossVectors(UP, view).normalize()
  spot.quaternion.premultiply(new THREE.Quaternion().setFromAxisAngle(axis, FLAT_TILT))
  spot.position.y += (Math.sin(FLAT_TILT) * spot.size[1]) / 2
  return spot
}
