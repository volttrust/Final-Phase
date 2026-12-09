import { Text } from '@astryxdesign/core/Text'
import { S } from '../strings.en'
import type { Explanation } from '../types'

/** What we saw, why we think so, what to check, then the notes: the same wording in the drawer and the console. */
export function ExplanationList({ ex, className }: { ex: Explanation; className?: string }) {
  return (
    <div className={className}>
      <dl className="flex flex-col gap-2">
        {(
          [
            ['saw', ex.saw],
            ['why', ex.why],
            ['check', ex.check],
          ] as const
        ).map(([k, v]) => (
          <div key={k}>
            <dt>
              <Text weight="semibold">{S.review[k]}</Text>
            </dt>
            <dd>
              <Text>{v}</Text>
            </dd>
          </div>
        ))}
      </dl>
      {ex.notes.map((n) => (
        <Text key={n} as="p" display="block" color="secondary">
          {S.review.noteMark} {n}
        </Text>
      ))}
    </div>
  )
}
