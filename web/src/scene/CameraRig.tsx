import { useRef } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { MOTION, REDUCED_MOTION } from '../theme'
import { FIT, ISO, type Vec3 } from './layout'

export function CameraRig({
  target,
  span,
  paused = false,
}: {
  target: Vec3
  span: number
  paused?: boolean
}) {
  const look = useRef(new THREE.Vector3(...target))
  const goal = useRef(new THREE.Vector3())
  useFrame((state, dt) => {
    if (paused) {
      look.current.set(...target) // hand-off starts from the current target, not a stale one
      return
    }
    const camera = state.camera as THREE.OrthographicCamera
    goal.current.set(...target)
    const zoom = state.size.width / (span * FIT)
    if (REDUCED_MOTION) {
      look.current.copy(goal.current)
      camera.zoom = zoom
    } else {
      look.current.x = THREE.MathUtils.damp(look.current.x, goal.current.x, MOTION.cameraLambda, dt)
      look.current.y = THREE.MathUtils.damp(look.current.y, goal.current.y, MOTION.cameraLambda, dt)
      look.current.z = THREE.MathUtils.damp(look.current.z, goal.current.z, MOTION.cameraLambda, dt)
      camera.zoom = THREE.MathUtils.damp(camera.zoom, zoom, MOTION.cameraLambda, dt)
    }
    camera.position.copy(look.current).add(ISO)
    camera.lookAt(look.current)
    camera.updateProjectionMatrix()
  })
  return null
}
