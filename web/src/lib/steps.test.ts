import { expect, it } from 'vitest'
import type { RunState, Selection } from '../store'
import { activeStep } from './steps'

const home: Selection = { kind: 'home', ids: ['M001'] }
const running: RunState = { runId: 'bias', file: 'runs/n1/bias.json', status: 'running' }
const done: RunState = { ...running, status: 'done' }

it('starts on picking a home', () => {
  expect(activeStep(null, null)).toBe(0)
})

it('moves to the attack once a home is picked', () => {
  expect(activeStep(home, null)).toBe(1)
})

it('waits on the verdict while the run loads', () => {
  expect(activeStep(home, running)).toBe(2)
})

it('completes every step once the run is done', () => {
  expect(activeStep(home, done)).toBe(3)
})

it('reaches the verdict for the vote, which runs without a picked home', () => {
  expect(activeStep(null, running)).toBe(2)
  expect(activeStep(null, done)).toBe(3)
})
