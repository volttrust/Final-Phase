import { expect, it } from 'vitest'
import { EASE } from './theme'

it('keeps every panel curve inside 0..1, so nothing overshoots', () => {
  for (const curve of Object.values(EASE)) {
    for (const v of curve) {
      expect(v).toBeGreaterThanOrEqual(0)
      expect(v).toBeLessThanOrEqual(1)
    }
  }
})
