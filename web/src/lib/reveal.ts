import type { Variants } from 'motion/react'
import { EASE, MOTION, REDUCED_MOTION } from '../theme'

// full transform strings, not Motion's x/y shorthands: these run on the compositor while the camera glides
const rise = REDUCED_MOTION ? 0 : 8

/** A parent that reveals its children one after another. */
export const staggerList: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: MOTION.staggerSeconds } },
}

/** Each revealed child fades in while rising a few pixels. Reduced motion: opacity only, within Astryx's 200 ms cap. */
export const riseItem: Variants = {
  hidden: { opacity: 0, transform: `translateY(${rise}px)` },
  show: {
    opacity: 1,
    transform: 'translateY(0px)',
    transition: { duration: REDUCED_MOTION ? 0.2 : MOTION.panelSeconds, ease: EASE.entrance },
  },
}
