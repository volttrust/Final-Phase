import { describe, expect, it } from 'vitest'
import { Glide, ease } from './glide'

describe('ease', () => {
  it('starts and ends still, and is half way at the middle', () => {
    expect(ease(0)).toBe(0)
    expect(ease(1)).toBe(1)
    expect(ease(0.5)).toBeCloseTo(0.5, 10)
    // no speed at either end: the first and last hundredths move almost nothing
    expect(ease(0.01)).toBeLessThan(0.0001)
    expect(1 - ease(0.99)).toBeLessThan(0.0001)
  })
})

describe('Glide', () => {
  // `elapsed` seconds of a move that takes 0.9 s, in steps of 0.05 s
  const run = (g: Glide, goal: number[], elapsed: number) => {
    let v: number[] = []
    for (let i = 0; i < Math.round(elapsed / 0.05); i++) v = g.step(goal, 0.05, 0.9)
    return v
  }

  it('arrives exactly on the goal after the set time, not before', () => {
    const g = new Glide([0, 0])
    const half = run(g, [40, 10], 0.45)
    expect(half[0]).toBeGreaterThan(5)
    expect(half[0]).toBeLessThan(39)
    expect(run(g, [40, 10], 0.45)).toEqual([40, 10])
  })

  it('takes a new goal from where it is, without a jump', () => {
    const g = new Glide([0])
    const mid = run(g, [40], 0.3)[0]
    const next = g.step([-40], 1 / 60, 0.9)[0]
    expect(Math.abs(next - mid)).toBeLessThan(0.5)
  })

  it('jumps straight to a value when asked', () => {
    const g = new Glide([0])
    g.jump([7])
    expect(g.step([7], 1 / 60, 0.9)).toEqual([7])
  })
})
