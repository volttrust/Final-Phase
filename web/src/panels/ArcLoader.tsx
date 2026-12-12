import { Text } from '@astryxdesign/core/Text'
import { cn } from '@/lib/utils'

// three jagged paths between the terminals (x 0 → 100); they take turns, so the spark seems to jump
const ARCS = [
  'M0 10 L10 4 L22 15 L34 6 L47 16 L58 5 L70 14 L82 6 L92 13 L100 10',
  'M0 10 L9 15 L24 5 L36 13 L45 4 L59 15 L71 6 L79 14 L90 5 L100 10',
  'M0 10 L14 12 L26 3 L33 16 L50 6 L61 13 L67 4 L82 15 L93 7 L100 10',
]

/** The app's loading indicator: an arc flickering between two terminals, with its label above (or below, large). */
export function ArcLoader({
  label,
  isLabelHidden = false,
  size = 'inline',
}: {
  label: string
  isLabelHidden?: boolean
  size?: 'inline' | 'large'
}) {
  const large = size === 'large'
  const text = isLabelHidden ? null : <Text color={large ? undefined : 'secondary'}>{label}</Text>
  return (
    <div
      role="progressbar"
      aria-label={label}
      className={cn('flex flex-col gap-1.5', large && 'items-center gap-3')}
    >
      {!large && text}
      <div aria-hidden className={cn('flex items-center', large ? 'h-14 w-56' : 'h-4 w-full')}>
        <span
          className={cn('shrink-0 bg-slate-400', large ? 'h-5 w-2.5 rounded-sm' : 'size-2 rounded-full')}
        />
        <svg
          viewBox="0 0 100 20"
          preserveAspectRatio="none"
          className="h-full min-w-0 flex-1 overflow-visible drop-shadow-[0_0_3px_rgb(255_201_107/0.9)]"
        >
          {ARCS.map((d) => (
            <path
              key={d}
              d={d}
              className="arc-path"
              fill="none"
              stroke="#c98a12"
              strokeWidth={large ? 2.2 : 1.8}
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
            />
          ))}
        </svg>
        <span
          className={cn('shrink-0 bg-slate-400', large ? 'h-5 w-2.5 rounded-sm' : 'size-2 rounded-full')}
        />
      </div>
      {large && text}
    </div>
  )
}
