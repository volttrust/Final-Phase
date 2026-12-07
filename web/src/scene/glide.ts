/** Smootherstep: leaves and arrives at rest, fastest in the middle. */
export const ease = (k: number): number => k * k * k * (k * (k * 6 - 15) + 10)

const same = (a: number[], b: number[]) => a.every((v, i) => Math.abs(v - b[i]) < 1e-6)

/**
 * Moves a set of numbers to a goal in a fixed time, eased in and out. A new goal starts a new move from
 * wherever the numbers are, so changing your mind mid-way never jumps.
 */
export class Glide {
  private from: number[]
  private to: number[]
  private now: number[]
  private t = 1

  constructor(start: number[]) {
    this.from = [...start]
    this.to = [...start]
    this.now = [...start]
  }

  jump(value: number[]): void {
    this.from = [...value]
    this.to = [...value]
    this.now = [...value]
    this.t = 1
  }

  step(goal: number[], dt: number, seconds: number): number[] {
    if (!same(goal, this.to)) {
      this.from = [...this.now]
      this.to = [...goal]
      this.t = 0
    }
    this.t = Math.min(1, this.t + Math.min(dt, 0.1) / seconds)
    const k = ease(this.t)
    this.now = this.from.map((f, i) => (this.t === 1 ? this.to[i] : f + (this.to[i] - f) * k))
    return [...this.now]
  }
}
