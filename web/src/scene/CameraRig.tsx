import { useRef } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { MOTION, REDUCED_MOTION } from '../theme'
import type { Vec3 } from './layout'

/** Isometric view direction, as in the Phase 1 renders. */
const ISO = new THREE.Vector3(1, 1, 1).normalize().multiplyScalar(80)
/** Pixels per world unit = canvas width / (span × this). Raise it if the scene is cropped. */
const FIT = 1.25

export function CameraRig({ target, span }: { target: Vec3; span: number }) {
  const look = useRef(new THREE.Vector3(...target))
  const goal = useRef(new THREE.Vector3())
  useFrame((state, dt) => {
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
