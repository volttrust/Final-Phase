import { describe, expect, it } from 'vitest'
import { hash, medinaLots, type MedinaOptions } from './medinaLayout'

const OPTS: MedinaOptions = { half: 30, cell: 1.5, clear: [] }
const square = (x0: number, z0: number, s: number): [number, number][] => [
  [x0, z0],
  [x0 + s, z0],
  [x0 + s, z0 + s],
  [x0, z0 + s],
  [x0, z0],
]

describe('medinaLots', () => {
  it('builds nothing on a road', () => {
    const road = { w: 2, pts: [[-30, 0] as [number, number], [30, 0] as [number, number]] }
    const { lots } = medinaLots([road], [], [], OPTS)
    expect(lots.length).toBeGreaterThan(100)
    expect(lots.every((l) => Math.abs(l.z) > 1)).toBe(true)
  })

  it('leaves the cleared rectangles, the water and the mapped buildings empty', () => {
    const { lots, trees } = medinaLots([], [square(10, 10, 8)], [square(-12, 4, 6)], {
      ...OPTS,
      clear: [[-5, 5, -5, 5]],
    })
    const inside = (x: number, z: number, x0: number, x1: number, z0: number, z1: number) =>
      x > x0 && x < x1 && z > z0 && z < z1
    for (const p of [...lots, ...trees]) {
      expect(inside(p.x, p.z, -5, 5, -5, 5)).toBe(false)
      expect(inside(p.x, p.z, 10, 18, 10, 18)).toBe(false)
      expect(inside(p.x, p.z, -12, -6, 4, 10)).toBe(false)
    }
  })

  it('is the same city every time', () => {
    const a = medinaLots([], [], [], OPTS)
    const b = medinaLots([], [], [], OPTS)
    expect(a).toEqual(b)
  })

  it('thins out towards a ragged edge rather than a square', () => {
    const { lots } = medinaLots([], [], [], { ...OPTS, half: 60 })
    const ring = (r0: number, r1: number) =>
      lots.filter((l) => Math.hypot(l.x, l.z) >= r0 && Math.hypot(l.x, l.z) < r1)
    const density = (r0: number, r1: number) => ring(r0, r1).length / (Math.PI * (r1 * r1 - r0 * r0))
    expect(density(48, 58)).toBeLessThan(density(0, 30) * 0.5)
    expect(lots.some((l) => Math.abs(l.x) > 58 && Math.abs(l.z) > 58)).toBe(false)
  })

  it('stands taller along the main roads than in the lanes between them', () => {
    const avenue = { w: 2.2, pts: [[-60, 0] as [number, number], [60, 0] as [number, number]] }
    const { lots } = medinaLots([avenue], [], [], { ...OPTS, half: 40 })
    const mean = (ls: typeof lots) => ls.reduce((s, l) => s + l.h, 0) / ls.length
    expect(mean(lots.filter((l) => Math.abs(l.z) < 4))).toBeGreaterThan(
      mean(lots.filter((l) => Math.abs(l.z) > 10)) * 1.5,
    )
  })
})

describe('hash', () => {
  it('spreads cells over [0, 1)', () => {
    const v = Array.from({ length: 1000 }, (_, i) => hash(i % 40, Math.floor(i / 40)))
    expect(Math.min(...v)).toBeGreaterThanOrEqual(0)
    expect(Math.max(...v)).toBeLessThan(1)
    expect(v.filter((x) => x < 0.5).length).toBeGreaterThan(400)
    expect(v.filter((x) => x < 0.5).length).toBeLessThan(600)
  })
})
