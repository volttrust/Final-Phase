import { useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { Html, QuadraticBezierLine } from '@react-three/drei'
import type { Arc } from '../store'
import { COLORS, MOTION, REDUCED_MOTION } from '../theme'
import type { Neighborhood } from '../types'
import { BOARD } from './boardLayout'
import { neighborhoodOrigin } from './layout'

/** A card flies along each arc once, then onDone() clears the arcs. */
export function PatternArcs({
  arcs,
  neighborhoods,
  onDone,
}: {
  arcs: Arc[]
  neighborhoods: Neighborhood[]
  onDone: () => void
}) {
  const t = useRef(0)
  const done = useRef(false)
  const cards = useRef<(THREE.Mesh | null)[]>([])
  const curves = useMemo(() => {
    const at = (id: string) =>
      neighborhoodOrigin(
        neighborhoods.findIndex((n) => n.id === id),
        neighborhoods.length,
      )
    return arcs.flatMap((a) =>
      a.to.map((to) => {
        const [x0, , z0] = at(a.from)
        const [x1, , z1] = at(to)
        return new THREE.QuadraticBezierCurve3(
          new THREE.Vector3(x0, BOARD.lift + 4, z0),
          new THREE.Vector3((x0 + x1) / 2, BOARD.lift + 18, (z0 + z1) / 2),
          new THREE.Vector3(x1, BOARD.lift + 4, z1),
        )
      }),
    )
  }, [arcs, neighborhoods])
  const labels = useMemo(() => arcs.flatMap((a) => a.to.map(() => a.label)), [arcs])

  useFrame((_, dt) => {
    // the vote is the moment of the demo: give it time to be read; cap dt so slow frames don't skip it
    const seconds = arcs.some((a) => a.key === 'vote') ? MOTION.voteArcSeconds : MOTION.arcSeconds
    t.current = REDUCED_MOTION ? 1 : Math.min(1, t.current + Math.min(dt, 0.1) / seconds)
    curves.forEach((c, i) => cards.current[i]?.position.copy(c.getPoint(t.current)))
    if (t.current >= 1 && !done.current) {
      done.current = true
      onDone()
    }
  })

  return (
    <>
      {curves.map((c, i) => (
        <group key={i}>
          <QuadraticBezierLine
            start={c.v0}
            mid={c.v1}
            end={c.v2}
            color={COLORS.true}
            lineWidth={2}
            dashed
            dashSize={1}
            gapSize={0.6}
          />
          <mesh
            ref={(el) => {
              cards.current[i] = el
            }}
          >
            <boxGeometry args={[1.6, 1, 0.15]} />
            <meshBasicMaterial color={COLORS.true} />
          </mesh>
          {labels[i] && (
            <Html center position={c.getPoint(0.5)}>
              <span className="whitespace-nowrap rounded bg-white px-1.5 py-0.5 text-xs text-slate-700 shadow">
                {labels[i]}
              </span>
            </Html>
          )}
        </group>
      ))}
    </>
  )
}
