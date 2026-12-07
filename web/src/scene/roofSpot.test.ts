import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { roofSpot, widestGap } from './roofSpot'

const CAMERA = new THREE.Vector3(1, 1, 1)

/** A 1.2-wide gable roof: eaves at y = 0.6 (z = ±0.5), ridge at y = 0.975 (z = 0), plus its walls. */
function gable(): THREE.BufferGeometry {
  const quad = (a: number[], b: number[], c: number[], d: number[]) => [...a, ...b, ...c, ...a, ...c, ...d]
  const p = [
    ...quad([-0.6, 0.6, 0.5], [0.6, 0.6, 0.5], [0.6, 0.975, 0], [-0.6, 0.975, 0]), // front slope, faces +z
    ...quad([0.6, 0.6, -0.5], [-0.6, 0.6, -0.5], [-0.6, 0.975, 0], [0.6, 0.975, 0]), // back slope
    ...quad([-0.6, 0, 0.5], [0.6, 0, 0.5], [0.6, 0.6, 0.5], [-0.6, 0.6, 0.5]), // front wall
  ]
  return new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(p, 3))
}

const facing = (q: THREE.Quaternion) => new THREE.Vector3(0, 1, 0).applyQuaternion(q)

describe('roofSpot', () => {
  it('lays the panel flat on the slope that faces the camera', () => {
    const spot = roofSpot(gable(), CAMERA)!
    expect(
      facing(spot.quaternion)
        .toArray()
        .map((v) => +v.toFixed(2)),
    ).toEqual([0, 0.8, 0.6])
    expect(spot.position.z).toBeCloseTo(0.25 + 0.015 * 0.6, 3)
    // the slope's mid-height plus the lift
    expect(spot.position.y).toBeCloseTo(0.7875 + 0.015 * 0.8, 2)
    expect(spot.size[0]).toBeCloseTo(0.95, 2)
    expect(spot.size[1]).toBeCloseTo(0.375, 2)
  })

  it('picks the other slope when the camera is behind the house', () => {
    const spot = roofSpot(gable(), new THREE.Vector3(1, 1, -1))!
    expect(facing(spot.quaternion).z).toBeCloseTo(-0.6, 2)
    expect(spot.position.z).toBeCloseTo(-0.25 - 0.015 * 0.6, 3)
  })

  it('tilts a panel toward the camera on a flat roof, resting on the roof', () => {
    const box = new THREE.BoxGeometry(1, 0.8, 1).translate(0, 0.4, 0)
    const spot = roofSpot(box, CAMERA)!
    const n = facing(spot.quaternion)
    expect(n.y).toBeCloseTo(Math.cos(0.3), 3)
    expect(n.x).toBeGreaterThan(0.1)
    expect(n.z).toBeGreaterThan(0.1)
    expect(spot.position.y).toBeGreaterThan(0.8)
  })

  it('lies on one wing of a split roof, never across the gap between wings', () => {
    const slope = (x0: number, x1: number) => [
      ...[x0, 0.6, 0.5, x1, 0.6, 0.5, x1, 0.975, 0],
      ...[x0, 0.6, 0.5, x1, 0.975, 0, x0, 0.975, 0],
    ]
    // two separate +z slopes: a wide wing from x = -0.6 to 0.2, a narrow one from 0.5 to 0.8
    const geo = new THREE.BufferGeometry().setAttribute(
      'position',
      new THREE.Float32BufferAttribute([...slope(-0.6, 0.2), ...slope(0.5, 0.8)], 3),
    )
    const spot = roofSpot(geo, CAMERA)!
    expect(spot.position.x).toBeCloseTo(-0.2, 2)
    expect(spot.size[0]).toBeCloseTo(0.68, 2)
  })

  it('moves the panel beside a dormer that rises out of the slope', () => {
    const geo = gable()
    const p = [...(geo.getAttribute('position').array as Float32Array)]
    // a dormer front standing on the slope between x = -0.3 and 0, rising 0.2 above it
    p.push(...[-0.3, 0.75, 0.3, 0, 0.75, 0.3, 0, 0.95, 0.3])
    geo.setAttribute('position', new THREE.Float32BufferAttribute(p, 3))
    const spot = roofSpot(geo, CAMERA)!
    // the widest clear stretch is x = 0 to 0.6
    expect(spot.position.x).toBeCloseTo(0.3, 2)
    expect(spot.size[0]).toBeCloseTo(0.51, 2)
  })

  it('finds the widest stretch between blocked intervals', () => {
    expect(
      widestGap(0, 10, [
        [2, 3],
        [6, 7],
      ]),
    ).toEqual([3, 6])
    expect(widestGap(0, 10, [])).toEqual([0, 10])
    expect(widestGap(0, 10, [[-1, 4]])).toEqual([4, 10])
  })

  it('has no spot on a model with no roof at all', () => {
    const wall = new THREE.PlaneGeometry(1, 1)
    expect(roofSpot(wall, CAMERA)).toBeNull()
  })
})
