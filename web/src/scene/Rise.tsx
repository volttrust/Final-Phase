import { useRef, type ReactNode } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { useTwin } from '../store'
import { REDUCED_MOTION } from '../theme'

/** Flat while the globe intro covers the twin, then rising out of the satellite ground as it hands over. */
function useRise() {
  const group = useRef<THREE.Group>(null)
  useFrame((_, dt) => {
    const g = group.current
    if (!g) return
    const goal = useTwin.getState().intro === 'playing' ? 0.001 : 1
    g.scale.y = REDUCED_MOTION ? goal : THREE.MathUtils.damp(g.scale.y, goal, 3.5, Math.min(dt, 0.1))
  })
  return group
}

/** Wraps scene parts that should rise out of the ground after the globe intro. */
export function Rise({ children }: { children: ReactNode }) {
  const group = useRise()
  return <group ref={group}>{children}</group>
}
