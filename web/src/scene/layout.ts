import * as THREE from 'three'
import type { Home } from '../types'

export type Vec3 = [number, number, number]

export const NB_SPACING = 40
export const FEEDER_Z = { F1: -5, F2: 5 } as const
export const HOME_SIZE: Vec3 = [1.4, 1.2, 1.4]
export const TRANSFORMER_POS: Vec3 = [-16, 0, 0]
export const EXPANDED_SPAN = 36
/** The right-hand panel in expanded view: 30 % of the window, between 400 and 520 px. The camera frames the
 * neighborhood in the part of the view the panel leaves free. */
const PANEL = { min: 400, share: 0.3, max: 520 } as const
export const panelWidth = (viewport: number): number =>
  Math.round(Math.min(PANEL.max, Math.max(PANEL.min, viewport * PANEL.share)))
/** The same width in CSS: the twin spans the whole window, so 1vw is 1 % of its width. */
export const PANEL_CSS_WIDTH = `clamp(${PANEL.min}px, ${PANEL.share * 100}vw, ${PANEL.max}px)`

export function neighborhoodOrigin(index: number, count: number): Vec3 {
  return [(index - (count - 1) / 2) * NB_SPACING, 0, 0]
}

/** Poles every 2 units along x; the feeder line runs along z = FEEDER_Z. Same layout as data/topology.json. */
export function polePosition(feeder: Home['feeder'], pole: number): Vec3 {
  return [(pole - 6.5) * 2, 0, FEEDER_Z[feeder]]
}

/** The two homes of a pole face each other across the street. */
export function homePosition(h: Home): Vec3 {
  const [x, , z] = polePosition(h.feeder, h.pole)
  return [x, HOME_SIZE[1] / 2, z + (h.side === 0 ? -1.5 : 1.5)]
}

export const homesOnPole = (homes: Home[], feeder: Home['feeder'], pole: number): Home[] =>
  homes.filter((h) => h.feeder === feeder && h.pole === pole)

export const homesOnPhase = (homes: Home[], feeder: Home['feeder'], phase: Home['phase']): Home[] =>
  homes.filter((h) => h.feeder === feeder && h.phase === phase)

/** Isometric view direction, as in the Phase 1 renders. */
export const ISO = new THREE.Vector3(1, 1, 1).normalize().multiplyScalar(80)
/** Pixels per world unit = canvas width / (span × this). Raise it if the scene is cropped. */
export const FIT = 1.25

/** Street dressing, all in neighborhood-local units. The road runs along each feeder line. */
export const STREET = { roadHalf: 0.6, walkHalf: 1.05, poleOffset: 0.85 } as const

/** A stable height per home (1.0 to 1.7), so the street is not a row of identical cubes. */
export function homeHeight(meterId: string): number {
  let h = 0
  for (const c of meterId) h = (h * 31 + c.charCodeAt(0)) % 997
  return 1 + (h % 8) / 10
}

/** +1 when the home's street-facing wall is on its +z side, −1 when on its −z side. */
export const streetSide = (h: Home): 1 | -1 => (h.side === 0 ? 1 : -1)

/** Palms: at the street ends, in the gardens between the two streets, and behind the back rows. */
export const PALMS: [number, number][] = [
  ...[-13.5, 13.5].flatMap((x) =>
    (['F1', 'F2'] as const).flatMap(
      (f) =>
        [
          [x, FEEDER_Z[f] - 1.6],
          [x, FEEDER_Z[f] + 1.6],
        ] as [number, number][],
    ),
  ),
  ...[-10, -5, 0, 5, 10].map((x) => [x, 0] as [number, number]),
  ...[-9, -3, 3, 9].flatMap(
    (x) =>
      [
        [x, -8.6],
        [x, 8.6],
      ] as [number, number][],
  ),
]

/** Three palm heights, mixed along the streets; the index picks one, so a palm never changes height. */
export const PALM_MODELS = ['palm-s', 'palm-m', 'palm-l'] as const

/** Walled courtyard gardens (3.6 by 1.8) in the strip between the two streets, between the palms. */
export const GARDENS: [number, number][] = [-7.5, -2.5, 2.5, 7.5].map((x) => [x, 0])

/** Olive trees behind the back rows, between the palms there. */
export const OLIVES: [number, number][] = [-12, -6, 0, 6, 12].flatMap((x) => [
  [x, -8.6] as [number, number],
  [x, 8.6] as [number, number],
])

/** A potted shrub in each gap between neighbouring homes, just behind their street walls. */
export const PLANTERS: [number, number][] = Array.from({ length: 11 }, (_, i) => -10 + i * 2).flatMap((x) =>
  Object.values(FEEDER_Z).flatMap((z) => [
    [x, z - 1.3] as [number, number],
    [x, z + 1.3] as [number, number],
  ]),
)

/** Flowering shrubs closing each row of homes at both street ends. */
export const SHRUBS: [number, number][] = [-12.7, 12.7].flatMap((x) =>
  Object.values(FEEDER_Z).flatMap((z) => [
    [x, z - 1.5] as [number, number],
    [x, z + 1.5] as [number, number],
  ]),
)

/** The avenue joining the districts, just south of their plots, and the substation feeding them. */
export const AVENUE_Z = 13
export const SUBSTATION_POS: Vec3 = [0, 0, 19]

/** The Kenney suburban houses the homes are drawn with, and the height of each one's roof top. */
export const HOUSE_MODELS = [
  { file: 'building-type-a', top: 0.83 },
  { file: 'building-type-c', top: 1.03 },
  { file: 'building-type-d', top: 1.24 },
  { file: 'building-type-f', top: 1.14 },
  { file: 'building-type-h', top: 0.74 },
  { file: 'building-type-j', top: 1.04 },
  { file: 'building-type-l', top: 1.05 },
  { file: 'building-type-n', top: 1.14 },
  { file: 'building-type-q', top: 0.92 },
  { file: 'building-type-t', top: 1.16 },
] as const

/** A stable house model per home, so a street mixes styles but never reshuffles. */
export function homeModel(meterId: string): number {
  let h = 7
  for (const c of meterId) h = (h * 131 + c.charCodeAt(0)) % 10007
  return h % HOUSE_MODELS.length
}
