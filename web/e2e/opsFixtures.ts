import type { DecisionResult, IncidentDetail, LogHistory, OpsQueue, OpsStatus } from '../src/types'

export const STATUS: OpsStatus = {
  neighborhoods: [
    { id: 'n1', label: 'Neighborhood 1', ready: true, error: null },
    { id: 'n2', label: 'Neighborhood 2', ready: false, error: null },
    {
      id: 'n3',
      label: 'Neighborhood 3',
      ready: false,
      error: 'FileNotFoundError: data_seed7/meters.parquet',
    },
  ],
}

const HEADLINE = 'M007 reads 9 V above its neighbours'
const AI_ROW = { at: '2026-12-09 10:00:00', actor: 'ai', action: 'T3', reason: 'verdict implies wrongdoing' }
const history = (rows: LogHistory['rows']): LogHistory => ({
  rows,
  versions: 'detector 1 · calibration 1 · policy 3',
  window: { meters: 1, start: '2025-03-02 09:00', end: '2025-03-02 15:00' },
  snapshot: { file: 'AL00221.csv.gz', sha256: 'ab'.repeat(32) },
  logOk: true,
})

export const QUEUE: OpsQueue = {
  nAlerts: 3,
  incidents: [
    {
      id: 'AL00221',
      feeder: 'F1',
      verdict: 'data_quality',
      subtype: 'bias',
      verdicts: ['data_quality'],
      uncertain: false,
      confidence: 0.91,
      band: 'high',
      tStart: '2025-03-02T10:00',
      tEnd: '2025-03-02T14:00',
      detectedAt: '2025-03-02T10:15',
      nAlerts: 1,
      assets: ['M007'],
      meters: ['M007'],
      headline: HEADLINE,
    },
    {
      id: 'AL00100',
      feeder: 'F2',
      verdict: 'grid_event',
      subtype: 'mv_voltage_step',
      verdicts: ['grid_event', 'equipment_fault'],
      uncertain: true,
      confidence: 0.55,
      band: 'low',
      tStart: '2025-02-01T08:00',
      tEnd: '2025-02-01T09:00',
      detectedAt: '2025-02-01T08:15',
      nAlerts: 2,
      assets: ['M030', 'M031'],
      meters: ['M030', 'M031'],
      headline: 'Supply step on feeder 2',
    },
  ],
}

export const DETAIL: IncidentDetail = {
  id: 'AL00221',
  feeder: 'F1',
  nAlerts: 1,
  alerts: [
    {
      id: 'AL00221',
      asset: 'M007',
      tStart: '2025-03-02T10:00',
      verdict: 'data_quality',
      verdicts: ['data_quality'],
      uncertain: false,
      confidence: 0.91,
    },
  ],
  focus: {
    id: 'AL00221',
    asset: 'M007',
    tStart: '2025-03-02T10:00',
    tEnd: '2025-03-02T14:00',
    detectedAt: '2025-03-02T10:15',
    verdict: 'data_quality',
    verdicts: ['data_quality'],
    uncertain: false,
    confidence: 0.91,
    band: 'high',
    explanation: {
      headline: HEADLINE,
      saw: 'M007 read 9 V above the median of its neighbours for 4 h.',
      why: 'Its neighbours on the same phase did not move.',
      check: 'Compare with a handheld reading at the meter.',
      notes: [],
    },
    evidence: [{ rule: 'Voltage vs neighbours', measured: '+9.1 V', allowed: '±4 V' }],
    signal: {
      channel: 'voltage_v',
      unit: 'Voltage (V)',
      t: ['2025-03-02T09:45', '2025-03-02T10:00', '2025-03-02T10:15'],
      series: { 'M007 (this home)': [231, 240, 240.5], 'Neighbours (median)': [231, 231.2, 230.9] },
      span: ['2025-03-02T10:00', '2025-03-02T10:15'],
    },
    shap: [
      { signal: 'Voltage residual', value: 0.42 },
      { signal: 'Slope', value: -0.05 },
    ],
    suspects: null,
  },
  routing: { tier: 'T3', tierText: 'human approval required', reason: 'verdict implies wrongdoing' },
  ruleConfidence: [
    {
      rule: 'voltage_resid',
      cell: 'single detector',
      table: 0.82,
      confidence: 0.82,
      approved: 0,
      overridden: 0,
      nextGoesToPerson: false,
    },
  ],
  ownerMessage: null,
  canUndo: false,
  history: history([AI_ROW]),
}

export const DECIDED: DecisionResult = {
  logged: 'approve',
  learning: [
    {
      rule: 'voltage_resid',
      cell: 'single detector',
      old: 0.82,
      new: 0.83,
      approved: 1,
      overridden: 0,
      nextGoesToPerson: false,
    },
  ],
  undoWindowMinutes: 30,
  history: history([
    AI_ROW,
    { at: '2026-12-09 10:01:00', actor: 'operator:op-demo', action: 'approve', reason: '' },
  ]),
}

export const DETAIL_AFTER: IncidentDetail = {
  ...DETAIL,
  ruleConfidence: [{ ...DETAIL.ruleConfidence[0], confidence: 0.83, approved: 1 }],
  history: DECIDED.history,
}
