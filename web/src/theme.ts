/** Colours for the 3D scene. Tailwind classes use the same values from src/index.css. */
export const COLORS = {
  navy: '#0a2b45',
  dayBackground: '#eef3f7',
  dayGround: '#dfe8ef',
  nightGround: '#0f2a40',
  house: '#ffffff',
  houseNight: '#3a4b5a',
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
} as const

/** Durations agreed in the design: fluid, no overshoot. */
export const MOTION = {
  cameraLambda: 6, // exponential damping: about 0.8 s to arrive
  fadeLambda: 10,
  truthSeconds: 1.2,
  arcSeconds: 1.0,
  panelSeconds: 0.25,
  introSeconds: 7,
} as const

export const REDUCED_MOTION =
  typeof window !== 'undefined' &&
  typeof window.matchMedia === 'function' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches
