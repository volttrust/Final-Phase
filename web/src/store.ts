import { create } from 'zustand'
import { VOTE } from './lib/vote'
import { REDUCED_MOTION } from './theme'

export type View = { kind: 'overview' } | { kind: 'expanded'; neighborhoodId: string }
export type Mode = 'twin' | 'operator'
export interface Selection {
  kind: 'home' | 'pole' | 'phase' | 'incident'
  ids: string[]
}
export type Choice = 'approve' | 'override' | 'escalate'
export interface Decision {
  choice: Choice
  reason: string
  at: string
}
export interface RunState {
  runId: string
  file: string
  status: 'running' | 'done'
}
/** Where a pattern was confirmed by a person, and which of those neighborhoods already sent its card. */
export interface PatternState {
  confirmedIn: string[]
  broadcastFrom: string[]
}
export interface Arc {
  from: string
  to: string[]
  key: string
  label?: string
}

export type VoteStage = 'idle' | 'alone' | 'asking' | 'network'

export interface TwinData {
  view: View
  truth: boolean
  stageMode: boolean
  upstreamOn: boolean
  selection: Record<string, Selection | null>
  runs: Record<string, RunState | null>
  decisions: Record<string, Decision>
  patterns: Record<string, PatternState>
  arcs: Arc[]
  vote: VoteStage
  /** playing: the globe covers the twin; revealing: it fades out over the live twin; done: gone. */
  intro: 'playing' | 'revealing' | 'done'
  /** The camera has finished gliding in from the globe (true when there was no intro). */
  settled: boolean
  /** twin: the 3D scene and its panel; operator: the incident console (the scene stays loaded, not drawn). */
  mode: Mode
  /** The console's neighborhood and the incident it has open. */
  desk: { nid: string; incidentId: string | null }
}

export interface TwinActions {
  expand: (id: string) => void
  minimise: (allIds: string[]) => void
  setTruth: (on: boolean) => void
  setStageMode: (on: boolean) => void
  setUpstream: (on: boolean) => void
  setMode: (mode: Mode) => void
  openDesk: (nid: string) => void
  openIncident: (incidentId: string | null) => void
  locate: (nid: string, meters: string[]) => void
  select: (nid: string, sel: Selection | null) => void
  startRun: (nid: string, runId: string, file: string) => void
  finishRun: (nid: string, runId: string) => void
  cancelRun: (nid: string, runId: string) => void
  decide: (nid: string, runId: string, d: Decision, patternKey: string | null) => void
  clearArcs: () => void
  showVoteAlone: (nid: string) => void
  skipIntro: () => void
  revealIntro: () => void
  settle: () => void
  replayIntro: () => void
  askNeighbors: (nid: string, peerIds: string[], label: string) => void
  reset: (nid: string) => void
}

export const initialData: TwinData = {
  view: { kind: 'overview' },
  truth: false,
  stageMode: false,
  upstreamOn: false,
  selection: {},
  runs: {},
  decisions: {},
  patterns: {},
  arcs: [],
  vote: 'idle',
  intro: REDUCED_MOTION ? 'done' : 'playing',
  settled: REDUCED_MOTION,
  mode: 'twin',
  desk: { nid: 'n1', incidentId: null },
}

const decisionKey = (nid: string, runId: string) => `${nid}/${runId}`

export const useTwin = create<TwinData & TwinActions>()((set, get) => ({
  ...initialData,

  expand: (id) => set({ view: { kind: 'expanded', neighborhoodId: id } }),

  minimise: (allIds) => {
    const v = get().view
    if (v.kind !== 'expanded') return
    const from = v.neighborhoodId
    const patterns = { ...get().patterns }
    const arcs: Arc[] = []
    for (const [key, p] of Object.entries(patterns)) {
      if (p.confirmedIn.includes(from) && !p.broadcastFrom.includes(from)) {
        patterns[key] = { ...p, broadcastFrom: [...p.broadcastFrom, from] }
        arcs.push({ from, to: allIds.filter((id) => id !== from), key })
      }
    }
    set({ view: { kind: 'overview' }, patterns, arcs: [...get().arcs, ...arcs] })
  },

  setTruth: (on) => set({ truth: on }),
  setStageMode: (on) => set({ stageMode: on }),
  setUpstream: (on) => set({ upstreamOn: on }),

  setMode: (mode) => {
    const v = get().view
    // the console opens on the neighborhood the twin was showing
    const moved = mode === 'operator' && v.kind === 'expanded' && v.neighborhoodId !== get().desk.nid
    set({ mode, ...(moved ? { desk: { nid: v.neighborhoodId, incidentId: null } } : {}) })
  },

  openDesk: (nid) => {
    if (nid !== get().desk.nid) set({ desk: { nid, incidentId: null } })
  },

  openIncident: (incidentId) => set({ desk: { ...get().desk, incidentId } }),

  locate: (nid, meters) =>
    set({
      mode: 'twin',
      view: { kind: 'expanded', neighborhoodId: nid },
      selection: { ...get().selection, [nid]: { kind: 'incident', ids: meters } },
    }),

  select: (nid, sel) => set({ selection: { ...get().selection, [nid]: sel } }),

  startRun: (nid, runId, file) => set({ runs: { ...get().runs, [nid]: { runId, file, status: 'running' } } }),

  finishRun: (nid, runId) => {
    const r = get().runs[nid]
    if (!r || r.runId !== runId) return
    set({ runs: { ...get().runs, [nid]: { ...r, status: 'done' } } })
  },

  cancelRun: (nid, runId) => {
    if (get().runs[nid]?.runId !== runId) return
    set({ runs: { ...get().runs, [nid]: null } })
  },

  decide: (nid, runId, d, patternKey) => {
    const decisions = { ...get().decisions, [decisionKey(nid, runId)]: d }
    let patterns = get().patterns
    if (patternKey && d.choice !== 'override') {
      const p = patterns[patternKey] ?? { confirmedIn: [], broadcastFrom: [] }
      if (!p.confirmedIn.includes(nid)) {
        patterns = { ...patterns, [patternKey]: { ...p, confirmedIn: [...p.confirmedIn, nid] } }
      }
    }
    set({ decisions, patterns })
  },

  clearArcs: () => {
    if (get().vote !== 'asking') return set({ arcs: [] })
    const { runId, file } = VOTE.network
    set({
      arcs: [],
      vote: 'network',
      runs: { ...get().runs, [VOTE.nid]: { runId, file, status: 'done' } },
      view: { kind: 'expanded', neighborhoodId: VOTE.nid },
    })
  },

  skipIntro: () => set({ intro: 'done' }),

  settle: () => set({ settled: true }),

  revealIntro: () => set({ intro: 'revealing', settled: false }),

  replayIntro: () => {
    if (!REDUCED_MOTION) set({ intro: 'playing', view: { kind: 'overview' } })
  },

  showVoteAlone: (nid) => {
    const { runId, file } = VOTE.alone
    set({ vote: 'alone', runs: { ...get().runs, [nid]: { runId, file, status: 'running' } } })
  },

  askNeighbors: (nid, peerIds, label) =>
    set({
      vote: 'asking',
      view: { kind: 'overview' },
      arcs: [
        ...get().arcs.filter((a) => a.key !== 'vote'),
        ...peerIds.map((from) => ({ from, to: [nid], key: 'vote', label })),
      ],
    }),

  reset: (nid) => {
    const decisions = Object.fromEntries(
      Object.entries(get().decisions).filter(([k]) => !k.startsWith(`${nid}/`)),
    )
    const patterns: Record<string, PatternState> = {}
    for (const [k, p] of Object.entries(get().patterns)) {
      const q = {
        confirmedIn: p.confirmedIn.filter((x) => x !== nid),
        broadcastFrom: p.broadcastFrom.filter((x) => x !== nid),
      }
      if (q.confirmedIn.length || q.broadcastFrom.length) patterns[k] = q
    }
    set({
      runs: { ...get().runs, [nid]: null },
      selection: { ...get().selection, [nid]: null },
      decisions,
      patterns,
      ...(nid === VOTE.nid
        ? { vote: 'idle' as const, arcs: get().arcs.filter((a) => a.key !== 'vote') }
        : {}),
    })
  },
}))

export const decisionFor = (s: TwinData, nid: string, runId: string): Decision | null =>
  s.decisions[decisionKey(nid, runId)] ?? null

/** Patterns another neighborhood confirmed and sent here. Use with useShallow: it returns a new array. */
export const watchingKeys = (s: TwinData, nid: string): string[] =>
  Object.entries(s.patterns)
    .filter(([, p]) => p.broadcastFrom.some((f) => f !== nid))
    .map(([k]) => k)

export const confirmedHere = (s: TwinData, nid: string): boolean =>
  Object.values(s.patterns).some((p) => p.confirmedIn.includes(nid))

/** Use with useShallow. */
export const stegKeys = (s: TwinData, total: number): string[] =>
  Object.entries(s.patterns)
    .filter(([, p]) => p.confirmedIn.length >= total)
    .map(([k]) => k)
