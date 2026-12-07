import * as THREE from 'three'
import { neighborhoodOrigin } from './layout'

/** How high the districts rise out of the city, and how thick the soil under them is. */
export const BOARD = { lift: 12, depth: 3, seconds: 1.6 } as const

export type Rect = [number, number, number, number]

/** The ground a district stands on, [x0, x1, z0, z1]: its plot sits two units west of its origin. */
export function boardRect(index: number, count: number): Rect {
  const [x] = neighborhoodOrigin(index, count)
  return [x - 20, x + 16, -11, 11]
}

type Poly = [number, number][]

/**
 * The hole a risen board leaves, drawn flat on the ground: the camera always looks along −(1, 1, 1),
 * so a point `depth` below the ground lines up with the ground point (x + depth, z + depth).
 * Returns the floor, then the west and north walls (the far ones, the only ones in view).
 */
export function pitPolygons([x0, x1, z0, z1]: Rect, depth: number): [Poly, Poly, Poly] {
  const [xd, zd] = [x0 + depth, z0 + depth]
  return [
    [
      [xd, zd],
      [x1, zd],
      [x1, z1],
      [xd, z1],
    ],
    [
      [x0, z0],
      [xd, zd],
      [xd, z1],
      [x0, z1],
    ],
    [
      [x0, z0],
      [x1, z0],
      [x1, zd],
      [xd, zd],
    ],
  ]
}

/** One frame of the boards easing toward `goal`; snaps when within a hair, so it settles exactly. */
export function liftStep(y: number, goal: number, dt: number): number {
  const next = THREE.MathUtils.damp(y, goal, 4 / BOARD.seconds, Math.min(dt, 0.1))
  return Math.abs(next - goal) < 0.002 ? goal : next
}

/** Where the boards are this frame, shared by everything that rides on them or reaches up to them. */
export const lift = { y: 0 }
