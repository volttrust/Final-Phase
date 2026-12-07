/** 0 = day, 1 = night, for a point at x while the truth sweep is at `progress` (0..1), left to right. */
export function sweepMix(progress: number, x: number, xmin = -14, xmax = 14, band = 6): number {
  const front = xmin - band + progress * (xmax - xmin + 2 * band)
  return Math.min(1, Math.max(0, (front - x) / band))
}

export function stepToward(value: number, goal: number, step: number): number {
  return value < goal ? Math.min(goal, value + step) : Math.max(goal, value - step)
}
