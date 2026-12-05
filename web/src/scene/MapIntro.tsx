import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useFrame, useThree } from '@react-three/fiber'
import { Line } from '@react-three/drei'
import { COLORS, MOTION } from '../theme'
import type { TunisiaMap } from '../types'
import { FIT, ISO, NB_SPACING, neighborhoodOrigin } from './layout'

/** Map units to world units: the country becomes about 60 000 units tall, so the neighborhoods are a dot in Tunis. */
const SCALE = 60
const TUNIS = 'TN-11'
const FAR = 500 // the camera's far plane outside the intro
const DEPTH = { base: 2, tunis: 8 }
/** Turns the map so north points up the screen in the isometric view. */
const NORTH_UP = Math.PI / 4
const ease = (x: number) => (x < 0.5 ? 2 * x * x : 1 - (-2 * x + 2) ** 2 / 2)
const phase = (t: number, a: number, b: number) => THREE.MathUtils.clamp((t - a) / (b - a), 0, 1)

function shapes(rings: [number, number][][], [tx, ty]: [number, number]): THREE.Shape[] {
  return rings.map((r) => new THREE.Shape(r.map(([x, y]) => new THREE.Vector2(x - tx, y - ty))))
}

/** Country → Tunis governorate lifts → three neighborhoods on one MV line → hands the camera to CameraRig. */
export function MapIntro({ map, count, onDone }: { map: TunisiaMap; count: number; onDone: () => void }) {
  const get = useThree((s) => s.get)
  const t = useRef(0)
  const done = useRef(false)
  const tunis = useRef<THREE.Mesh>(null)
  const tunisMat = useRef<THREE.MeshStandardMaterial>(null)
  const markers = useRef<THREE.Group>(null)
  const dots = useRef<(THREE.Mesh | null)[]>([])
  const fade = useRef<THREE.MeshStandardMaterial[]>([])

  const geo = useMemo(() => {
    const extrude = (rings: [number, number][][]) =>
      new THREE.ExtrudeGeometry(shapes(rings, map.tunis), { depth: 1, bevelEnabled: false })
    const others = map.governorates.filter((g) => g.iso !== TUNIS).map((g) => extrude(g.rings))
    const tunisGov = map.governorates.find((g) => g.iso === TUNIS)
    const xs = map.governorates.flatMap((g) => g.rings.flat().map(([x]) => x - map.tunis[0]))
    const ys = map.governorates.flatMap((g) => g.rings.flat().map(([, y]) => y - map.tunis[1]))
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
    return {
      others,
      tunis: tunisGov ? extrude(tunisGov.rings) : null,
      // the plane is drawn with north toward −z
      centre: new THREE.Vector3(((x0 + x1) / 2) * SCALE, 0, (-(y0 + y1) / 2) * SCALE).applyAxisAngle(
        new THREE.Vector3(0, 1, 0),
        NORTH_UP,
      ),
      startSpan: Math.max(x1 - x0, y1 - y0) * SCALE * 1.1,
    }
  }, [map])

  useEffect(() => () => [...geo.others, geo.tunis].forEach((g) => g?.dispose()), [geo])

  const endSpan = count * NB_SPACING
  const nbPoints = useMemo(
    () => Array.from({ length: count }, (_, i) => new THREE.Vector3(...neighborhoodOrigin(i, count))),
    [count],
  )

  useEffect(
    () => () => {
      const camera = get().camera as THREE.OrthographicCamera
      camera.far = FAR
      camera.updateProjectionMatrix()
    },
    [get],
  )

  const look = useRef(new THREE.Vector3())
  useFrame((state, dt) => {
    const camera = state.camera as THREE.OrthographicCamera
    camera.far = geo.startSpan * 4
    t.current = Math.min(1, t.current + dt / MOTION.introSeconds)
    const k = ease(phase(t.current, 0.35, 1))
    const span = geo.startSpan * (endSpan / geo.startSpan) ** k // even zoom speed on a log scale
    look.current.copy(geo.centre).lerp(new THREE.Vector3(), ease(phase(t.current, 0.1, 0.45)))
    camera.zoom = state.size.width / (span * FIT)
    camera.position.copy(look.current).addScaledVector(ISO, (geo.startSpan * 1.5) / ISO.length())
    camera.lookAt(look.current)
    camera.updateProjectionMatrix()

    const lift = ease(phase(t.current, 0.05, 0.4))
    tunis.current?.scale.set(1, 1, THREE.MathUtils.lerp(DEPTH.base, DEPTH.tunis, lift))
    tunisMat.current?.color.set(COLORS.line).lerp(new THREE.Color(COLORS.true), lift)
    if (markers.current) {
      // markers bridge the zoom until the neighborhoods themselves are big enough to read
      markers.current.visible = t.current > 0.45 && span > 3 * endSpan
      dots.current.forEach((d) => d?.scale.setScalar(span / endSpan))
    }
    const opacity = 1 - phase(t.current, 0.85, 1)
    fade.current.forEach((m) => (m.opacity = opacity))
    if (tunisMat.current) tunisMat.current.opacity = opacity

    if (t.current >= 1 && !done.current) {
      done.current = true
      onDone()
    }
  })

  return (
    <>
      <group rotation={[0, NORTH_UP, 0]}>
        <group position={[0, -DEPTH.tunis - 1, 0]} rotation={[-Math.PI / 2, 0, 0]} scale={[SCALE, SCALE, 1]}>
          {geo.others.map((g, i) => (
            <mesh key={i} geometry={g} scale={[1, 1, DEPTH.base]}>
              <meshStandardMaterial
                ref={(m) => {
                  if (m) fade.current[i] = m
                }}
                color={COLORS.dayGround}
                transparent
              />
            </mesh>
          ))}
          {geo.tunis && (
            <mesh ref={tunis} geometry={geo.tunis}>
              <meshStandardMaterial ref={tunisMat} color={COLORS.line} transparent />
            </mesh>
          )}
        </group>
      </group>
      <group ref={markers} visible={false}>
        <Line
          points={nbPoints.map((p) => [p.x, 1, p.z] as [number, number, number])}
          color={COLORS.navy}
          lineWidth={3}
        />
        {nbPoints.map((p, i) => (
          <mesh
            key={i}
            ref={(el) => {
              dots.current[i] = el
            }}
            position={[p.x, 1, p.z]}
          >
            <sphereGeometry args={[1.2, 16, 16]} />
            <meshBasicMaterial color={COLORS.navy} />
          </mesh>
        ))}
      </group>
    </>
  )
}
