import { useLayoutEffect } from 'react'
import { useTwin } from '../store'
import { S } from '../strings.en'

/** The label stays on screen while the globe shows; Escape skips straight to the twin. */
export function IntroOverlay() {
  const playing = useTwin((s) => s.intro === 'playing')
  const skipIntro = useTwin((s) => s.skipIntro)
  // before paint, so a key pressed the moment the label shows is never lost
  useLayoutEffect(() => {
    if (!playing) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && skipIntro()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [playing, skipIntro])
  if (!playing) return null
  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-8 z-30 flex flex-col items-center gap-1 text-center">
      <p className="rounded bg-white/90 px-3 py-1 text-lg font-semibold text-navy shadow">{S.intro.label}</p>
      <p className="text-sm text-slate-600">{S.intro.skip}</p>
      <p className="text-xs text-slate-300">{S.intro.credit}</p>
    </div>
  )
}
