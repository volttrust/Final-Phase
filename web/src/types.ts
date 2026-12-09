export type Verdict = 'grid_event' | 'equipment_fault' | 'data_quality'
export type Testable = 'ok' | 'no_collected_readings' | 'alert_already_running'
/** Unit of an injected size, from events.csv params: volts, per-unit supply rise, or a reading multiplier. */
export type SizeUnit = 'V' | 'pu' | 'x'

export interface Home {
  meterId: string
  feeder: 'F1' | 'F2'
  pole: number
  side: 0 | 1
  phase: 'A' | 'B' | 'C'
  meterModel: string
  hasPv: boolean
  pvKwp: number
  pvSource: 'inverter_optin' | 'estimated' | null
  pvTodayKwh: number | null
  pvExpectedKwh: number | null
  panelStatus: string | null
  testable: Testable
}

/** A recorded run: one injected problem of this neighborhood's simulated year and what Phase 1 did about it. */
export interface RunRef {
  id: string
  meter: string // the home the run is shown on
  meters: string[] // every home the problem involved; selecting any of them offers the run
  attack: string
  start: string
  hours: number // how long the problem lasted
  size: number | null // injected size; null when the problem has none (a frozen meter)
  unit: SizeUnit | null
  file: string
}

export interface Neighborhood {
  id: string
  label: string
  seed: number
  transformerKva: number
  moment: string
  openAlerts: number
  homes: Home[]
  runs: RunRef[]
}

export interface Series {
  t: string[]
  voltage_v: (number | null)[]
  active_power_kw: (number | null)[]
}

export interface Alert {
  alert_id: string
  asset: string
  feeder: string | null
  phase: string | null
  rule: string
  subtype: string
  verdict: Verdict
  confidence: number
  t_start: string
  t_end: string
  detected_at: string | null
  rules_fired: string[]
}

export interface Routing {
  alert_id: string
  tier: string | null
  rule: string | null
  tier_description?: string
  error?: string
}

export interface Explanation {
  headline: string
  saw: string
  why: string
  check: string
  notes: string[]
}

export interface EvidenceRow {
  rule: string
  measured: string
  allowed: string
}

export interface Pattern {
  key: string
  attack: string
  verdict: Verdict
  subtype: string
  nMeters: number
  hours: number
}

export interface RunMeta {
  meter: string
  meters: string[]
  attack: string
  eventId: string
  size: number | null
  unit: SizeUnit | null
  start: string
  hours: number // hours shown on the chart (long problems are capped at 72)
  durationHours: number
  window_start: string
  window_end: string
  recorded: boolean
}

export interface Run {
  meta: RunMeta
  alerts: Alert[]
  routing: Routing[]
  true_series: Series
  reported_series: Series
  cleaned_series: Series | null
  explanations: Record<string, Explanation>
  evidence: Record<string, EvidenceRow[]>
  pattern: Pattern | null
  witness?: Witness
}

/** Each other neighborhood's shared per-unit voltage over the run window (the vote runs only). */
export interface Witness {
  t: string[]
  [peer: string]: (number | null)[] | string[]
}

/** Real Tunis streets and water around the districts (OpenStreetMap), in world units. */
export interface TunisStreets {
  roads: { w: number; pts: [number, number][] }[]
  water: [number, number][][]
  attribution: string
}

/** Real central-Tunis footprints around the districts (OpenStreetMap), in world units. */
export interface TunisCity {
  buildings: { h: number; ring: [number, number][] }[]
  attribution: string
}

export interface UpstreamResult {
  alerts: Alert[]
  routing: Routing[]
  explanations: Record<string, Explanation>
}

export interface UpstreamEvent {
  start: string
  hours: number
  risePu: number
  neighborhoods: Record<string, UpstreamResult>
}

/** The operator desk (scripts/arena_server.py → app/operator_api.py). */
export interface OpsNeighborhood {
  id: string
  label: string
  ready: boolean
  error: string | null
}

export interface OpsStatus {
  neighborhoods: OpsNeighborhood[]
}

/** One queue row: an incident is one cause on one feeder, possibly many alerts (B1). */
export interface IncidentRow {
  id: string
  feeder: string | null
  verdict: Verdict
  subtype: string
  verdicts: Verdict[] // more than one when the conformal set is uncertain
  uncertain: boolean
  confidence: number
  band: 'high' | 'medium' | 'low'
  tStart: string // YYYY-MM-DDTHH:MM
  tEnd: string
  detectedAt: string | null
  nAlerts: number
  assets: string[]
  meters: string[]
  headline: string
}

export interface OpsQueue {
  incidents: IncidentRow[]
  nAlerts: number
}

export interface SignalData {
  channel: string
  unit: string
  t: string[]
  series: Record<string, (number | null)[]>
  span: [string, string]
}

export interface IncidentFocus {
  id: string
  asset: string
  tStart: string
  tEnd: string
  detectedAt: string | null
  verdict: Verdict
  verdicts: Verdict[]
  uncertain: boolean
  confidence: number
  band: 'high' | 'medium' | 'low'
  explanation: Explanation
  evidence: EvidenceRow[]
  signal: SignalData
  shap: { signal: string; value: number | null }[] | null
  suspects: { meter: string; weak: boolean }[] | null
}

export interface MemberAlert {
  id: string
  asset: string
  tStart: string
  verdict: Verdict
  verdicts: Verdict[]
  uncertain: boolean
  confidence: number
}

export interface RuleConfidence {
  rule: string
  cell: string
  table: number
  confidence: number
  approved: number
  overridden: number
  nextGoesToPerson: boolean
}

export interface LogHistory {
  rows: { at: string; actor: string; action: string; reason: string }[]
  versions: string
  window: { meters: number; start: string; end: string }
  snapshot: { file: string; sha256: string }
  logOk: boolean
}

export interface IncidentDetail {
  id: string
  feeder: string | null
  nAlerts: number
  alerts: MemberAlert[]
  focus: IncidentFocus
  routing: { tier: string; tierText: string; reason: string }
  ruleConfidence: RuleConfidence[]
  ownerMessage: string | null
  canUndo: boolean
  history: LogHistory
}

export type OpsChoice = 'approve' | 'override' | 'escalate' | 'undo'

export interface Learning {
  rule: string
  cell: string
  old: number
  new: number
  approved: number
  overridden: number
  nextGoesToPerson: boolean
}

export interface DecisionResult {
  logged: string // the choice, or "undo_refused"
  learning: Learning[]
  undoWindowMinutes: number
  history: LogHistory
}
