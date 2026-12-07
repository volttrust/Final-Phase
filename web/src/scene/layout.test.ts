import { describe, expect, it } from 'vitest'
import type { Home } from '../types'
import { GARDENS, HOUSE_MODELS, OLIVES, PLANTERS, SHRUBS, homeModel } from './layout'
import {
  FEEDER_Z,
  PALMS,
  homeHeight,
  homePosition,
  homesOnPhase,
  homesOnPole,
  neighborhoodOrigin,
  streetSide,
} from './layout'

const homes: Home[] = (['F1', 'F2'] as const).flatMap((feeder) =>
  Array.from({ length: 12 }, (_, i) => i + 1).flatMap((pole) =>
    ([0, 1] as const).map((side) => ({
      meterId: `${feeder}-${pole}-${side}`,
      feeder,
      pole,
      side,
      phase: (['A', 'B', 'C'] as const)[pole % 3],
      meterModel: 'MA-100',
      hasPv: false,
      pvKwp: 0,
      pvSource: null,
      pvTodayKwh: null,
      pvExpectedKwh: null,
      panelStatus: null,
      testable: 'ok' as const,
    })),
  ),
)

describe('layout', () => {
  it('gives every home its own place', () => {
    expect(new Set(homes.map((h) => homePosition(h).join())).size).toBe(48)
  })
  it('puts the two homes of a pole side by side, across the street', () => {
    const [a, b] = homesOnPole(homes, 'F1', 3)
    expect(homePosition(a)[0]).toBe(homePosition(b)[0])
    expect(homePosition(a)[2]).not.toBe(homePosition(b)[2])
  })
  it('keeps the feeders apart', () => {
    expect(Math.max(...homesOnPhase(homes, 'F1', 'A').map((h) => homePosition(h)[2]))).toBeLessThan(0)
    expect(Math.min(...homesOnPhase(homes, 'F2', 'A').map((h) => homePosition(h)[2]))).toBeGreaterThan(0)
  })
  it('centres the neighborhoods on the overview', () => {
    expect([0, 1, 2].map((i) => neighborhoodOrigin(i, 3)[0])).toEqual([-40, 0, 40])
  })
})

describe('street dressing', () => {
  it('gives every home a stable height between 1.0 and 1.7', () => {
    expect(homeHeight('M001')).toBe(homeHeight('M001'))
    for (let i = 1; i <= 48; i++) {
      const h = homeHeight(`M${String(i).padStart(3, '0')}`)
      expect(h).toBeGreaterThanOrEqual(1)
      expect(h).toBeLessThanOrEqual(1.7)
    }
    expect(new Set(Array.from({ length: 48 }, (_, i) => homeHeight(`M${i}`))).size).toBeGreaterThan(3)
  })

  it('puts the street-facing side of a home toward its feeder line', () => {
    const z = FEEDER_Z.F1
    expect(streetSide({ feeder: 'F1', side: 0 } as Home)).toBe(1)
    expect(streetSide({ feeder: 'F1', side: 1 } as Home)).toBe(-1)
    expect(z).toBe(-5)
  })

  it('keeps palms off the road and away from homes', () => {
    for (const [x, z] of PALMS) {
      for (const f of ['F1', 'F2'] as const) expect(Math.abs(z - FEEDER_Z[f])).toBeGreaterThan(1)
      expect(Math.abs(x)).toBeLessThanOrEqual(16)
    }
  })
})

describe('homes and gardens', () => {
  it('gives every home a stable model, and the street uses most of them', () => {
    expect(homeModel('M007')).toBe(homeModel('M007'))
    const used = new Set(
      Array.from({ length: 48 }, (_, i) => homeModel(`M${String(i + 1).padStart(3, '0')}`)),
    )
    expect(used.size).toBeGreaterThanOrEqual(6)
    for (const m of used) expect(HOUSE_MODELS[m].top).toBeGreaterThan(0.7)
  })

  it('keeps the gardens between the two back rows of homes', () => {
    for (const [x, z] of GARDENS) {
      expect(Math.abs(z) + 0.9).toBeLessThan(2.8)
      expect(Math.abs(x) + 1.8).toBeLessThan(13)
    }
  })

  it('keeps trees, shrubs and planters off the roads', () => {
    for (const [, z] of [...OLIVES, ...SHRUBS, ...PLANTERS])
      for (const z0 of Object.values(FEEDER_Z)) expect(Math.abs(z - z0)).toBeGreaterThan(1.05)
  })

  it('puts each planter in a gap between two homes, never on one', () => {
    for (const [x] of PLANTERS) expect(Math.abs(x) % 2).toBe(0)
  })
})
