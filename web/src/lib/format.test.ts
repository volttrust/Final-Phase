import { describe, expect, it } from 'vitest'
import type { Home, Run } from '../types'
import { attackSpan, band, chartRows, flaggedMeters, pct, solarPercent, topAlert } from './format'

const t = Array.from({ length: 200 }, (_, i) => `2025-10-14 ${String(i)}`)
const series = (v: number) => ({ t, voltage_v: t.map(() => v), active_power_kw: t.map(() => 1) })
const alert = (asset: string, confidence: number) => ({
  alert_id: asset,
  asset,
  feeder: 'F1',
  phase: 'A',
  rule: 'r',
  subtype: 's',
  verdict: 'data_quality' as const,
  confidence,
  t_start: '',
  t_end: '',
  detected_at: null,
  rules_fired: ['r'],
})
const run: Run = {
  meta: {
    meter: 'M013',
    meters: ['M013'],
    attack: 'bias_voltage',
    eventId: 'EV0076',
    start: t[100],
    hours: 6,
    durationHours: 6,
    window_start: t[0],
    window_end: t[199],
    recorded: true,
  },
  alerts: [alert('M013', 0.7), alert('M008', 0.9), alert('F1-A', 0.95)],
  routing: [],
  true_series: series(236),
  reported_series: series(247),
  cleaned_series: null,
  explanations: {},
  evidence: {},
  pattern: null,
}

describe('format', () => {
  it('uses the Phase 1 confidence bands', () => {
    expect([band(0.85), band(0.849), band(0.6), band(0.599)]).toEqual(['high', 'medium', 'medium', 'low'])
    expect(pct(0.874)).toBe('87 %')
  })
  it('picks the most confident alert and flags only home meters', () => {
    expect(topAlert(run)?.asset).toBe('F1-A')
    expect([...flaggedMeters(run)].sort()).toEqual(['M008', 'M013'])
    expect(topAlert({ alerts: [] })).toBeNull()
    expect(flaggedMeters(null).size).toBe(0)
  })
  it('compares solar production with what the sun allowed', () => {
    const h = { pvTodayKwh: 9.1, pvExpectedKwh: 9.7 } as Home
    expect(solarPercent(h)).toBe(94)
    expect(solarPercent({ ...h, pvTodayKwh: null })).toBeNull()
    expect(solarPercent({ ...h, pvExpectedKwh: 0 })).toBeNull()
  })
  it('crops the chart to the attack plus a day each side', () => {
    expect(attackSpan(run)).toEqual([t[100], t[123]])
    const rows = chartRows(run, 24)
    expect(rows[0].t).toBe(t[4])
    expect(rows.at(-1)?.t).toBe(t[199])
    expect(rows[0]).toEqual({ t: t[4], true: 236, reported: 247, cleaned: null })
  })
})
