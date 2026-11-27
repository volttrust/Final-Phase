import { describe, expect, it } from 'vitest'
import type { Home } from '../types'
import { homePosition, homesOnPhase, homesOnPole, neighborhoodOrigin } from './layout'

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
