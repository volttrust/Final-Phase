import { useEffect, useRef, useState, type RefObject } from 'react'
import { ORIGIN } from '../lib/geo'
import { formatCoord, type IntroStats } from '../lib/introStats'
import { S } from '../strings.en'

/** A still field of stars with a faint band across it, drawn once for the screen it opens on. */
function Stars() {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const c = canvas.current
    const ctx = c?.getContext('2d')
    if (!c || !ctx) return
    const dpr = window.devicePixelRatio || 1
    const [w, h] = [c.clientWidth, c.clientHeight]
    c.width = w * dpr
    c.height = h * dpr
    ctx.scale(dpr, dpr)
    let seed = 7
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
    const band = ctx.createLinearGradient(0, h, w, 0)
    band.addColorStop(0, 'rgba(0,0,0,0)')
    band.addColorStop(0.45, 'rgba(120,140,200,0.08)')
    band.addColorStop(0.55, 'rgba(160,150,210,0.1)')
    band.addColorStop(1, 'rgba(0,0,0,0)')
    ctx.fillStyle = band
    ctx.fillRect(0, 0, w, h)
    const count = Math.round((w * h) / 2600)
    for (let i = 0; i < count; i++) {
      const bright = rnd() < 0.04
      ctx.globalAlpha = 0.3 + rnd() * 0.7
      ctx.fillStyle = rnd() < 0.15 ? '#ffd9b0' : rnd() < 0.3 ? '#bcd4ff' : '#ffffff'
      ctx.beginPath()
      ctx.arc(rnd() * w, rnd() * h, bright ? 1.6 : 0.3 + rnd() * 0.9, 0, Math.PI * 2)
      ctx.fill()
    }
  }, [])
  return <canvas ref={canvas} className="absolute inset-0 h-full w-full" />
}

/** Counts up from 0 to `value` once, quickly at first and easing into the number. */
function useCountUp(value: number, ms = 1400): number {
  const [shown, setShown] = useState(0)
  useEffect(() => {
    let frame = 0
    const t0 = performance.now()
    const step = (t: number) => {
      const k = Math.min(1, (t - t0) / ms)
      setShown(Math.round(value * (1 - (1 - k) ** 3)))
      if (k < 1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [value, ms])
  return shown
}

function Stat({ label, value, alert = false }: { label: string; value: number; alert?: boolean }) {
  const shown = useCountUp(value)
  return (
    <div className={`flex gap-2 ${alert ? 'text-amber-300' : 'text-[#7fa9d9]'}`}>
      <span className="uppercase">{label}</span>
      <span className="flex-1 overflow-hidden whitespace-nowrap opacity-60">{'.'.repeat(40)}</span>
      <span className="tabular-nums">{shown}</span>
    </div>
  )
}

/**
 * Behind and around the globe while it waits: stars, the atmosphere's glow, the question the demo answers,
 * and a readout locked on Tunis. The reticle and its leader are moved by the globe each frame.
 */
export function IntroBackdrop({
  stats,
  radius,
  hidden,
  reticle,
  leader,
  readout,
}: {
  stats: IntroStats
  radius: number
  hidden: boolean
  reticle: RefObject<HTMLDivElement | null>
  leader: RefObject<SVGPolylineElement | null>
  readout: RefObject<HTMLDivElement | null>
}) {
  const edge = (radius / (radius + 110)) * 100
  const fade = `transition-opacity duration-1000 ease-out ${hidden ? 'opacity-0' : 'opacity-100'}`
  return (
    <>
      <div className={`absolute inset-0 ${fade}`}>
        <Stars />
        <div
          className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full"
          style={{
            width: 2 * (radius + 110),
            height: 2 * (radius + 110),
            // closest-side: the stops are fractions of the glow's own radius. Clear inside, so while the globe's
            // images load there is only a ring, not a blue disc
            background: `radial-gradient(circle closest-side, rgba(120,180,255,0) ${edge - 6}%, rgba(120,180,255,0.7) ${edge - 1}%, rgba(80,150,255,0.22) ${edge + 4}%, rgba(40,90,200,0) 100%)`,
          }}
        />
      </div>
      <div className={`pointer-events-none absolute inset-0 z-10 hidden font-sans lg:block ${fade}`}>
        <svg className="absolute inset-0 h-full w-full">
          <polyline ref={leader} fill="none" stroke="rgba(150,200,255,0.4)" strokeWidth={1} />
        </svg>
        <div
          ref={reticle}
          className="absolute left-0 top-0 h-[52px] w-[52px] rounded-full border border-[rgba(150,200,255,0.55)] opacity-0 transition-opacity duration-500"
        >
          <span className="absolute left-1/2 top-1/2 h-1.5 w-1.5 -translate-x-1/2 -translate-y-1/2 animate-ping rounded-full bg-amber-300" />
          <span className="absolute left-1/2 top-1/2 h-1.5 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-amber-300" />
        </div>
        <div
          className="absolute left-[5vw] top-1/2 w-[calc(50vw-var(--r)-9vw)] -translate-y-1/2"
          style={{ ['--r' as string]: `${radius}px` }}
        >
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-[#7fa9d9]">{S.intro.kicker}</p>
          <p className="mt-3 text-[clamp(28px,3.3vw,56px)] font-bold leading-[1.05] text-white">
            {S.intro.headline}
          </p>
          <p className="mt-5 max-w-md text-[clamp(14px,1.1vw,18px)] leading-relaxed text-[#a9c3e3]">
            {S.intro.lede(stats.meters, stats.neighborhoods)}
          </p>
        </div>
        <div
          ref={readout}
          className="absolute right-[5vw] top-[22%] w-[min(300px,calc(50vw-var(--r)-9vw))] font-mono text-[13px] leading-[1.9]"
          style={{ ['--r' as string]: `${radius}px` }}
        >
          <p className="text-[15px] uppercase tracking-wider text-white">{S.intro.target}</p>
          <p className="text-[#9fc2ea]">{formatCoord(ORIGIN.lat, ORIGIN.lon)}</p>
          <div className="mt-3">
            <Stat label={S.intro.stats.neighborhoods} value={stats.neighborhoods} />
            <Stat label={S.intro.stats.meters} value={stats.meters} />
            <Stat label={S.intro.stats.solar} value={stats.solar} />
            <Stat label={S.intro.stats.alerts} value={stats.alerts} alert />
          </div>
        </div>
      </div>
    </>
  )
}
