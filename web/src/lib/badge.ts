import { S } from '../strings.en'
import type { Neighborhood } from '../types'

export type Tone = 'trusted' | 'review' | 'confirmed' | 'watching' | 'event'

export interface Badge {
  text: string
  tone: Tone
}

export interface BadgeInputs {
  newAlerts: number
  decided: boolean
  confirmedHere: boolean
  watching: string[]
  upstreamText: string | null
}

/** One badge per neighborhood. Order: upstream event, confirmed attack, watching, new alert, open alerts. */
export function badgeFor(nb: Neighborhood, s: BadgeInputs): Badge {
  if (s.upstreamText) return { text: s.upstreamText, tone: 'event' }
  if (s.confirmedHere) return { text: S.badge.confirmed, tone: 'confirmed' }
  if (s.watching.length) return { text: S.badge.watching(s.watching[0]), tone: 'watching' }
  if (s.newAlerts > 0 && !s.decided) return { text: S.badge.newAlert, tone: 'review' }
  if (nb.openAlerts > 0) return { text: S.badge.toReview(nb.openAlerts), tone: 'review' }
  return { text: S.badge.allTrusted, tone: 'trusted' }
}
