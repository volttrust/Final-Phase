import type { Neighborhood, Run, UpstreamEvent } from './types'

const BASE = `${import.meta.env.BASE_URL}fixtures/`

async function getJson<T>(file: string): Promise<T> {
  const res = await fetch(BASE + file)
  // the dev server answers a missing file with index.html, so check the type too
  if (!res.ok || !(res.headers.get('content-type') ?? '').includes('json')) {
    throw new Error(`Could not load ${file}. Run scripts/export_twin_fixtures.py first.`)
  }
  return (await res.json()) as T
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

/** null until Task 13 exports the shared supply step. */
export function getUpstreamEvent(): Promise<UpstreamEvent | null> {
  return getJson<UpstreamEvent>('upstream_event.json').catch(() => null)
}
