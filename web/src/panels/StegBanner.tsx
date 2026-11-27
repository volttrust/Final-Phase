import { useShallow } from 'zustand/react/shallow'
import { stegKeys, useTwin } from '../store'
import { S } from '../strings.en'

export function StegBanner({ total }: { total: number }) {
  const keys = useTwin(useShallow((s) => stegKeys(s, total)))
  if (!keys.length) return null
  return (
    <div
      role="alert"
      className="absolute left-1/2 top-16 z-30 -translate-x-1/2 rounded-md bg-navy px-4 py-2 text-white shadow"
    >
      {S.steg}
    </div>
  )
}
