import { describe, expect, it } from 'vitest'
import { TUNIS_FAMILIES, recolorFamilies } from './tunisify'

const px = (...rgb: number[][]) => new Uint8ClampedArray(rgb.flatMap((c) => [...c, 255]))

describe('recolorFamilies', () => {
  it('turns the reference green into whitewash and the reference purple into Tunis blue', () => {
    const d = px([97, 203, 139], [168, 120, 232])
    recolorFamilies(d, TUNIS_FAMILIES)
    expect([...d]).toEqual([236, 231, 220, 255, 31, 111, 178, 255])
  })

  it('keeps shading: a darker green becomes a darker whitewash', () => {
    const d = px([61, 167, 122])
    recolorFamilies(d, TUNIS_FAMILIES)
    expect(d[0]).toBeLessThan(236)
    expect(d[0]).toBeGreaterThan(150)
    expect(d[0]).toBeGreaterThan(d[2] - 20)
  })

  it('leaves greys, oranges and blues alone', () => {
    const d = px([142, 149, 179], [255, 126, 68], [103, 148, 217], [81, 85, 102])
    const before = [...d]
    recolorFamilies(d, TUNIS_FAMILIES)
    expect([...d]).toEqual(before)
  })
})
