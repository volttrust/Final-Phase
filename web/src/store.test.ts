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
