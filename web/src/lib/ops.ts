import { S } from '../strings.en'
import type { IncidentRow, SignalData, Verdict } from '../types'
import type { BadgeVariant } from '@astryxdesign/core/Badge'
import type { Band } from './format'

export interface QueueFilter {
  verdicts: Verdict[]
  bands: Band[]
  uncertainOnly: boolean
}

export const ALL_VERDICTS: Verdict[] = ['grid_event', 'equipment_fault', 'data_quality']
export const ALL_BANDS: Band[] = ['high', 'medium', 'low']
export const NO_FILTER: QueueFilter = { verdicts: ALL_VERDICTS, bands: ALL_BANDS, uncertainOnly: false }

/**
 * One hue per verdict, the same in the queue's edge, the filter buttons and every verdict badge; the
 * verdict is always named too, so colour is never the only signal.
 */
export const VERDICT_TONE: Record<Verdict, { fill: string; badge: BadgeVariant }> = {
  grid_event: { fill: 'bg-sky-500', badge: 'blue' },
  equipment_fault: { fill: 'bg-amber-500', badge: 'orange' },
  data_quality: { fill: 'bg-rose-500', badge: 'red' },
}

const CONFIDENCE_TAIL = /,\s*(?:high|medium|low) confidence \(\d+(?:\.\d+)?\s?%\)\.?$/i

/** The headline without its trailing "…, medium confidence (82%)": the console shows confidence as a meter. */
export const withoutConfidence = (headline: string): string => headline.replace(CONFIDENCE_TAIL, '')

const SHORT_TIME = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})

/** "2025-05-10T06:00" → "10 May, 06:00"; the queue reads by day and hour, the year is the same throughout. */
export const queueTime = (t: string): string => SHORT_TIME.format(new Date(t))

/**
 * Names for an incident's alerts: the asset, plus the start time when two alerts share an asset, plus the
 * alert id if even that repeats, so no two buttons read the same.
 */
export function alertLabels(alerts: { id: string; asset: string; tStart: string }[]): Record<string, string> {
  const count = (key: (a: (typeof alerts)[number]) => string) => {
    const n = new Map<string, number>()
    for (const a of alerts) n.set(key(a), (n.get(key(a)) ?? 0) + 1)
    return (a: (typeof alerts)[number]) => n.get(key(a)) ?? 0
  }
  const byAsset = count((a) => a.asset)
  const timed = (a: (typeof alerts)[number]) => `${a.asset} · ${a.tStart.slice(11, 16)}`
  const byTime = count(timed)
  return Object.fromEntries(
    alerts.map((a) => [a.id, byAsset(a) < 2 ? a.asset : byTime(a) < 2 ? timed(a) : `${a.asset} · ${a.id}`]),
  )
}

/** The dashboard's filters: verdict, confidence band, and "uncertain only". */
export function filterQueue(rows: IncidentRow[], f: QueueFilter): IncidentRow[] {
  return rows.filter(
    (r) => f.verdicts.includes(r.verdict) && f.bands.includes(r.band) && (r.uncertain || !f.uncertainOnly),
  )
}

/** Incidents open at the twin's moment first: they are the "alerts to review" the twin shows. Order is kept. */
export function splitAtMoment(
  rows: IncidentRow[],
  moment: string,
): { open: IncidentRow[]; rest: IncidentRow[] } {
  const t = moment.slice(0, 16).replace(' ', 'T')
  const isOpen = (r: IncidentRow) => r.tStart <= t && r.tEnd > t
  return { open: rows.filter(isOpen), rest: rows.filter((r) => !isOpen(r)) }
}

/** Where an incident is: its one asset, or its feeder and how many meters or assets (as the dashboard words it). */
export function incidentWhere(r: Pick<IncidentRow, 'assets' | 'meters' | 'feeder'>): string {
  if (r.assets.length === 1) return r.assets[0]
  const feeder = r.feeder ?? ''
  return r.meters.length === r.assets.length
    ? S.ops.meters(feeder, r.meters.length)
    : S.ops.assets(feeder, r.assets.length)
}

export type SignalRow = Record<string, string | number | null>

/** Chart rows from the desk's signal: one row per time, one key per series. */
export function signalRows(s: SignalData): SignalRow[] {
  return s.t.map((t, i) => {
    const row: SignalRow = { t }
    for (const [name, values] of Object.entries(s.series)) row[name] = values[i] ?? null
    return row
  })
}
