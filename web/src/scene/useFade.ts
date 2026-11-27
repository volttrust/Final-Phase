import { useRef } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { MOTION, REDUCED_MOTION } from '../theme'

/** Fades every material in the group toward `visible`, then hides the group so it takes no clicks. */
export function useFade(visible: boolean) {
  const group = useRef<THREE.Group>(null)
  const value = useRef(visible ? 1 : 0)
  useFrame((_, dt) => {
    const g = group.current
    if (!g) return
    const goal = visible ? 1 : 0
    value.current = REDUCED_MOTION ? goal : THREE.MathUtils.damp(value.current, goal, MOTION.fadeLambda, dt)
    if (Math.abs(value.current - goal) < 0.01) value.current = goal
    g.visible = value.current > 0
    g.traverse((o) => {
      const m = (o as THREE.Mesh).material
      for (const mat of Array.isArray(m) ? m : m ? [m] : []) {
        mat.transparent = true
        mat.opacity = value.current
      }
    })
  })
  return group
}
