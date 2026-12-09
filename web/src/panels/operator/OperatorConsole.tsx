import { useEffect, useState } from 'react'
import { motion } from 'motion/react'
import { Inbox } from 'lucide-react'
import { Button } from '@astryxdesign/core/Button'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { ProgressBar } from '@astryxdesign/core/ProgressBar'
import { cn } from '@/lib/utils'
import { getOpsStatus, getQueue } from '../../api'
import { splitAtMoment } from '../../lib/ops'
import { useTwin } from '../../store'
import { DASHBOARD_URL, S } from '../../strings.en'
import { EASE } from '../../theme'
import type { Neighborhood, OpsQueue, OpsStatus } from '../../types'
import { IncidentView } from './IncidentView'
import { Queue } from './Queue'

const STATUS_POLL_MS = 3000

/** undefined until the first answer; null while the back end is not running (keeps asking, so starting it later works). */
function useOpsStatus(): OpsStatus | null | undefined {
  const [status, setStatus] = useState<OpsStatus | null | undefined>(undefined)
  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    const poll = async () => {
      const s = await getOpsStatus()
      if (stopped) return
      setStatus(s)
      if (!s || s.neighborhoods.some((n) => !n.ready && !n.error))
        timer = window.setTimeout(poll, STATUS_POLL_MS)
    }
    void poll()
    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [])
  return status
}

/** The operator screen: it covers the twin, which stays loaded underneath. */
export function OperatorConsole({ neighborhoods }: { neighborhoods: Neighborhood[] }) {
  const status = useOpsStatus()
  const nid = useTwin((s) => s.desk.nid)
  const stageMode = useTwin((s) => s.stageMode)
  const nb = neighborhoods.find((n) => n.id === nid) ?? neighborhoods[0]
  const desk = status?.neighborhoods.find((n) => n.id === nid)
  return (
    <motion.section
      aria-label={S.mode.operator}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0, transition: { duration: 0.175, ease: EASE.exit } }}
      transition={{ duration: 0.2, ease: EASE.entrance }}
      className={cn('absolute inset-x-0 bottom-0 top-14 z-10 bg-slate-50', stageMode ? 'text-lg' : 'text-sm')}
    >
      {status === null && <DeskDown />}
      {status && !desk && <DeskMessage text={S.ops.unknown(nid)} />}
      {desk?.error && <DeskMessage text={desk.error} alert />}
      {desk && !desk.ready && !desk.error && <DeskMessage text={S.ops.loading(desk.label)} busy />}
      {desk?.ready && <Desk nb={nb} />}
    </motion.section>
  )
}

function Desk({ nb }: { nb: Neighborhood }) {
  const incidentId = useTwin((s) => s.desk.incidentId)
  const openIncident = useTwin((s) => s.openIncident)
  const [loaded, setLoaded] = useState<{ nid: string; queue?: OpsQueue; error?: string } | null>(null)
  useEffect(() => {
    let stale = false
    getQueue(nb.id).then(
      (queue) => {
        if (!stale) setLoaded({ nid: nb.id, queue })
      },
      (e: unknown) => {
        if (!stale) setLoaded({ nid: nb.id, error: e instanceof Error ? e.message : String(e) })
      },
    )
    return () => {
      stale = true
    }
  }, [nb.id])
  const here = loaded?.nid === nb.id ? loaded : null
  const rows = here?.queue?.incidents
  // like the dashboard, the console opens on an incident: the first open at the twin's moment, else the newest
  const first = rows ? (splitAtMoment(rows, nb.moment).open[0] ?? rows[0])?.id : undefined
  useEffect(() => {
    if (!incidentId && first) openIncident(first)
  }, [incidentId, first, openIncident])

  return (
    <div className="grid h-full grid-cols-[minmax(320px,400px)_minmax(0,1fr)]">
      <Queue
        nb={nb}
        queue={here?.queue ?? null}
        error={here?.error ?? null}
        selected={incidentId}
        onSelect={openIncident}
      />
      {/* @container: the incident lays out by the room it has, not by the window */}
      <div className="@container min-h-0 overflow-y-auto">
        {incidentId ? (
          <IncidentView nid={nb.id} incidentId={incidentId} />
        ) : (
          <DeskMessage text={rows?.length === 0 ? S.ops.empty : S.ops.pick} />
        )}
      </div>
    </div>
  )
}

function DeskDown() {
  return (
    <div className="grid h-full place-items-center p-8">
      <EmptyState
        icon={<Inbox className="size-8" />}
        title={S.ops.downTitle}
        description={S.ops.downBody}
        actions={<Button variant="secondary" href={DASHBOARD_URL} label={S.openDashboard} />}
      />
    </div>
  )
}

function DeskMessage({
  text,
  busy = false,
  alert = false,
}: {
  text: string
  busy?: boolean
  alert?: boolean
}) {
  return (
    <div className="grid h-full place-items-center p-8">
      <div role={alert ? 'alert' : undefined} className="flex w-full max-w-sm flex-col gap-3">
        <EmptyState title={text} isCompact />
        {busy && <ProgressBar isIndeterminate isLabelHidden label={S.ops.busy} />}
      </div>
    </div>
  )
}
