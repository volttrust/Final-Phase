import { describe, expect, it } from 'vitest'
import { HANDOFF, globeRadius, handoffSpan, project, tileOf, tileRect } from './geo'

describe('geo', () => {
  it('puts the twin origin at 0,0, east = +x, north = −z, 7 m per unit', () => {
    expect(project(36.7995, 10.179)).toEqual([0, 0])
    const [x, z] = project(36.7995 + 0.001, 10.179 + 0.001)
    expect(x).toBeCloseTo((0.001 * Math.cos((36.7995 * Math.PI) / 180) * 111320) / 7, 3)
    expect(z).toBeCloseTo((-0.001 * 110540) / 7, 3)
  })

  it('finds the zoom-14 tile under the origin, about 280 units wide', () => {
    const t = tileOf(36.7995, 10.179, 14)
    const r = tileRect(14, t.x, t.y)
    expect(r.x0).toBeLessThan(0)
    expect(r.x1).toBeGreaterThan(0)
    expect(r.z0).toBeLessThan(0)
    expect(r.z1).toBeGreaterThan(0)
    expect(r.x1 - r.x0).toBeGreaterThan(270)
    expect(r.x1 - r.x0).toBeLessThan(290)
  })

  it('hands off looking north-west at the twin isometric tilt', () => {
    expect(HANDOFF.bearing).toBe(-45)
    expect(HANDOFF.pitch).toBeCloseTo(54.74, 1)
    // zoom 13: ~7.7 m per pixel, one texel per pixel; a 1920-px view spans ~2100 units before FIT
    expect(handoffSpan(1920)).toBeGreaterThan(1400)
    expect(handoffSpan(1920)).toBeLessThan(2000)
  })
})

describe('globeRadius', () => {
  it('is the world width over 2π: 81.5 px at zoom 0, doubling each zoom', () => {
    expect(globeRadius(0)).toBeCloseTo(81.49, 2)
    expect(globeRadius(1.6) / globeRadius(0.6)).toBeCloseTo(2, 6)
  })
})
