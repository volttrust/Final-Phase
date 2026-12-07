import { useEffect, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { HANDOFF, ORIGIN, globeRadius } from '../lib/geo'
import type { IntroStats } from '../lib/introStats'
import { IntroBackdrop } from './IntroBackdrop'
import { PIXEL_RATIO, REDUCED_MOTION } from '../theme'

const TILES = `${location.origin}${import.meta.env.BASE_URL}tiles/`
// short: the twin underneath already shows the same satellite ground from the same angle
const FADE_MS = 400

const STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    sat: { type: 'raster', tileSize: 256, maxzoom: 14, tiles: [`${TILES}sat/{z}/{x}/{y}.jpg`] },
  },
  sky: { 'atmosphere-blend': 1, 'sky-color': '#7fb5ff', 'horizon-color': '#ffffff', 'fog-color': '#c9dcff' },
  layers: [
    // see-through: the stars and the glow behind the map show around the globe
    { id: 'space', type: 'background', paint: { 'background-color': 'rgba(0, 0, 0, 0)' } },
    // no cross-fade: blending a blurry parent tile into the sharp one is the blur people saw
    { id: 'sat', type: 'raster', source: 'sat', paint: { 'raster-fade-duration': 0 } },
  ],
}

const SPIN_DEG_PER_S = 3
/** A narrow field of view is almost orthographic, like the twin's camera, so shapes don't shift at the swap. */
const FINAL_FOV = 10
const START: [number, number] = [14, 28]
const START_ZOOM = 1.6
/** Tunis is on the side of the globe facing us while it is this close (in degrees) to the globe's centre. */
const FACING_DEG = 72

function degreesApart([lon1, lat1]: [number, number], [lon2, lat2]: [number, number]): number {
  const r = Math.PI / 180
  const c =
    Math.sin(lat1 * r) * Math.sin(lat2 * r) +
    Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.cos((lon1 - lon2) * r)
  return Math.acos(Math.min(1, Math.max(-1, c))) / r
}

/** Satellite globe that turns slowly until a click, scroll or Enter/Space, then flies over Tunisia and dives over Tunis. */
export default function GlobeIntro({
  stats,
  onReveal,
  onDone,
}: {
  stats: IntroStats
  onReveal: () => void
  onDone: () => void
}) {
  const box = useRef<HTMLDivElement>(null)
  const reticle = useRef<HTMLDivElement>(null)
  const leader = useRef<SVGPolylineElement>(null)
  const readout = useRef<HTMLDivElement>(null)
  const [fading, setFading] = useState(false)
  const [flying, setFlying] = useState(false)

  useEffect(() => {
    if (!box.current || REDUCED_MOTION) return
    const map = new maplibregl.Map({
      container: box.current,
      style: STYLE,
      center: START,
      zoom: START_ZOOM,
      interactive: false,
      pixelRatio: PIXEL_RATIO,
      attributionControl: false,
    })
    const timers: number[] = []
    const later = (ms: number, fn: () => void) => timers.push(window.setTimeout(fn, ms))
    let spin = 0
    let flying = false
    // the reticle rides on Tunis while it faces us, its leader running to the readout
    const track = (center: [number, number]) => {
      const r = reticle.current
      const line = leader.current
      const panel = readout.current?.getBoundingClientRect()
      const frame = box.current?.getBoundingClientRect()
      if (!r || !line || !panel || !frame) return
      const facing = degreesApart(center, [ORIGIN.lon, ORIGIN.lat]) < FACING_DEG
      const p = map.project([ORIGIN.lon, ORIGIN.lat])
      r.style.transform = `translate(${p.x - 26}px, ${p.y - 26}px)`
      r.style.opacity = facing ? '1' : '0'
      const [ax, ay] = [panel.left - frame.left - 18, panel.top - frame.top + 12]
      line.setAttribute('points', facing ? `${p.x + 20},${p.y - 14} ${ax - 60},${ay} ${ax},${ay}` : '')
    }
    const turn = (t0: number) => (t: number) => {
      const center: [number, number] = [START[0] + ((t - t0) / 1000) * SPIN_DEG_PER_S, START[1]]
      map.jumpTo({ center })
      track(center)
      spin = requestAnimationFrame(turn(t0))
    }
    const fly = (e: Event) => {
      if (flying || (e instanceof KeyboardEvent && e.key !== 'Enter' && e.key !== ' ')) return
      flying = true
      setFlying(true)
      cancelAnimationFrame(spin)
      map.flyTo({ center: [9.7, 34.6], zoom: 5.6, pitch: 40, duration: 2600, essential: true })
      // ends exactly where the twin's camera starts: same spot, tilt and heading
      later(2700, () => {
        map.flyTo({ center: [ORIGIN.lon, ORIGIN.lat], ...HANDOFF, duration: 3000, essential: true })
        // on the final approach, become what the twin is: a near-flat camera (a cheap camera setting).
        // No 3D terrain at all: rebuilding relief as tiles arrive froze the flight for up to 0.6 s
        const fov0 = map.getVerticalFieldOfView()
        const t0 = performance.now()
        const narrow = (t: number) => {
          const k = Math.min(1, (t - t0) / 3000)
          map.setVerticalFieldOfView(fov0 + (FINAL_FOV - fov0) * k * k * (3 - 2 * k))
          if (k < 1) spin = requestAnimationFrame(narrow)
        }
        spin = requestAnimationFrame(narrow)
      })
      later(5800, () => {
        onReveal()
        setFading(true)
      })
      later(5800 + FADE_MS, onDone)
    }
    map.on('style.load', () => {
      map.setProjection({ type: 'globe' })
      spin = requestAnimationFrame((t) => turn(t)(t))
    })
    window.addEventListener('pointerdown', fly)
    window.addEventListener('wheel', fly, { passive: true })
    window.addEventListener('keydown', fly)
    return () => {
      timers.forEach(clearTimeout)
      cancelAnimationFrame(spin)
      window.removeEventListener('pointerdown', fly)
      window.removeEventListener('wheel', fly)
      window.removeEventListener('keydown', fly)
      // tearing a WebGL map down blocks the main thread: do it after the twin's glide has started
      window.setTimeout(() => map.remove(), 4000)
    }
  }, [onReveal, onDone])

  return (
    <div
      aria-hidden
      className="absolute inset-x-0 bottom-0 top-14 z-20 bg-[#02060d] transition-opacity ease-out"
      style={{ opacity: fading ? 0 : 1, transitionDuration: `${FADE_MS}ms` }}
    >
      <IntroBackdrop
        stats={stats}
        radius={globeRadius(START_ZOOM)}
        hidden={flying}
        reticle={reticle}
        leader={leader}
        readout={readout}
      />
      {/* MapLibre makes its container position: relative, so the map lives in an inner box */}
      <div className="absolute inset-0">
        <div ref={box} className="h-full w-full" />
      </div>
    </div>
  )
}
