import { useEffect } from 'react'
import { useThree } from '@react-three/fiber'
import { useTwin } from '../store'

/**
 * While the globe covers the twin (no frames drawn), compile every shader and upload geometry and
 * textures, so the first frame after the hand-off does not stall for most of a second.
 */
export function Precompile() {
  const gl = useThree((s) => s.gl)
  const scene = useThree((s) => s.scene)
  const camera = useThree((s) => s.camera)
  const intro = useTwin((s) => s.intro)
  useEffect(() => {
    if (intro !== 'playing') return
    // keep at it while the globe shows: models, the city and the street map arrive at different times,
    // and compiling or drawing what is already prepared is cheap
    const warm = () =>
      gl.compileAsync(scene, camera).then(() => {
        gl.shadowMap.needsUpdate = true // the shadow pass has shaders of its own
        gl.render(scene, camera)
      })
    const id = window.setInterval(warm, 1500)
    return () => window.clearInterval(id)
  }, [gl, scene, camera, intro])
  return null
}
