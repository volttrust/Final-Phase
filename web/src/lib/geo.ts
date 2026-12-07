import { FIT } from '../scene/layout'

/** The twin's world origin on the real map (same as scripts/export_tunis_city.py); 1 unit = 7 m. */
export const ORIGIN = { lat: 36.7995, lon: 10.179 }
const M_PER_UNIT = 7
const COS0 = Math.cos((ORIGIN.lat * Math.PI) / 180)

/** World units (x east, z south) of a point, by the same projection as the OSM city. */
export function project(lat: number, lon: number): [number, number] {
  // + 0 turns −0 into 0
  return [
    ((lon - ORIGIN.lon) * COS0 * 111_320) / M_PER_UNIT + 0,
    (-(lat - ORIGIN.lat) * 110_540) / M_PER_UNIT + 0,
  ]
}

export function tileOf(lat: number, lon: number, z: number): { x: number; y: number } {
  const n = 2 ** z
  const x = Math.floor(((lon + 180) / 360) * n)
  const y = Math.floor(((1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2) * n)
  return { x, y }
}

const tileLon = (x: number, z: number) => (x / 2 ** z) * 360 - 180
const tileLat = (y: number, z: number) =>
  (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / 2 ** z))) * 180) / Math.PI

/** A tile's footprint in world units: x0 west, x1 east, z0 north, z1 south. */
export function tileRect(z: number, x: number, y: number) {
  const [x0, z0] = project(tileLat(y, z), tileLon(x, z))
  const [x1, z1] = project(tileLat(y + 1, z), tileLon(x + 1, z))
  return { x0, x1, z0, z1 }
}

/** Where the fly-in ends: the twin's own isometric view (camera along +x+y+z, so looking north-west). */
export const HANDOFF = {
  zoom: 13, // MapLibre zoom 13 draws the 256-px zoom-14 tiles one texel per pixel: closer only upscales
  pitch: 90 - (Math.atan(1 / Math.SQRT2) * 180) / Math.PI,
  bearing: -45,
}

/** The twin camera span that frames what MapLibre shows at the hand-off, for a view `width` pixels wide. */
export function handoffSpan(width: number): number {
  const metresPerPixel = (78_271.517 * COS0) / 2 ** HANDOFF.zoom
  return (width * metresPerPixel) / M_PER_UNIT / FIT
}

/** The globe's radius on screen at a MapLibre globe zoom, in CSS pixels: 512 · 2^zoom / 2π. */
export const globeRadius = (zoom: number): number => (512 * 2 ** zoom) / (2 * Math.PI)
