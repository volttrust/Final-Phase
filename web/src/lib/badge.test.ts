import { describe, expect, it } from 'vitest'
import type { Neighborhood } from '../types'
import { badgeFor } from './badge'

const nb: Neighborhood = {
  id: 'n1',
  label: 'Neighborhood 1',
  seed: 42,
  transformerKva: 100,
  moment: '',
  openAlerts: 0,
  homes: [],
  runs: [],
}
const quiet = {
  newAlerts: 0,
  decided: false,
  confirmedHere: false,
  watching: [] as string[],
  upstreamText: null,
}

describe('badgeFor', () => {
  it('is all trusted when nothing is open', () => {
    expect(badgeFor(nb, quiet)).toEqual({ text: 'All trusted', tone: 'trusted' })
  })
  it('counts alerts already open at the moment', () => {
    expect(badgeFor({ ...nb, openAlerts: 2 }, quiet).text).toBe('2 alerts to review')
  })
  it('asks for review of a new attack until it is decided', () => {
    expect(badgeFor(nb, { ...quiet, newAlerts: 3 }).text).toBe('New alert to review')
    expect(badgeFor(nb, { ...quiet, newAlerts: 3, decided: true }).text).toBe('All trusted')
  })
  it('puts the upstream event first, then a confirmed attack, then watching', () => {
    const all = {
      ...quiet,
      upstreamText: 'Grid event · 82 %',
      confirmedHere: true,
      watching: ['coordinated false rise'],
    }
    expect(badgeFor(nb, all).tone).toBe('event')
    expect(badgeFor(nb, { ...all, upstreamText: null }).text).toBe('Attack confirmed')
    expect(badgeFor(nb, { ...all, upstreamText: null, confirmedHere: false }).text).toBe(
      'Watching: coordinated false rise',
    )
  })
})
