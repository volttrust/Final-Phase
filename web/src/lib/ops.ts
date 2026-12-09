import { S } from '../strings.en'
import type { IncidentRow, SignalData, Verdict } from '../types'
import type { Band } from './format'

export interface QueueFilter {
  verdicts: Verdict[]
  bands: Band[]
  uncertainOnly: boolean
}

export const ALL_VERDICTS: Verdict[] = ['grid_event', 'equipment_fault', 'data_quality']
export const ALL_BANDS: Band[] = ['high', 'medium', 'low']
export const NO_FILTER: QueueFilter = { verdicts: ALL_VERDICTS, bands: ALL_BANDS, uncertainOnly: false }

/** The edge colour of a queue row; the row also names its verdict, so colour is never the only signal. */
export const VERDICT_TONE: Record<Verdict, string> = {
  grid_event: 'bg-sky-500',
  equipment_fault: 'bg-amber-500',
  data_quality: 'bg-red-400',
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
