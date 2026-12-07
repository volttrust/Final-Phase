import type { Neighborhood } from '../types'

export interface IntroStats {
  neighborhoods: number
  meters: number
  solar: number
  alerts: number
}

/** What the opening screen counts: every home has one meter. */
export function introStats(neighborhoods: Neighborhood[]): IntroStats {
  return neighborhoods.reduce(
    (s, nb) => ({
      neighborhoods: s.neighborhoods + 1,
      meters: s.meters + nb.homes.length,
      solar: s.solar + nb.homes.filter((h) => h.hasPv).length,
      alerts: s.alerts + nb.openAlerts,
    }),
    { neighborhoods: 0, meters: 0, solar: 0, alerts: 0 },
  )
}

export function formatCoord(lat: number, lon: number): string {
  const part = (v: number, pos: string, neg: string) => `${Math.abs(v).toFixed(4)}° ${v < 0 ? neg : pos}`
  return `${part(lat, 'N', 'S')} · ${part(lon, 'E', 'W')}`
}
