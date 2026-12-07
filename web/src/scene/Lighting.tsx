import { useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { Environment } from '@react-three/drei'
import { stepToward } from '../lib/sweep'
import { COLORS, MOTION, REDUCED_MOTION } from '../theme'

// the HDRI sky carries most of the fill light; the sun adds direction and shadows
const DAY = { ambient: 0.35, sun: 1.4, sky: 0.6 }
const NIGHT = { ambient: 0.2, sun: 0.1, sky: 0.08 }
const SKY = `${import.meta.env.BASE_URL}env/sky_1k.hdr`
const HAZE = { near: 70, far: 230 }
const BG_DAY = new THREE.Color(COLORS.dayBackground)
const BG_NIGHT = new THREE.Color(COLORS.navy)

/** Sun with soft shadows by day; dimmed at night so only windows, lines and current glow. */
/** Frames of shadow redraw once the scene is up: long enough for the models to arrive. */
const SHADOW_FRAMES = 40

export function Lighting({ truth, fog }: { truth: boolean; fog: boolean }) {
  // the sun and the buildings stay put when the camera moves, so shadows are drawn only as the scene
  // loads (and while the boards rise, which asks for its own redraws); redrawing them during a camera
  // move re-renders every city block into the shadow map and stalls the move
  const shadowFrames = useRef(SHADOW_FRAMES)
  const ambient = useRef<THREE.AmbientLight>(null)
  const sun = useRef<THREE.DirectionalLight>(null)
  const background = useRef(new THREE.Color(COLORS.dayBackground))
  const haze = useMemo(() => new THREE.Fog(COLORS.dayBackground, HAZE.near, HAZE.far), [])
  const progress = useRef(truth ? 1 : 0)
  useFrame((state, dt) => {
    if (shadowFrames.current > 0) {
      shadowFrames.current -= 1
      state.gl.shadowMap.needsUpdate = true
    }
    const goal = truth ? 1 : 0
    progress.current = REDUCED_MOTION ? goal : stepToward(progress.current, goal, dt / MOTION.truthSeconds)
    const p = progress.current
    if (ambient.current) ambient.current.intensity = THREE.MathUtils.lerp(DAY.ambient, NIGHT.ambient, p)
    if (sun.current) sun.current.intensity = THREE.MathUtils.lerp(DAY.sun, NIGHT.sun, p)
    state.scene.environmentIntensity = THREE.MathUtils.lerp(DAY.sky, NIGHT.sky, p)
    // the bloom pass draws an opaque frame, so the scene paints its own background
    state.scene.background = background.current.copy(BG_DAY).lerp(BG_NIGHT, p)
    // haze hides the city's edge; off during the map intro, whose camera sits far beyond it
    haze.color.copy(background.current)
  })
  return (
    <>
      {/* attached when the scene is built, not in the frame loop: shaders compiled while the globe shows
          (no frames yet) must already include the haze, or all of them recompile at the hand-off */}
      {fog && <primitive object={haze} attach="fog" />}
      <Environment files={SKY} />
      <ambientLight ref={ambient} intensity={DAY.ambient} />
      <directionalLight
        ref={sun}
        position={[30, 50, 20]}
        intensity={DAY.sun}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-70}
        shadow-camera-right={70}
        shadow-camera-top={40}
        shadow-camera-bottom={-40}
        shadow-camera-far={200}
        shadow-bias={-0.0005}
      />
    </>
  )
}
