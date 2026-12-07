/** Colours for the 3D scene. Tailwind classes use the same values from src/index.css. */
export const COLORS = {
  navy: '#0a2b45',
  dayBackground: '#eef3f7',
  dayGround: '#dfe8ef',
  nightGround: '#0f2a40',
  house: '#ffffff',
  houseNight: '#8fa0b0', // multiplies the house texture under night light
  roof: '#1f3f7a',
  roofNight: '#142040',
  transformer: '#c9b89a',
  line: '#7d93a6',
  window: '#ffc96b',
  true: '#ffc96b',
  trueDark: '#c98a12',
  reported: '#8fe3f5',
  reportedDark: '#1f8fae',
  eventNight: '#4f8fa0',
  flagged: '#ff9e9e',
  confirmed: '#8de8b4',
  sand: '#ecdcbf',
  cityBlock: '#e9e4d8',
  sidewalk: '#ddd5c5',
  shutter: '#2b7bc0',
  palmTrunk: '#8a6a45',
  palmLeaf: '#4f8a3a',
  lineGlow: '#ffcf6b',
} as const

/** Durations agreed in the design: fluid, no overshoot. */
export const MOTION = {
  cameraSeconds: 0.9, // every camera move, eased in and out, however far
  truthSeconds: 1.2,
  arcSeconds: 1.0,
  voteArcSeconds: 2.5,
  panelSeconds: 0.25,
  introSeconds: 7,
} as const

/** Both renderers draw at this density, so the map and the twin are equally sharp at the hand-off. */
export const PIXEL_RATIO = typeof window === 'undefined' ? 1 : Math.min(window.devicePixelRatio || 1, 1.5)

export const REDUCED_MOTION =
  typeof window !== 'undefined' &&
  typeof window.matchMedia === 'function' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches
