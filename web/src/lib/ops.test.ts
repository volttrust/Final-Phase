import { describe, expect, it } from 'vitest'
import type { IncidentRow } from '../types'
import { NO_FILTER, filterQueue, incidentWhere, signalRows, splitAtMoment } from './ops'

const row = (over: Partial<IncidentRow>): IncidentRow => ({
  id: 'AL00001',
  feeder: 'F1',
  verdict: 'data_quality',
  subtype: 'bias',
  verdicts: ['data_quality'],
  uncertain: false,
  confidence: 0.9,
  band: 'high',
  tStart: '2025-03-02T10:00',
  tEnd: '2025-03-02T14:00',
  detectedAt: '2025-03-02T10:15',
  nAlerts: 1,
  assets: ['M007'],
  meters: ['M007'],
  headline: 'M007 reads high',
  ...over,
})

describe('queue filters', () => {
  const rows = [row({ id: 'a' }), row({ id: 'b', verdict: 'grid_event', band: 'low', uncertain: true })]
  const ids = (r: IncidentRow[]) => r.map((x) => x.id)

  it('keeps everything with no filter', () => {
    expect(ids(filterQueue(rows, NO_FILTER))).toEqual(['a', 'b'])
  })
  it('drops a verdict that is switched off', () => {
    expect(ids(filterQueue(rows, { ...NO_FILTER, verdicts: ['data_quality'] }))).toEqual(['a'])
  })
  it('drops a band that is switched off', () => {
    expect(ids(filterQueue(rows, { ...NO_FILTER, bands: ['high'] }))).toEqual(['a'])
  })
  it('keeps only uncertain incidents when asked', () => {
    expect(ids(filterQueue(rows, { ...NO_FILTER, uncertainOnly: true }))).toEqual(['b'])
  })
})

describe("the twin's moment", () => {
  it('puts incidents open at the moment first and keeps the order of the rest', () => {
    const rows = [
      row({ id: 'later', tStart: '2025-09-01T00:00', tEnd: '2025-09-01T02:00' }),
      row({ id: 'open', tStart: '2025-08-21T12:00', tEnd: '2025-08-21T18:00' }),
      row({ id: 'earlier' }),
    ]
    const { open, rest } = splitAtMoment(rows, '2025-08-21 14:00:00')
    expect(open.map((r) => r.id)).toEqual(['open'])
    expect(rest.map((r) => r.id)).toEqual(['later', 'earlier'])
  })
  it('does not count an incident that ends exactly at the moment', () => {
    const rows = [row({ tStart: '2025-08-21T12:00', tEnd: '2025-08-21T14:00' })]
    expect(splitAtMoment(rows, '2025-08-21 14:00:00').open).toEqual([])
  })
})

describe('incident wording', () => {
  it('names one asset, or the feeder and a count', () => {
    expect(incidentWhere({ assets: ['M007'], meters: ['M007'], feeder: 'F1' })).toBe('M007')
    expect(incidentWhere({ assets: ['M001', 'M002'], meters: ['M001', 'M002'], feeder: 'F1' })).toBe(
      'F1 · 2 meters',
    )
    expect(incidentWhere({ assets: ['F2-A', 'M025'], meters: ['M025'], feeder: 'F2' })).toBe('F2 · 2 assets')
  })
})

describe('signal rows', () => {
  it('turns series columns into one row per time', () => {
    const signal = {
      channel: 'voltage_v',
      unit: 'Voltage (V)',
      t: ['t0', 't1'],
      series: { a: [1, null], b: [2, 3] },
      span: ['t0', 't1'] as [string, string],
    }
    expect(signalRows(signal)).toEqual([
      { t: 't0', a: 1, b: 2 },
      { t: 't1', a: null, b: 3 },
    ])
  })
})
