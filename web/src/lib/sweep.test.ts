import { describe, expect, it } from 'vitest'
import { stepToward, sweepMix } from './sweep'

describe('truth sweep', () => {
  it('is all day at 0 and all night at 1', () => {
    for (const x of [-14, 0, 14]) {
      expect(sweepMix(0, x)).toBe(0)
      expect(sweepMix(1, x)).toBe(1)
    }
  })
  it('reaches the left side first', () => {
    expect(sweepMix(0.5, -10)).toBeGreaterThan(sweepMix(0.5, 10))
  })
  it('steps toward a goal without passing it', () => {
    expect(stepToward(0, 1, 0.3)).toBeCloseTo(0.3)
    expect(stepToward(0.9, 1, 0.3)).toBe(1)
    expect(stepToward(0.2, 0, 0.3)).toBe(0)
  })
})
