import { S } from './strings.en'
import type { Neighborhood, Run, TunisCity, TunisStreets, UpstreamEvent } from './types'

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
