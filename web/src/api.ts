import { S } from './strings.en'
import type {
  DecisionResult,
  IncidentDetail,
  Neighborhood,
  OpsChoice,
  OpsQueue,
  OpsStatus,
  Run,
  TunisCity,
  TunisStreets,
  UpstreamEvent,
} from './types'

const BASE = `${import.meta.env.BASE_URL}fixtures/`

// the dev server answers a missing file with index.html, so check the type too
const isJson = (res: Response) => (res.headers.get('content-type') ?? '').includes('json')

async function fetchFile(file: string): Promise<Response> {
  try {
    return await fetch(BASE + file)
  } catch {
    throw new Error(S.errors.missingFile(file))
  }
}

async function parse<T>(res: Response, file: string): Promise<T> {
  if (!res.ok || !isJson(res)) throw new Error(S.errors.missingFile(file))
  try {
    return (await res.json()) as T
  } catch {
    throw new Error(S.errors.unreadableFile(file))
  }
}

async function getJson<T>(file: string): Promise<T> {
  return parse<T>(await fetchFile(file), file)
}

export async function getNeighborhoods(): Promise<Neighborhood[]> {
  return (await getJson<{ neighborhoods: Neighborhood[] }>('neighborhoods.json')).neighborhoods
}

const runs = new Map<string, Promise<Run>>()

/** One fetch per file, shared by every component that needs the run. */
export function getRun(file: string): Promise<Run> {
  let p = runs.get(file)
  if (!p) {
    p = getJson<Run>(file)
    runs.set(file, p)
    p.catch(() => runs.delete(file))
  }
  return p
}

export interface LiveStatus {
  ready: boolean
  error: string | null
  neighborhood: string
  attacks: string[]
}

const LIVE = `${import.meta.env.BASE_URL}live/`

/** null when the live Arena is not running: the twin then offers its recorded runs only. */
export async function getLiveStatus(): Promise<LiveStatus | null> {
  try {
    const res = await fetch(`${LIVE}status`)
    return res.ok && isJson(res) ? ((await res.json()) as LiveStatus) : null
  } catch {
    return null
  }
}

async function postLive(nid: string, meter: string, attack: string): Promise<Run> {
  let res: Response
  try {
    res = await fetch(`${LIVE}inject`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ neighborhood: nid, meter, attack }),
    })
  } catch {
    throw new Error(S.errors.liveDown)
  }
  const body = isJson(res) ? ((await res.json()) as Run | { error: string }) : null
  if (!res.ok || !body || 'error' in body)
    throw new Error(body && 'error' in body ? body.error : S.errors.liveDown)
  return body
}

let liveRuns = 0

/** Starts the attack through the detector now. The returned key reads the run with getRun, like a recorded file. */
export function injectLive(nid: string, meter: string, attack: string): string {
  const key = `live/${nid}/${meter}/${attack}/${++liveRuns}`
  const p = postLive(nid, meter, attack)
  runs.set(key, p)
  p.catch(() => runs.delete(key))
  return key
}

/** null when the shared supply step was never exported; any other failure is an error naming the file. */
export async function getUpstreamEvent(): Promise<UpstreamEvent | null> {
  const file = 'upstream_event.json'
  const res = await fetchFile(file)
  if (res.status === 404 || (res.ok && !isJson(res))) return null
  return parse<UpstreamEvent>(res, file)
}

/** null when the city was never exported: the districts then stand on their own. */
export async function getTunisCity(): Promise<TunisCity | null> {
  const file = 'tunis_city.json'
  const res = await fetchFile(file)
  if (res.status === 404 || (res.ok && !isJson(res))) return null
  return parse<TunisCity>(res, file)
}

/** null when the street map was never exported: the satellite ground then stays under the twin. */
export async function getTunisStreets(): Promise<TunisStreets | null> {
  const file = 'tunis_streets.json'
  const res = await fetchFile(file)
  if (res.status === 404 || (res.ok && !isJson(res))) return null
  return parse<TunisStreets>(res, file)
}

const OPS = `${import.meta.env.BASE_URL}ops/`

const errorOf = (body: unknown): string | null =>
  body && typeof body === 'object' && 'error' in body && typeof body.error === 'string' ? body.error : null

/** null when the operator back end is not running (a static build, or no python scripts/demo.py). */
export async function getOpsStatus(): Promise<OpsStatus | null> {
  try {
    const res = await fetch(`${OPS}status`)
    return res.ok && isJson(res) ? ((await res.json()) as OpsStatus) : null
  } catch {
    return null
  }
}

async function ops<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(OPS + path, init)
  } catch {
    throw new Error(S.ops.down)
  }
  const body: unknown = isJson(res) ? await res.json() : null
  const error = errorOf(body)
  if (!res.ok || body === null || error) throw new Error(error ?? S.ops.down)
  return body as T
}

export const getQueue = (nid: string) => ops<OpsQueue>(`${nid}/queue`)

export const getIncident = (nid: string, id: string, alert: string | null) =>
  ops<IncidentDetail>(`${nid}/incidents/${id}${alert ? `?alert=${encodeURIComponent(alert)}` : ''}`)

export const decideIncident = (nid: string, id: string, choice: OpsChoice, reason: string) =>
  ops<DecisionResult>(`${nid}/incidents/${id}/decision`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ operator: S.ops.operator, choice, reason }),
  })
