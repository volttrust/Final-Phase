import { useMemo } from 'react'
import * as THREE from 'three'
import { useGLTF } from '@react-three/drei'

const FORMA = `${import.meta.env.BASE_URL}models/forma/`
export const formaUrl = (name: string) => `${FORMA}${name}.glb`

export interface Part {
  geometry: THREE.BufferGeometry
  material: THREE.Material
}

function firstMesh(scene: THREE.Object3D): THREE.Mesh | null {
  let mesh: THREE.Mesh | null = null
  scene.traverse((o) => {
    if (!mesh && (o as THREE.Mesh).isMesh) mesh = o as THREE.Mesh
  })
  return mesh
}

/** One geometry and one material per model. Each neighborhood fades its own materials, so each gets its own copies. */
export function useParts(urls: string[]): (Part | null)[] {
  const gltfs = useGLTF(urls)
  return useMemo(
    () =>
      gltfs.map((g) => {
        const m = firstMesh(g.scene)
        return m ? { geometry: m.geometry, material: (m.material as THREE.Material).clone() } : null
      }),
    [gltfs],
  )
}

export function useFormaPart(name: string): Part {
  const [part] = useParts([formaUrl(name)])
  if (!part) throw new Error(`model ${name} has no mesh`)
  return part
}
