import { beforeEach, describe, expect, it } from 'vitest'
import { confirmedHere, decisionFor, initialData, stegKeys, useTwin, watchingKeys } from './store'

const ids = ['n1', 'n2', 'n3']
const st = () => useTwin.getState()
const approve = { choice: 'approve' as const, reason: '', at: '12:00:00' }

beforeEach(() => useTwin.setState(initialData))

describe('views', () => {
  it('expands one neighborhood and minimises back to the overview', () => {
    st().expand('n2')
    expect(st().view).toEqual({ kind: 'expanded', neighborhoodId: 'n2' })
    st().minimise(ids)
    expect(st().view).toEqual({ kind: 'overview' })
  })
})

describe('runs', () => {
  it('finishes only the run that is still current', () => {
    st().startRun('n1', 'bias', 'runs/n1/bias.json')
    st().startRun('n1', 'collude', 'runs/n1/collude.json')
    st().finishRun('n1', 'bias')
    expect(st().runs.n1?.status).toBe('running')
    st().finishRun('n1', 'collude')
    expect(st().runs.n1?.status).toBe('done')
  })

  it('cancels a run whose file could not be read, so Inject works again', () => {
    st().startRun('n1', 'bias', 'runs/n1/bias.json')
    st().cancelRun('n1', 'other')
    expect(st().runs.n1?.status).toBe('running')
    st().cancelRun('n1', 'bias')
    expect(st().runs.n1).toBeNull()
  })
})

describe('patterns', () => {
  it('approving or escalating confirms a pattern; overriding does not', () => {
    st().decide('n1', 'collude', { ...approve, choice: 'override', reason: 'meter swapped' }, 'k')
    expect(confirmedHere(st(), 'n1')).toBe(false)
    st().decide('n1', 'collude', { ...approve, choice: 'escalate' }, 'k')
    expect(confirmedHere(st(), 'n1')).toBe(true)
    expect(decisionFor(st(), 'n1', 'collude')?.choice).toBe('escalate')
  })

  it('minimising sends one arc to each other neighborhood, once', () => {
    st().expand('n1')
    st().decide('n1', 'collude', approve, 'k')
    st().minimise(ids)
    expect(st().arcs).toEqual([{ from: 'n1', to: ['n2', 'n3'], key: 'k' }])
    expect(watchingKeys(st(), 'n2')).toEqual(['k'])
    expect(watchingKeys(st(), 'n1')).toEqual([])
    st().clearArcs()
    st().expand('n1')
    st().minimise(ids)
    expect(st().arcs).toEqual([])
  })

  it('alerts STEG when every neighborhood confirmed the same pattern', () => {
    st().decide('n1', 'collude', approve, 'k')
    st().decide('n2', 'collude', approve, 'k')
    expect(stegKeys(st(), 3)).toEqual([])
    st().decide('n3', 'collude', approve, 'k')
    expect(stegKeys(st(), 3)).toEqual(['k'])
  })

  it('reset undoes what that neighborhood did', () => {
    st().expand('n1')
    st().select('n1', { kind: 'home', ids: ['M013'] })
    st().startRun('n1', 'collude', 'runs/n1/collude.json')
    st().decide('n1', 'collude', approve, 'k')
    st().minimise(ids)
    st().reset('n1')
    expect(st().runs.n1).toBeNull()
    expect(st().selection.n1).toBeNull()
    expect(decisionFor(st(), 'n1', 'collude')).toBeNull()
    expect(watchingKeys(st(), 'n2')).toEqual([])
    expect(st().patterns).toEqual({})
  })
})

describe('the vote', () => {
  it('alone, then asking draws labeled arcs to n1, then the network result', () => {
    st().expand('n1')
    st().showVoteAlone('n1')
    expect(st().vote).toBe('alone')
    expect(st().runs.n1?.file).toBe('runs/n1/vote_alone.json')
    st().askNeighbors('n1', ['n2', 'n3'], 'no change')
    expect(st().vote).toBe('asking')
    expect(st().view).toEqual({ kind: 'overview' })
    expect(st().arcs).toEqual([
      { from: 'n2', to: ['n1'], key: 'vote', label: 'no change' },
      { from: 'n3', to: ['n1'], key: 'vote', label: 'no change' },
    ])
    st().clearArcs()
    expect(st().vote).toBe('network')
    expect(st().runs.n1).toEqual({ runId: 'vote-network', file: 'runs/n1/vote_network.json', status: 'done' })
    expect(st().view).toEqual({ kind: 'expanded', neighborhoodId: 'n1' })
  })

  it('reset mid-vote leaves no network result behind', () => {
    st().showVoteAlone('n1')
    st().askNeighbors('n1', ['n2', 'n3'], 'no change')
    st().reset('n1')
    st().clearArcs()
    expect(st().vote).toBe('idle')
    expect(st().runs.n1).toBeNull()
  })
})

describe('vote arcs', () => {
  it('asking twice draws one set of arcs, and reset removes them', () => {
    st().showVoteAlone('n1')
    st().askNeighbors('n1', ['n2', 'n3'], 'no change')
    st().askNeighbors('n1', ['n2', 'n3'], 'no change')
    expect(st().arcs).toHaveLength(2)
    st().reset('n1')
    expect(st().arcs).toEqual([])
  })
})

describe('the globe intro', () => {
  it('reveals the twin before it is done', () => {
    st().revealIntro()
    expect(st().intro).toBe('revealing')
    st().skipIntro()
    expect(st().intro).toBe('done')
  })
})

describe('the map intro', () => {
  it('plays on load, a skip ends it, Map replays it from the overview', () => {
    expect(st().intro).toBe('playing')
    st().skipIntro()
    expect(st().intro).toBe('done')
    st().expand('n2')
    st().replayIntro()
    expect(st().intro).toBe('playing')
    expect(st().view).toEqual({ kind: 'overview' })
  })
})

describe('operator desk', () => {
  it('opens the console on the neighborhood the twin was showing', () => {
    st().expand('n2')
    st().setMode('operator')
    expect(st().mode).toBe('operator')
    expect(st().desk).toEqual({ nid: 'n2', incidentId: null })
  })

  it('keeps the open incident when coming back from the twin', () => {
    st().setMode('operator')
    st().openIncident('AL00221')
    st().setMode('twin')
    st().setMode('operator')
    expect(st().desk.incidentId).toBe('AL00221')
  })

  it('clears the open incident when the desk moves to another neighborhood, not when it stays', () => {
    st().openIncident('AL00221')
    st().openDesk('n1')
    expect(st().desk.incidentId).toBe('AL00221')
    st().openDesk('n3')
    expect(st().desk).toEqual({ nid: 'n3', incidentId: null })
  })

  it('locates an incident: back to the twin, its neighborhood open, its homes selected', () => {
    st().setMode('operator')
    st().locate('n1', ['M015', 'M018'])
    expect(st().mode).toBe('twin')
    expect(st().view).toEqual({ kind: 'expanded', neighborhoodId: 'n1' })
    expect(st().selection.n1).toEqual({ kind: 'incident', ids: ['M015', 'M018'] })
  })
})
