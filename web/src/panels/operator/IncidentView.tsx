import { useEffect, useRef, useState } from 'react'
import { MapPin } from 'lucide-react'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { Heading } from '@astryxdesign/core/Heading'
import { ProgressBar } from '@astryxdesign/core/ProgressBar'
import { Text } from '@astryxdesign/core/Text'
import { ToggleButton, ToggleButtonGroup } from '@astryxdesign/core/ToggleButton'
import { cn } from '@/lib/utils'
import { getIncident } from '../../api'
import { alertLabels, withoutConfidence } from '../../lib/ops'
import { useTwin } from '../../store'
import { S } from '../../strings.en'
import type { IncidentDetail, IncidentFocus } from '../../types'
import { EvidenceTable } from '../EvidenceTable'
import { ExplanationList } from '../ExplanationList'
import { Confidence } from './Confidence'
import { DecisionCard } from './DecisionCard'
import { VerdictTag } from './Queue'
import { SignalChart } from './SignalChart'

const METER = /^M\d+$/
// opening an incident routes and logs it: walking the queue with the arrow keys must not open every row it passes
const OPEN_DELAY_MS = 300

/**
 * One incident as the operator reads it: what happened on the left, who decides and the log on the right.
 * Not keyed by incident: the last one loaded stays on screen, dimmed, while the next loads, so walking the
 * queue with the arrow keys never flashes an empty page.
 */
export function IncidentView({ nid, incidentId }: { nid: string; incidentId: string }) {
  const [picked, setPicked] = useState<{ incident: string; alert: string } | null>(null)
  const alert = picked?.incident === incidentId ? picked.alert : null
  const [version, setVersion] = useState(0)
  const key = `${nid}/${incidentId}/${alert ?? ''}#${version}`
  const [loaded, setLoaded] = useState<{ key: string; detail?: IncidentDetail; error?: string } | null>(null)
  const shown = useRef<string | null>(null)

  useEffect(() => {
    let stale = false
    const show = (next: { key: string; detail?: IncidentDetail; error?: string }) => {
      if (stale) return
      shown.current = next.key
      setLoaded(next)
    }
    // the first incident, a decision's reload and another alert of the same incident open at once
    const moving = shown.current !== null && !shown.current.startsWith(`${nid}/${incidentId}/`)
    const timer = window.setTimeout(
      () =>
        getIncident(nid, incidentId, alert).then(
          (detail) => show({ key, detail }),
          (e: unknown) => show({ key, error: e instanceof Error ? e.message : String(e) }),
        ),
      moving ? OPEN_DELAY_MS : 0,
    )
    return () => {
      stale = true
      window.clearTimeout(timer)
    }
  }, [key, nid, incidentId, alert])

  if (loaded?.key === key && loaded.error) {
    return (
      <p role="alert" className="p-6 text-red-700">
        {loaded.error}
      </p>
    )
  }
  const detail = loaded?.detail
  if (!detail) {
    return (
      <div className="p-6">
        <ProgressBar isIndeterminate label={S.ops.loadingIncident} />
      </div>
    )
  }
  const f = detail.focus
  return (
    <article
      className={cn(
        'mx-auto grid max-w-[1180px] gap-6 p-6 transition-opacity duration-[175ms] @3xl:grid-cols-[minmax(0,1fr)_380px]',
        loaded?.key !== key && 'opacity-60',
      )}
    >
      <div className="flex min-w-0 flex-col gap-5">
        <IncidentHeader
          nid={nid}
          detail={detail}
          onAlert={(id) => setPicked({ incident: detail.id, alert: id })}
        />
        {f.uncertain && (
          <Banner
            status="warning"
            title={S.ops.uncertainTitle}
            description={S.ops.uncertainBody(f.verdicts.map((v) => S.verdicts[v]).join(', '))}
            collapsible={false}
          />
        )}
        <Card padding={4}>
          <ExplanationList ex={f.explanation} />
        </Card>
        <SignalChart signal={f.signal} />
        <Card padding={4}>
          <EvidenceTable rows={f.evidence} />
        </Card>
        {(f.shap || f.suspects) && (
          <div className={cn('grid gap-5', f.shap && f.suspects && '@2xl:grid-cols-2')}>
            {f.shap && <ShapBars items={f.shap} />}
            {f.suspects && <Suspects nid={nid} items={f.suspects} />}
          </div>
        )}
      </div>
      {/* keyed: a new incident starts with no "Logged" banner from the previous one */}
      <DecisionCard
        key={detail.id}
        nid={nid}
        detail={detail}
        stale={loaded?.key !== key}
        onDecided={() => setVersion((v) => v + 1)}
      />
    </article>
  )
}

function IncidentHeader({
  nid,
  detail,
  onAlert,
}: {
  nid: string
  detail: IncidentDetail
  onAlert: (id: string) => void
}) {
  const locate = useTwin((s) => s.locate)
  const f = detail.focus
  const meters = [...new Set(detail.alerts.map((a) => a.asset).filter((a) => METER.test(a)))]
  const labels = alertLabels(detail.alerts)
  return (
    <header className="flex flex-col gap-3">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <VerdictTag verdicts={f.verdicts} uncertain={f.uncertain} />
          <Confidence value={f.confidence} band={f.band} />
        </div>
        <Heading level={2}>{withoutConfidence(f.explanation.headline)}</Heading>
        <Text type="supporting" color="secondary" hasTabularNumbers>
          {S.ops.meta(f.id, f.tStart, f.tEnd, f.detectedAt)}
        </Text>
      </div>
      <div className="flex flex-wrap items-center gap-2 empty:hidden">
        {meters.length > 0 && (
          <Button
            size="sm"
            variant="secondary"
            icon={<MapPin className="size-4" />}
            label={S.ops.locate}
            onClick={() => locate(nid, meters)}
          />
        )}
      </div>
      {detail.nAlerts > 1 && (
        <div className="flex flex-col gap-1.5">
          <Text color="secondary">{S.ops.incidentOf(detail.id, detail.nAlerts, detail.feeder ?? '')}</Text>
          <ToggleButtonGroup
            label={S.ops.pickAlert}
            type="single"
            size="sm"
            value={f.id}
            onChange={(v) => {
              if (typeof v === 'string') onAlert(v)
            }}
          >
            {detail.alerts.map((a) => (
              <ToggleButton key={a.id} value={a.id} label={labels[a.id]} tooltip={a.id} />
            ))}
          </ToggleButtonGroup>
        </div>
      )}
    </header>
  )
}

function ShapBars({ items }: { items: NonNullable<IncidentFocus['shap']> }) {
  const max = Math.max(...items.map((x) => Math.abs(x.value ?? 0)), 1e-9)
  const sorted = [...items].sort((a, b) => (b.value ?? 0) - (a.value ?? 0))
  return (
    <Card padding={4}>
      <Text weight="semibold" display="block">
        {S.ops.shap}
      </Text>
      <ul className="mt-2 flex flex-col gap-1.5">
        {sorted.map((x) => (
          <li key={x.signal} className="grid grid-cols-[minmax(0,1fr)_96px] items-center gap-2">
            <Text maxLines={1}>
              {x.signal}
              <span className="sr-only"> {x.value?.toFixed(3)}</span>
            </Text>
            <span aria-hidden className="h-2 rounded-full bg-slate-100">
              <span
                className={cn(
                  'block h-full rounded-full',
                  (x.value ?? 0) > 0 ? 'bg-red-400' : 'bg-slate-400',
                )}
                style={{ width: `${(100 * Math.abs(x.value ?? 0)) / max}%` }}
              />
            </span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

/** The homes to check, in order; each one finds its home in the twin. */
function Suspects({ nid, items }: { nid: string; items: NonNullable<IncidentFocus['suspects']> }) {
  const locate = useTwin((s) => s.locate)
  return (
    <Card padding={4}>
      <Text weight="semibold" display="block">
        {S.ops.suspects}
      </Text>
      {items.length ? (
        <ol className="mt-2 flex flex-wrap gap-2">
          {items.map((s, i) => (
            <li key={s.meter}>
              <Button
                size="sm"
                variant="secondary"
                icon={<MapPin className="size-4" />}
                label={S.ops.suspect(i + 1, s.meter, s.weak)}
                tooltip={S.ops.locateHome(s.meter)}
                onClick={() => locate(nid, [s.meter])}
              />
            </li>
          ))}
        </ol>
      ) : (
        <Text color="secondary">{S.ops.noSuspects}</Text>
      )}
    </Card>
  )
}
