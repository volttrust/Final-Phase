import { existsSync, readFileSync } from 'node:fs'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { decideIncident, getLiveStatus, getOpsStatus, getRun, getUpstreamEvent, injectLive } from './api'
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

  it('names the file when it cannot be read', async () => {
    answer('{ not json')
    await expect(getUpstreamEvent()).rejects.toThrow('upstream_event.json')
    await expect(getRun('runs/n9/broken.json')).rejects.toThrow('runs/n9/broken.json is not valid JSON')
    answer('', 500, 'text/plain')
    await expect(getUpstreamEvent()).rejects.toThrow('Could not load upstream_event.json')
  })
})

describe('live Arena', () => {
  afterEach(() => vi.unstubAllGlobals())
  const answer = (body: string, status = 200, type = 'application/json') =>
    vi.stubGlobal('fetch', () =>
      Promise.resolve(new Response(body, { status, headers: { 'content-type': type } })),
    )
  const status = { ready: true, error: null, neighborhood: 'n1', attacks: ['stuck'] }

  it('reads the status, and null when the server is not running', async () => {
    answer(JSON.stringify(status))
    await expect(getLiveStatus()).resolves.toEqual(status)
    answer('<!doctype html>', 200, 'text/html') // the dev server's index.html for an unknown path
    await expect(getLiveStatus()).resolves.toBeNull()
    answer('', 502, 'text/plain') // the proxy finds nothing on port 8502
    await expect(getLiveStatus()).resolves.toBeNull()
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('offline')))
    await expect(getLiveStatus()).resolves.toBeNull()
  })

  it('reads a live run by the key it returns, once', async () => {
    const run = { meta: { meter: 'M001', attack: 'stuck', recorded: false } }
    const calls: RequestInit[] = []
    vi.stubGlobal('fetch', (_: string, init: RequestInit) => {
      calls.push(init)
      return Promise.resolve(
        new Response(JSON.stringify(run), { headers: { 'content-type': 'application/json' } }),
      )
    })
    const key = injectLive('n1', 'M001', 'stuck')
    expect(key).not.toEqual(injectLive('n1', 'M001', 'stuck'))
    await expect(getRun(key)).resolves.toEqual(run)
    expect(calls).toHaveLength(2)
    expect(JSON.parse(String(calls[0].body))).toEqual({ neighborhood: 'n1', meter: 'M001', attack: 'stuck' })
  })

  it("shows the server's reason, and a plain message when it stopped answering", async () => {
    answer(JSON.stringify({ error: 'M001 has no clean moment' }), 409)
    await expect(getRun(injectLive('n1', 'M001', 'stuck'))).rejects.toThrow('M001 has no clean moment')
    answer('', 502, 'text/plain')
    await expect(getRun(injectLive('n1', 'M001', 'stuck'))).rejects.toThrow('live Arena stopped answering')
  })
})

describe('operator desk', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('reads a missing back end as not running', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    expect(await getOpsStatus()).toBeNull()
  })

  it("passes the desk's refusal on as the error", async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error: 'Write a reason before overriding or undoing.' }), {
          status: 400,
          headers: { 'content-type': 'application/json' },
        }),
      ),
    )
    await expect(decideIncident('n1', 'AL00221', 'override', '')).rejects.toThrow(
      'Write a reason before overriding or undoing.',
    )
  })

  it('names the operator on every decision', async () => {
    const fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ logged: 'approve' }), {
        headers: { 'content-type': 'application/json' },
      }),
    )
    vi.stubGlobal('fetch', fetch)
    await decideIncident('n1', 'AL00221', 'approve', '')
    const [url, init] = fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toMatch(/ops\/n1\/incidents\/AL00221\/decision$/)
    expect(JSON.parse(String(init.body))).toEqual({ operator: 'op-demo', choice: 'approve', reason: '' })
  })
})
