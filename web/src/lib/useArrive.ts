import { useEffect, useState } from 'react'
import { REDUCED_MOTION } from '../theme'

/**
 * Starts at `from` and takes `value` on the next frame, so an Astryx ProgressBar fills in as it arrives
 * instead of appearing already full. Under reduced motion it shows `value` at once, as Astryx does.
 */
export function useArrive(value: number, from = 0): number {
  const [shown, setShown] = useState(REDUCED_MOTION ? value : from)
  useEffect(() => {
    const id = requestAnimationFrame(() => setShown(value))
    return () => cancelAnimationFrame(id)
  }, [value])
  return shown
}
