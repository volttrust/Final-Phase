import * as THREE from 'three'
import type { Home } from '../types'

export type Vec3 = [number, number, number]

export const NB_SPACING = 40
export const FEEDER_Z = { F1: -5, F2: 5 } as const
export const HOME_SIZE: Vec3 = [1.4, 1.2, 1.4]
export const TRANSFORMER_POS: Vec3 = [-16, 0, 0]
export const EXPANDED_SPAN = 36
/** Width of the right-hand panel in expanded view; the canvas shrinks by this much. */
export const PANEL_WIDTH = 360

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
