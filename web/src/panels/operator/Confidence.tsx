import { cn } from '@/lib/utils'
import { pct, type Band } from '../../lib/format'
import { S } from '../../strings.en'

// one hue, stronger with the band: colour on this screen is kept for verdicts and warnings
const FILL: Record<Band, string> = { high: 'bg-navy', medium: 'bg-navy/60', low: 'bg-navy/30' }

/** How sure the system is: a short bar and the figure, with the band in words for screen readers. */
export function Confidence({ value, band, className }: { value: number; band: Band; className?: string }) {
  return (
    <span
      className={cn('inline-flex items-center gap-1.5', className)}
      title={S.ops.confidence(S.bands[band])}
    >
      <span aria-hidden className="h-1.5 w-10 overflow-hidden rounded-full bg-slate-200">
        <span
          className={cn('block h-full rounded-full', FILL[band])}
          style={{ width: `${Math.round(value * 100)}%` }}
        />
      </span>
      <span className="text-xs font-medium text-slate-600 tabular-nums">
        <span className="sr-only">{S.ops.confidence(S.bands[band])} </span>
        {pct(value)}
      </span>
    </span>
  )
}
