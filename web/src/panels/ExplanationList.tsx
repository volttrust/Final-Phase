import { Eye, Lightbulb, ListChecks } from 'lucide-react'
import { Text } from '@astryxdesign/core/Text'
import { cn } from '@/lib/utils'
import { S } from '../strings.en'
import type { Explanation } from '../types'

// one tinted icon per part, so the eye finds "what to check" without reading the rest
const PARTS = [
  ['saw', Eye, 'bg-sky-50 text-sky-700'],
  ['why', Lightbulb, 'bg-violet-50 text-violet-700'],
  ['check', ListChecks, 'bg-emerald-50 text-emerald-700'],
] as const

/** What we saw, why we think so, what to check, then the notes: the same wording in the drawer and the console. */
export function ExplanationList({ ex, className }: { ex: Explanation; className?: string }) {
  return (
    <div className={className}>
      <dl className="flex flex-col gap-4">
        {PARTS.map(([k, Icon, tone]) => (
          <div key={k} className="grid grid-cols-[28px_minmax(0,1fr)] gap-x-3 gap-y-0.5">
            <span aria-hidden className={cn('row-span-2 grid size-7 place-items-center rounded-md', tone)}>
              <Icon className="size-4" />
            </span>
            <dt>
              <Text type="supporting" color="secondary" weight="semibold">
                {S.review[k]}
              </Text>
            </dt>
            <dd>
              <Text>{ex[k]}</Text>
            </dd>
          </div>
        ))}
      </dl>
      {ex.notes.length > 0 && (
        <div className="mt-3 pl-10">
          {ex.notes.map((n) => (
            <Text key={n} as="p" display="block" type="supporting" color="secondary">
              {S.review.noteMark} {n}
            </Text>
          ))}
        </div>
      )}
    </div>
  )
}
