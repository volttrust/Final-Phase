import { existsSync, readFileSync } from 'node:fs'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { getRun, getTunisiaMap, getUpstreamEvent } from './api'
import type { Neighborhood, Run } from './types'

const dir = new URL('../public/fixtures/', import.meta.url)
const read = <T>(file: string): T => JSON.parse(readFileSync(new URL(file, dir), 'utf8')) as T
const { neighborhoods } = read<{ neighborhoods: Neighborhood[] }>('neighborhoods.json')

describe('exported fixtures', () => {
  it('has three neighborhoods of 48 homes, at one shared moment', () => {
    expect(neighborhoods.map((n) => n.id)).toEqual(['n1', 'n2', 'n3'])
    for (const n of neighborhoods) expect(n.homes).toHaveLength(48)
    expect(new Set(neighborhoods.map((n) => n.moment)).size).toBe(1)
  })

  it('gives every solar home its panel details', () => {
    for (const h of neighborhoods.flatMap((n) => n.homes).filter((h) => h.hasPv)) {
      expect(h.pvKwp).toBeGreaterThan(0)
      expect(h.pvExpectedKwh).not.toBeNull()
      expect(h.panelStatus).toBeTruthy()
    }
  })

  it('lists only run files that exist, each with what the result card reads', () => {
    for (const ref of neighborhoods.flatMap((n) => n.runs)) {
      expect(existsSync(new URL(ref.file, dir))).toBe(true)
      const run = read<Run>(ref.file)
      expect(run.meta.meter).toBe(ref.meter)
      expect(run.true_series.t.length).toBe(run.reported_series.t.length)
      for (const a of run.alerts) {
        expect(run.explanations[a.alert_id]?.headline).toBeTruthy()
        expect(run.routing.find((r) => r.alert_id === a.alert_id)).toBeDefined()
      }
      expect(JSON.stringify(run.pattern)).not.toMatch(/M\d{3}/)
      expect(run.meta.size).toBe(ref.size)
      expect(run.meta.unit).toBe(ref.unit)
    }
  })

  it('carries a pattern only for attack verdicts: collusion and inflated solar', () => {
    for (const n of neighborhoods) {
      const withPattern = n.runs.filter((ref) => read<Run>(ref.file).pattern !== null).map((ref) => ref.id)
      expect(withPattern.sort()).toEqual(['collude', 'solar_inflated'])
    }
  })
})

describe('api errors', () => {
  afterEach(() => vi.unstubAllGlobals())
  const answer = (body: string, status = 200, type = 'application/json') =>
    vi.stubGlobal('fetch', () =>
      Promise.resolve(new Response(body, { status, headers: { 'content-type': type } })),
    )

  it('treats a missing upstream file as not exported yet', async () => {
    answer('', 404, 'text/plain')
    await expect(getUpstreamEvent()).resolves.toBeNull()
    answer('<!doctype html>', 200, 'text/html')
    await expect(getUpstreamEvent()).resolves.toBeNull()
  })

  it('treats a missing map as no intro', async () => {
    answer('', 404, 'text/plain')
    await expect(getTunisiaMap()).resolves.toBeNull()
  })

  it('names the file when it cannot be read', async () => {
    answer('{ not json')
    await expect(getUpstreamEvent()).rejects.toThrow('upstream_event.json')
    await expect(getRun('runs/n9/broken.json')).rejects.toThrow('runs/n9/broken.json is not valid JSON')
    answer('', 500, 'text/plain')
    await expect(getUpstreamEvent()).rejects.toThrow('Could not load upstream_event.json')
  })
})
