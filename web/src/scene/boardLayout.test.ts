import { describe, expect, it } from 'vitest'
import { BOARD, boardRect, liftStep, pitPolygons } from './boardLayout'
import { neighborhoodOrigin } from './layout'

describe('boardRect', () => {
  it('holds the whole district, its plot centred two units west of the origin', () => {
    const [x] = neighborhoodOrigin(0, 3)
    const [x0, x1, z0, z1] = boardRect(0, 3)
    expect(x0).toBeLessThanOrEqual(x - 19)
    expect(x1).toBeGreaterThanOrEqual(x + 15)
    expect(z0).toBeLessThanOrEqual(-10)
    expect(z1).toBeGreaterThanOrEqual(10)
  })

  it('keeps the boards apart and clear of the avenue', () => {
    const a = boardRect(0, 3)
    const b = boardRect(1, 3)
    expect(a[1]).toBeLessThan(b[0])
    expect(a[3]).toBeLessThan(11.4)
  })
})

describe('pitPolygons', () => {
  // the camera looks along −(1, 1, 1): a point d below the ground lines up with the ground point (x + d, z + d)
  const [floor, west, north] = pitPolygons([0, 20, 0, 10], 3)

  it('shows the floor shifted away from the far walls by the depth', () => {
    expect(floor).toEqual([
      [3, 3],
      [20, 3],
      [20, 10],
      [3, 10],
    ])
  })

  it('splits the far walls along the corner diagonal', () => {
    expect(west).toEqual([
      [0, 0],
      [3, 3],
      [3, 10],
      [0, 10],
    ])
    expect(north).toEqual([
      [0, 0],
      [20, 0],
      [20, 3],
      [3, 3],
    ])
  })
})

describe('liftStep', () => {
  it('eases the boards up to the lift and back down, never past either end', () => {
    let y = 0
    for (let i = 0; i < 200; i++) y = liftStep(y, BOARD.lift, 1 / 60)
    expect(y).toBeCloseTo(BOARD.lift, 2)
    expect(liftStep(BOARD.lift, BOARD.lift, 1 / 60)).toBe(BOARD.lift)
    expect(liftStep(0.0001, 0, 1 / 60)).toBe(0)
  })
})
