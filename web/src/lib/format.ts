import { S } from '../strings.en'
import type { Alert, Home, Run, Series, SizeUnit, UpstreamResult } from '../types'

export type Band = 'high' | 'medium' | 'low'

export const band = (c: number): Band => (c >= 0.85 ? 'high' : c >= 0.6 ? 'medium' : 'low')
export const pct = (c: number): string => `${Math.round(c * 100)} %`
export const shortTime = (iso: string): string => iso.slice(5, 16)

export function topAlert(x: { alerts: Alert[] }): Alert | null {
  return x.alerts.length ? [...x.alerts].sort((a, b) => b.confidence - a.confidence)[0] : null
}

export function flaggedMeters(run: Run | null | undefined): Set<string> {
  // a grid event is the network, not a reading: its homes are never shown as readings to check
  return new Set(
    (run?.alerts ?? [])
      .filter((a) => a.verdict !== 'grid_event')
      .map((a) => a.asset)
      .filter((a) => /^M\d+$/.test(a)),
  )
}

export const duration = (hours: number): string =>
  hours > 48 ? S.attack.days(Math.round(hours / 24)) : S.attack.hours(Math.round(hours))

/** The chip text of a recorded attack: its injected size with unit, then how long it lasted. */
export function attackDetail(r: { size: number | null; unit: SizeUnit | null; hours: number }): string {
  const d = duration(r.hours)
  return r.size === null || r.unit === null ? d : `${S.attack.size(r.size, r.unit)} · ${d}`
}

export function solarPercent(h: Home): number | null {
  if (h.pvTodayKwh === null || !h.pvExpectedKwh) return null
  return Math.round((100 * h.pvTodayKwh) / h.pvExpectedKwh)
}

/** First and last reading time of the attack, as they appear in the series. */
export function attackSpan(run: Run): [string, string] {
  const t = run.reported_series.t
  const i = Math.max(0, t.indexOf(run.meta.start))
  const j = Math.min(t.length - 1, i + Math.round(run.meta.hours * 4) - 1)
  return [t[i], t[j]]
}

export function valueAt(s: Series, iso: string, offset = 0): number | null {
  const i = s.t.indexOf(iso)
  return i < 0 ? null : (s.voltage_v[i + offset] ?? null)
}

export interface ChartRow {
  t: string
  true: number | null
  reported: number | null
  cleaned: number | null
}

export function chartRows(run: Run, padHours = 24): ChartRow[] {
  const t = run.reported_series.t
  const [a, b] = attackSpan(run)
  const i0 = Math.max(0, t.indexOf(a) - padHours * 4)
  const i1 = Math.min(t.length, t.indexOf(b) + 1 + padHours * 4)
  const rows: ChartRow[] = []
  for (let i = i0; i < i1; i++) {
    rows.push({
      t: t[i],
      true: run.true_series.voltage_v[i] ?? null,
      reported: run.reported_series.voltage_v[i] ?? null,
      cleaned: run.cleaned_series?.voltage_v[i] ?? null,
    })
  }
  return rows
}

export function upstreamLabel(up: UpstreamResult): string {
  const top = topAlert(up)
  return top ? `${S.verdicts[top.verdict]} · ${pct(top.confidence)}` : S.badge.noUpstreamAlert
}
