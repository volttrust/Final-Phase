import { describe, expect, it } from 'vitest'
import { avenueTiles, cityMesh, roadRibbons, waterAreas } from './cityLayout'
import { AVENUE_Z } from './layout'

describe('city', () => {
  it('lays one avenue under all three districts, with a crossroad at each', () => {
    const tiles = avenueTiles(3)
    const xs = tiles.map((t) => t.pos[0])
    expect(Math.min(...xs)).toBeLessThanOrEqual(-57)
    expect(Math.max(...xs)).toBeGreaterThanOrEqual(57)
    expect(tiles.every((t) => t.pos[2] === AVENUE_Z)).toBe(true)
    expect(tiles.filter((t) => t.kind === 'crossroad').map((t) => t.pos[0])).toEqual([-40, 0, 40])
  })

  it('extrudes every footprint upright into one geometry', () => {
    const sq = (x: number): [number, number][] => [
      [x, 0],
      [x + 1, 0],
      [x + 1, 1],
      [x, 1],
      [x, 0],
    ]
    const g = cityMesh({
      buildings: [
        { h: 1, ring: sq(100) },
        { h: 2, ring: sq(103) },
      ],
      attribution: '',
    })
    g.computeBoundingBox()
    const box = g.boundingBox!
    expect(box.max.y - box.min.y).toBeCloseTo(2)
    expect(box.min.x).toBeCloseTo(100)
    expect(box.max.z).toBeCloseTo(1)
    expect(box.min.z).toBeCloseTo(0)
  })
})

describe('street map', () => {
  it('turns a road into one flat ribbon of its width, a little longer than the road', () => {
    const g = roadRibbons([
      {
        w: 2,
        pts: [
          [0, 0],
          [10, 0],
        ],
      },
    ])
    g.computeBoundingBox()
    const b = g.boundingBox!
    expect(b.max.z - b.min.z).toBeCloseTo(2)
    expect(b.max.x - b.min.x).toBeCloseTo(12) // half a width past each end, so joins have no gaps
    expect(b.max.y - b.min.y).toBeCloseTo(0)
  })

  it('fills water rings flat on the ground', () => {
    const g = waterAreas([
      [
        [0, 0],
        [4, 0],
        [4, 3],
        [0, 0],
      ],
    ])
    g.computeBoundingBox()
    expect(g.boundingBox!.max.x).toBeCloseTo(4)
    expect(g.boundingBox!.max.z).toBeCloseTo(3)
    expect(g.boundingBox!.max.y - g.boundingBox!.min.y).toBeCloseTo(0)
  })
})
