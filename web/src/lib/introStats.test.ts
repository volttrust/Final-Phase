import { describe, expect, it } from 'vitest'
import type { Home, Neighborhood } from '../types'
import { formatCoord, introStats } from './introStats'

const home = (hasPv: boolean) => ({ hasPv }) as Home
const nb = (homes: Home[], openAlerts: number) => ({ homes, openAlerts }) as Neighborhood

describe('introStats', () => {
  it('counts neighborhoods, meters, solar homes and open alerts across all neighborhoods', () => {
    const s = introStats([nb([home(true), home(false)], 3), nb([home(true), home(true), home(false)], 2)])
    expect(s).toEqual({ neighborhoods: 2, meters: 5, solar: 3, alerts: 5 })
  })

  it('is all zeros with no neighborhoods', () => {
    expect(introStats([])).toEqual({ neighborhoods: 0, meters: 0, solar: 0, alerts: 0 })
  })
})

describe('formatCoord', () => {
  it('writes latitude and longitude with hemispheres, four decimals', () => {
    expect(formatCoord(36.7995, 10.179)).toBe('36.7995° N · 10.1790° E')
    expect(formatCoord(-33.9, -70.25)).toBe('33.9000° S · 70.2500° W')
  })
})
