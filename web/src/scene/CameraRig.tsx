import { useEffect, useRef } from 'react'
import * as THREE from 'three'
import { useFrame, useThree } from '@react-three/fiber'
import { MOTION, REDUCED_MOTION } from '../theme'
import { handoffSpan } from '../lib/geo'
import { useTwin } from '../store'
import { Glide } from './glide'
import { FIT, ISO, panelWidth, type Vec3 } from './layout'

const DIR = ISO.clone().normalize()
const SETTLE_SECONDS = 3

/**
 * `panel`: the side panel covers the right of the view. The view keeps its full width; the camera
 * frames the target in the part left free, and glides that framing along with the rest.
 */
export function CameraRig({ target, span, panel }: { target: Vec3; span: number; panel: boolean }) {
  const viewport = useThree((s) => s.size.width)
  const inset = panel ? panelWidth(viewport) : 0
  const look = useRef(new THREE.Vector3(...target))
  /** Where the camera looks and how much it shows (log of the span), moved in fixed-time eased glides. */
  const glide = useRef(new Glide([...target, Math.log(span), inset]))
  /** 0..1 progress of the glide from the hand-off framing; 1 = the twin's own camera rules. */
  const settle = useRef(useTwin.getState().settled ? 1 : 0)
  const settleFrom = useRef(1)
  // not "is the intro running": a quick Esc can finish it before the twin even mounts
  const fromGlobe = useRef(!useTwin.getState().settled)
  // a replay from the Map button hands over again
  useEffect(
    () =>
      useTwin.subscribe((s) => {
        if (s.intro === 'playing') fromGlobe.current = true
      }),
    [],
  )
  useFrame((state, dt) => {
    const camera = state.camera as THREE.OrthographicCamera
    const goal = [...target, Math.log(span), inset]
    const { width, height } = state.size
    let free = width - inset
    const intro = useTwin.getState().intro
    // while the globe fades out, hold exactly what the map shows: a moving twin under the fade is the seam
    if (fromGlobe.current || intro === 'revealing') {
      fromGlobe.current = false
      settle.current = 0
      glide.current.jump(goal)
      look.current.set(...target)
      camera.zoom = state.size.width / (handoffSpan(state.size.width) * FIT)
      settleFrom.current = camera.zoom
    } else if (REDUCED_MOTION) {
      glide.current.jump(goal)
      look.current.set(...target)
      camera.zoom = (width - inset) / (span * FIT)
    } else {
      // from one neighborhood to the next: leave and arrive at rest, in the same time however far
      const [x, y, z, logSpan, covered] = glide.current.step(goal, dt, MOTION.cameraSeconds)
      look.current.set(x, y, z)
      free = width - covered
      const zoom = free / (Math.exp(logSpan) * FIT)
      if (settle.current < 1) {
        // then glide in: eased in and out over a fixed time, evenly in proportion (log of zoom),
        // so the first instant after the hand-off is still and nothing jumps
        settle.current = Math.min(1, settle.current + Math.min(dt, 0.1) / SETTLE_SECONDS)
        if (settle.current === 1) useTwin.getState().settle()
        const k = settle.current * settle.current * (3 - 2 * settle.current)
        camera.zoom = Math.exp(THREE.MathUtils.lerp(Math.log(settleFrom.current), Math.log(zoom), k))
      } else {
        camera.zoom = zoom
      }
    }
    // stand back far enough that the whole visible ground stays in front of the camera at any zoom
    const distance = Math.max(ISO.length(), (state.size.width / camera.zoom) * 1.2)
    camera.position.copy(look.current).addScaledVector(DIR, distance)
    camera.far = distance * 4
    // the haze is tuned for the twin's own zoom: keep it the same distance in front of the city
    if (state.scene.fog instanceof THREE.Fog) {
      state.scene.fog.near = distance - 10
      state.scene.fog.far = distance + 150 + (distance - ISO.length())
    }
    camera.lookAt(look.current)
    // slide the picture so the target sits in the middle of the part the panel leaves free
    camera.setViewOffset(width, height, (width - free) / 2, 0, width, height)
    camera.updateProjectionMatrix()
  })
  return null
}
