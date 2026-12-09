import type { SizeUnit, Verdict } from './types'

/** The Phase 1 operator dashboard (Streamlit), offered when this browser has no WebGL. */
export const DASHBOARD_URL = 'http://localhost:8501'

export const S = {
  appTitle: 'VoltTrust twin',
  neighborhoods: 'Neighborhoods',
  loading: 'Loading the neighborhoods…',
  noWebgl: 'This screen needs WebGL, which this browser does not provide.',
  openDashboard: 'Open the operator dashboard instead',
  minimise: 'Minimise',
  showTruth: 'Show the truth',
  stageMode: 'Stage mode',
  resetNeighborhood: 'Reset this neighborhood',
  upstreamEvent: 'Upstream event',
  upstreamComing: 'Coming with the simulator step',
  errors: {
    missingFile: (file: string) => `Could not load ${file}. Run scripts/export_twin_fixtures.py first.`,
    unreadableFile: (file: string) => `${file} is not valid JSON. Run scripts/export_twin_fixtures.py again.`,
    liveDown: 'The live Arena stopped answering. Recorded attacks still work.',
  },
  homes: (n: number, solar: number) => `${n} homes · ${solar} with solar`,
  badge: {
    allTrusted: 'All trusted',
    toReview: (n: number) => (n === 1 ? '1 alert to review' : `${n} alerts to review`),
    newAlert: 'New alert to review',
    confirmed: 'Attack confirmed',
    watching: (label: string) => `Watching: ${label}`,
    noUpstreamAlert: 'No alert',
  },
  steg: 'Same pattern confirmed in 3 neighborhoods: a person at STEG has been alerted',
  watchingFrom: (label: string) => `No readings, meter numbers or times left ${label}.`,
  steps: {
    label: 'From home to verdict',
    pick: 'Pick a home',
    attack: 'Choose an attack',
    verdict: 'Read the verdict',
    waiting: 'The verdict appears here once an attack runs.',
  },
  selection: {
    search: 'Find a home (M001…)',
    none: 'Click a home or a pole, or pick a home from the list.',
    noMatch: 'No home with that number.',
    where: (f: string, pole: number, phase: string) => `Feeder ${f.slice(1)}, pole ${pole}, phase ${phase}`,
    meterModel: 'Meter model',
    solarTag: 'solar',
    solar: 'Rooftop solar',
    panelSize: (kwp: number) => `${kwp.toFixed(1)} kWp`,
    sourceInverter: 'Production shared by the inverter',
    sourceEstimated: 'Production estimated from the net meter',
    today: (kwh: number, pct: number) =>
      `Today about ${kwh.toFixed(1)} kWh, ${pct} % of what the sun allowed (simulated)`,
    panelOk: 'Panels OK',
    panelAlert: (subtype: string) => `Panel alert: ${subtype.replaceAll('_', ' ')}`,
    noReadings: "This home's readings never arrived. VoltTrust treats that as a collection gap, not a fault.",
    alertRunning: 'Another alert is already open on this home at this moment.',
    selectPhase: (f: string, phase: string) => `Select all of ${f}-${phase}`,
    pole: (f: string, pole: number) => `Pole ${pole} on feeder ${f.slice(1)}`,
    phase: (f: string, phase: string) => `Feeder ${f.slice(1)}, phase ${phase}`,
  },
  attack: {
    inject: 'Show the result',
    running: 'Loading the recorded result…',
    computing: 'Running the detector on this home now…',
    recordedNote: "Recorded attacks from this neighborhood's simulated year, as Phase 1 judged them.",
    liveHint: 'Start the live Arena (python scripts/demo.py) to attack any home now.',
    modeRecorded: 'Recorded',
    modeLive: 'Live',
    liveNote:
      'Live: pick one home and any data attack. It runs through the detector now, at a quiet moment in the test months. The supply step stays recorded.',
    notPreRun: 'No recorded attack of this kind on this home',
    size: (size: number, unit: SizeUnit) =>
      unit === 'x' ? `×${size}` : `${size > 0 ? '+' : ''}${size} ${unit}`,
    hours: (n: number) => `${n} h`,
    days: (n: number) => `${n} d`,
  },
  intro: {
    label: 'Simulated neighborhoods, placed near Tunis',
    skip: 'Click or scroll to fly to Tunis · Esc to skip',
    map: 'Map',
    credit: 'Sentinel-2 cloudless 2016 by EOX (CC BY 4.0), contains modified Copernicus Sentinel data',
    kicker: 'VoltTrust · Phase 2 · Digital twin',
    headline: 'Can you trust what the meter says?',
    lede: (meters: number, neighborhoods: number) =>
      `${meters} smart meters in ${neighborhoods} simulated neighborhoods near Tunis. Some of them lie. Watch the grid catch them.`,
    target: 'Target · Tunis',
    stats: {
      neighborhoods: 'Neighborhoods',
      meters: 'Meters',
      solar: 'Solar homes',
      alerts: 'Alerts to review',
    },
  },
  vote: {
    title: 'Five meters lie together',
    show: 'Show what Neighborhood 1 decides alone',
    ask: 'Ask the other neighborhoods',
    noChange: 'no change',
    asking: 'Asking Neighborhoods 2 and 3…',
  },
  result: {
    confidence: 'Confidence',
    noAlert: 'No new alert: VoltTrust saw nothing it could separate from normal.',
    readingToCheck: 'reading to check',
    readingsToCheck: (n: number) => (n === 1 ? '1 reading to check' : `${n} readings to check`),
    whoDecides: 'Who decides',
    notRouted: (err: string) => `Not routed: ${err}`,
    noRouting: 'no routing',
    review: 'Review',
    chartTitle: 'Voltage at the attacked home',
    legendTrue: 'True (simulator)',
    legendReported: 'Reported by the meter',
    legendCleaned: 'Cleaned by VoltTrust',
  },
  truth: {
    title: 'Truth (simulator)',
    value: (t: number, r: number) => `True ${t.toFixed(1)} V · reported ${r.toFixed(1)} V`,
  },
  review: {
    title: 'Review',
    saw: 'What we saw',
    why: 'Why we think so',
    check: 'What to check',
    evidence: 'Evidence',
    rule: 'Check',
    measured: 'Measured',
    allowed: 'Allowed',
    approve: 'Approve',
    override: 'Override',
    escalate: 'Escalate',
    reason: 'Reason (required to override)',
    needReason: 'Write a reason before overriding.',
    demoNote: 'Demo: this decision is kept on this screen and not sent anywhere.',
    operator: 'Demo operator',
    decided: (choice: string, at: string, operator: string) => `${choice} at ${at} · ${operator}`,
    noteMark: 'ⓘ',
  },
  bands: { high: 'High', medium: 'Medium', low: 'Low' },
  verdicts: {
    grid_event: 'Grid event',
    equipment_fault: 'Equipment fault',
    data_quality: 'Data problem',
  } satisfies Record<Verdict, string>,
}

/** The attack menu. An entry is enabled when a recorded run exists for the selected home, or the live Arena can run it. */
export const ATTACK_GROUPS: { title: string; attacks: { id: string; label: string }[] }[] = [
  { title: 'A real grid event', attacks: [{ id: 'tap_swell', label: 'Supply step' }] },
  {
    title: 'A meter lies',
    attacks: [
      { id: 'bias_voltage', label: 'Bias' },
      { id: 'stuck', label: 'Frozen' },
      { id: 'replay', label: 'Replay' },
      { id: 'spike', label: 'Spike' },
      { id: 'dropout', label: 'Missing readings' },
    ],
  },
  { title: 'Meters collude', attacks: [{ id: 'coordinated_fdi', label: 'Up to 6 on one feeder' }] },
  {
    title: 'Solar reading',
    attacks: [
      { id: 'pv_reading_stuck', label: 'Frozen' },
      { id: 'pv_inflated_report', label: 'Inflated' },
    ],
  },
  {
    title: 'Theft-like',
    attacks: [
      { id: 'theft_bypass', label: 'Bypass' },
      { id: 'tamper_report', label: 'Tamper' },
    ],
  },
  {
    // written by a red team that never saw the detector (docs/blind_attacks.md)
    title: 'Written blind by a red team',
    attacks: [
      { id: 'neutral_diversion', label: 'Neutral diversion' },
      { id: 'band_edge_shaving', label: 'Band-edge shaving' },
      { id: 'weather_matched_replay', label: 'Weather-matched replay' },
      { id: 'fake_outage_alarm', label: 'Fake outage alarm' },
    ],
  },
]

const PATTERN_LABELS: Record<string, string> = {
  'coordinated_fdi:falsified': 'coordinated false rise',
  'tap_swell:mv_voltage_step': 'supply step',
  'bias_voltage:bias': 'one meter reading high',
  'bias_voltage:drift': 'one meter drifting',
  'stuck:stuck': 'frozen meter',
  'pv_inflated_report:pv_reading_high': 'inverter reading too high',
}

export function patternLabel(key: string): string {
  return PATTERN_LABELS[key] ?? (key.split(':')[1] ?? key).replaceAll('_', ' ')
}
