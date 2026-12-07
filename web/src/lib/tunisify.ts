type Rgb = [number, number, number]

export interface Family {
  /** Which pixels belong to the family. */
  is: (r: number, g: number, b: number) => boolean
  /** The family's reference shade, and what it becomes; other shades keep their brightness relative to it. */
  from: Rgb
  to: Rgb
}

/** Kenney's suburban palette made Tunisian: green roofs whitewashed, purple trim in Tunis blue. */
export const TUNIS_FAMILIES: Family[] = [
  { is: (r, g, b) => g > r + 30 && g > b + 20, from: [97, 203, 139], to: [236, 231, 220] },
  { is: (r, g, b) => b > g + 60 && r > g + 30, from: [168, 120, 232], to: [31, 111, 178] },
]

const luma = (r: number, g: number, b: number) => 0.299 * r + 0.587 * g + 0.114 * b

/** Recolours every pixel of each family in RGBA data, in place, keeping its shading; alpha is left alone. */
export function recolorFamilies(data: Uint8ClampedArray, families: Family[]): void {
  for (let i = 0; i < data.length; i += 4) {
    const [r, g, b] = [data[i], data[i + 1], data[i + 2]]
    const f = families.find((x) => x.is(r, g, b))
    if (!f) continue
    const k = luma(r, g, b) / luma(...f.from)
    data[i] = Math.round(f.to[0] * k)
    data[i + 1] = Math.round(f.to[1] * k)
    data[i + 2] = Math.round(f.to[2] * k)
  }
}
