import type { RunState, Selection } from '../store'

/**
 * Where the home → attack → verdict path stands, as the Astryx Stepper reads it: the index of the active
 * step (steps before it show as completed), or 3 when the verdict is in and all three are done.
 */
export function activeStep(sel: Selection | null, run: RunState | null): number {
  if (run?.status === 'done') return 3
  if (run) return 2
  return sel ? 1 : 0
}
