import { useMemo, useState, type KeyboardEvent, type ReactNode } from 'react'
import { TriangleAlert } from 'lucide-react'
import { Badge } from '@astryxdesign/core/Badge'
import { Heading } from '@astryxdesign/core/Heading'
import { ProgressBar } from '@astryxdesign/core/ProgressBar'
import { Switch } from '@astryxdesign/core/Switch'
import { Text } from '@astryxdesign/core/Text'
import { ToggleButton, ToggleButtonGroup } from '@astryxdesign/core/ToggleButton'
import { cn } from '@/lib/utils'
import type { Band } from '../../lib/format'
import {
  ALL_BANDS,
  ALL_VERDICTS,
  NO_FILTER,
  VERDICT_TONE,
  filterQueue,
  incidentWhere,
  queueTime,
  splitAtMoment,
  withoutConfidence,
  type QueueFilter,
} from '../../lib/ops'
import { S } from '../../strings.en'
import type { IncidentRow, Neighborhood, OpsQueue, Verdict } from '../../types'
import { Confidence } from './Confidence'

const rowId = (id: string) => `incident-${id}`

/** The incident queue: filters on top, incidents open at the twin's moment first, then every incident newest first. */
export function Queue({
  nb,
  queue,
  error,
  selected,
  onSelect,
}: {
  nb: Neighborhood
  queue: OpsQueue | null
  error: string | null
  selected: string | null
  onSelect: (id: string) => void
}) {
  const [filter, setFilter] = useState<QueueFilter>(NO_FILTER)
  const rows = useMemo(() => (queue ? filterQueue(queue.incidents, filter) : []), [queue, filter])
  const { open, rest } = useMemo(() => splitAtMoment(rows, nb.moment), [rows, nb.moment])
  const alerts = rows.reduce((n, r) => n + r.nAlerts, 0)

  // arrow keys walk the list, with no animation: it is the most repeated action on this screen
  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
    e.preventDefault()
    const order = [...open, ...rest]
    const i = order.findIndex((r) => r.id === selected)
    const next = order[Math.min(order.length - 1, Math.max(0, i + (e.key === 'ArrowDown' ? 1 : -1)))]
    if (!next) return
    onSelect(next.id)
    document.getElementById(rowId(next.id))?.focus()
  }

  const rowsOf = (list: IncidentRow[]) =>
    list.map((r) => <Row key={r.id} row={r} selected={r.id === selected} onSelect={onSelect} />)

  return (
    <aside aria-label={S.ops.queue} className="flex min-h-0 flex-col border-r border-slate-200 bg-white">
      <div className="flex flex-col gap-3 border-b border-slate-200 p-4">
        <div className="flex items-baseline justify-between gap-2">
          <Heading level={2}>{S.ops.queue}</Heading>
          {queue && (
            <Text color="secondary" hasTabularNumbers>
              {S.ops.count(rows.length, alerts)}
            </Text>
          )}
        </div>
        <ToggleButtonGroup
          label={S.ops.filterVerdict}
          type="multiple"
          size="sm"
          value={filter.verdicts}
          onChange={(v) => {
            if (Array.isArray(v)) setFilter({ ...filter, verdicts: v as Verdict[] })
          }}
        >
          {ALL_VERDICTS.map((v) => (
            <ToggleButton
              key={v}
              value={v}
              label={S.verdicts[v]}
              icon={<Dot className={VERDICT_TONE[v].fill} />}
            />
          ))}
        </ToggleButtonGroup>
        <div className="flex flex-wrap items-center gap-2">
          <ToggleButtonGroup
            label={S.ops.filterBand}
            type="multiple"
            size="sm"
            value={filter.bands}
            onChange={(v) => {
              if (Array.isArray(v)) setFilter({ ...filter, bands: v as Band[] })
            }}
          >
            {ALL_BANDS.map((b) => (
              <ToggleButton key={b} value={b} label={S.bands[b]} />
            ))}
          </ToggleButtonGroup>
          <span className="ml-auto">
            <Switch
              size="sm"
              label={S.ops.uncertainOnly}
              value={filter.uncertainOnly}
              onChange={(on) => setFilter({ ...filter, uncertainOnly: on })}
            />
          </span>
        </div>
      </div>
      <div onKeyDown={onKeyDown} className="min-h-0 flex-1 overflow-y-auto p-2">
        {error && (
          <p role="alert" className="p-3 text-red-700">
            {error}
          </p>
        )}
        {!queue && !error && (
          <div className="p-3">
            <ProgressBar isIndeterminate label={S.ops.loadingQueue} />
          </div>
        )}
        {open.length > 0 && <Section title={S.ops.openNow}>{rowsOf(open)}</Section>}
        {rest.length > 0 && <Section title={S.ops.allIncidents}>{rowsOf(rest)}</Section>}
        {queue && rows.length === 0 && (
          <Text as="p" display="block" color="secondary">
            {S.ops.noMatch}
          </Text>
        )}
      </div>
    </aside>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mb-2">
      <div className="px-2.5 pt-2 pb-1">
        <Text type="supporting" color="secondary">
          {title}
        </Text>
      </div>
      <ul className="flex flex-col gap-0.5">{children}</ul>
    </section>
  )
}

function Row({
  row,
  selected,
  onSelect,
}: {
  row: IncidentRow
  selected: boolean
  onSelect: (id: string) => void
}) {
  return (
    <li>
      <button
        id={rowId(row.id)}
        type="button"
        aria-pressed={selected}
        onClick={() => onSelect(row.id)}
        className={cn(
          'grid w-full grid-cols-[4px_1fr] gap-3 rounded-lg p-2.5 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
          selected ? 'bg-slate-100 ring-1 ring-navy/30' : 'hover:bg-slate-50',
        )}
      >
        <span aria-hidden className={cn('rounded-full', VERDICT_TONE[row.verdict].fill)} />
        <span className="flex min-w-0 flex-col gap-1.5">
          <span className="flex items-center justify-between gap-3 text-xs text-slate-500">
            <span className="min-w-0 truncate tabular-nums">
              {queueTime(row.tStart)} · {incidentWhere(row)}
            </span>
            <Confidence value={row.confidence} band={row.band} />
          </span>
          <Text weight="medium" maxLines={2}>
            {withoutConfidence(row.headline)}
          </Text>
          <span className="flex flex-wrap items-center gap-2">
            <VerdictTag verdicts={row.verdicts} uncertain={row.uncertain} />
            {row.nAlerts > 1 && <span className="text-xs text-slate-500">{S.ops.more(row.nAlerts - 1)}</span>}
          </span>
        </span>
      </button>
    </li>
  )
}

/** The verdict, or every plausible one marked uncertain. The incident header uses it too. */
export function VerdictTag({ verdicts, uncertain }: { verdicts: Verdict[]; uncertain: boolean }) {
  const text = verdicts.map((v) => S.verdicts[v]).join(' / ')
  return uncertain ? (
    <Badge
      variant="warning"
      icon={<TriangleAlert className="size-3" />}
      label={`${S.ops.uncertain}: ${text}`}
    />
  ) : (
    <Badge variant={VERDICT_TONE[verdicts[0]].badge} label={text} />
  )
}

function Dot({ className }: { className: string }) {
  return <span aria-hidden className={cn('inline-block size-2 rounded-full', className)} />
}
