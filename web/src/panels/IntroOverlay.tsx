import { useEffect } from 'react'
import { useTwin } from '../store'
import { S } from '../strings.en'

/** The label stays on screen for the whole intro; any key or click skips it. */
export function IntroOverlay({ source }: { source: string | null }) {
  const playing = useTwin((s) => s.intro === 'playing') && source !== null
  const skipIntro = useTwin((s) => s.skipIntro)
  useEffect(() => {
    if (!playing) return
    window.addEventListener('keydown', skipIntro)
    window.addEventListener('pointerdown', skipIntro)
    return () => {
      window.removeEventListener('keydown', skipIntro)
      window.removeEventListener('pointerdown', skipIntro)
    }
  }, [playing, skipIntro])
  if (!playing) return null
  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-8 z-30 flex flex-col items-center gap-1 text-center">
      <p className="rounded bg-white/90 px-3 py-1 text-lg font-semibold text-navy shadow">{S.intro.label}</p>
      <p className="text-sm text-slate-600">{S.intro.skip}</p>
      {source && <p className="text-xs text-slate-500">{source}</p>}
    </div>
  )
}
