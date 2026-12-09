import { useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { ShieldCheck, ShieldX } from 'lucide-react'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Card } from '@astryxdesign/core/Card'
import { ProgressBar } from '@astryxdesign/core/ProgressBar'
import { Table } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import { decideIncident } from '../../api'
import { band, pct } from '../../lib/format'
import { riseItem } from '../../lib/reveal'
import { useArrive } from '../../lib/useArrive'
import { S } from '../../strings.en'
import type {
  DecisionResult,
  IncidentDetail,
  Learning,
  LogHistory,
  OpsChoice,
  RuleConfidence,
} from '../../types'
import { DecisionButtons } from '../DecisionButtons'
import { Confidence } from './Confidence'

/** Who decides and why, what operators taught the rules so far, the decision itself, and the log. */
export function DecisionCard({
  nid,
  detail,
  stale,
  onDecided,
}: {
  nid: string
  detail: IncidentDetail
  /** another incident is loading: this one is still shown, dimmed, but takes no decision */
  stale: boolean
  onDecided: () => void
}) {
  const [result, setResult] = useState<DecisionResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const choices: OpsChoice[] = detail.canUndo
    ? ['approve', 'override', 'escalate', 'undo']
    : ['approve', 'override', 'escalate']

  async function decide(choice: OpsChoice, reason: string) {
    setError(null)
    setSending(true)
    try {
      setResult(await decideIncident(nid, detail.id, choice, reason))
      onDecided() // reload the incident: rule confidence and the log have moved
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSending(false)
    }
  }

  return (
    <Card padding={4} className="self-start @3xl:sticky @3xl:top-6">
      <aside aria-label={S.ops.decide} className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <Text type="supporting" color="secondary">
            {S.result.whoDecides}
          </Text>
          <span className="flex items-center gap-1.5">
            <Badge variant="info" label={detail.routing.tier} />
            <Text weight="medium">{detail.routing.tierText}</Text>
          </span>
          <Text color="secondary">{detail.routing.reason}</Text>
        </div>
        {detail.ruleConfidence.length > 0 && <RuleConfidenceList items={detail.ruleConfidence} />}
        {detail.ownerMessage && (
          <Banner
            status="info"
            title={S.ops.ownerSent}
            description={detail.ownerMessage}
            collapsible={false}
          />
        )}
        <DecisionButtons
          choices={choices}
          label={(c) => S.ops.choice[c]}
          reasonRequired={(c) => c === 'override' || c === 'undo'}
          reasonLabel={S.ops.reason}
          needReasonText={S.ops.needReason}
          disabled={sending || stale}
          onDecide={decide}
        />
        {error && (
          <p role="alert" className="text-red-700">
            {error}
          </p>
        )}
        <AnimatePresence>
          {result && <Logged key={result.history.rows.length} result={result} />}
        </AnimatePresence>
        <History history={detail.history} />
      </aside>
    </Card>
  )
}

function RuleConfidenceList({ items }: { items: RuleConfidence[] }) {
  return (
    <div className="flex flex-col gap-2">
      <Text type="supporting" color="secondary">
        {S.ops.ruleConfidence}
      </Text>
      {items.map((x) => {
        const rule = `${x.rule} (${x.cell})`
        const decided = x.approved + x.overridden > 0
        const now = decided ? x.confidence : x.table
        return (
          <div key={rule} className="flex flex-col gap-1">
            <span className="flex items-center justify-between gap-3">
              <code className="min-w-0 truncate text-[13px] text-slate-700" translate="no">
                {rule}
              </code>
              <Confidence value={now} band={band(now)} />
            </span>
            <Text type="supporting" color="secondary">
              {decided ? S.ops.confLine(pct(x.table), x.approved, x.overridden) : S.ops.confNone}
            </Text>
            {x.nextGoesToPerson && (
              <div>
                <Badge variant="warning" label={S.ops.nextGoesToPerson} />
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

function Logged({ result }: { result: DecisionResult }) {
  const choice = result.logged in S.ops.choice ? S.ops.choice[result.logged as OpsChoice] : result.logged
  const refused = result.logged === 'undo_refused'
  return (
    <motion.div variants={riseItem} initial="hidden" animate="show" role="status">
      <Banner
        status={refused ? 'warning' : 'success'}
        title={refused ? S.ops.undoRefused(result.undoWindowMinutes) : S.ops.logged(choice, S.ops.operator)}
        collapsible={false}
      >
        <div className="flex flex-col gap-3">
          {result.learning.map((x) => (
            <LearningBar key={`${x.rule}|${x.cell}`} x={x} />
          ))}
        </div>
      </Banner>
    </motion.div>
  )
}

/** B2 made visible: the rule's confidence moves from where it was to where this decision put it. */
function LearningBar({ x }: { x: Learning }) {
  const shown = useArrive(x.new * 100, x.old * 100)
  const rule = `${x.rule} (${x.cell})`
  return (
    <div className="flex flex-col gap-1">
      <Text>{S.ops.moved(rule, pct(x.old), pct(x.new), x.approved, x.overridden)}</Text>
      <ProgressBar label={rule} isLabelHidden value={shown} />
      {x.nextGoesToPerson && <Badge variant="warning" label={S.ops.nextGoesToPerson} />}
    </div>
  )
}

type HistoryData = { n: number; at: string; actor: string; action: string; reason: string }

const HISTORY_COLUMNS: TableColumn<HistoryData>[] = [
  { key: 'at', header: S.ops.hTime },
  { key: 'actor', header: S.ops.hActor },
  { key: 'action', header: S.ops.hAction },
  { key: 'reason', header: S.ops.hReason },
]

function History({ history }: { history: LogHistory }) {
  const data: HistoryData[] = history.rows.map((r, n) => ({ n, ...r }))
  return (
    <details className="rounded-lg ring-1 ring-slate-200">
      <summary className="flex cursor-pointer items-center justify-between gap-2 p-3">
        <Text weight="semibold">{S.ops.history(history.rows.length)}</Text>
        {/* the trust signal stays visible without opening the log */}
        <Badge
          variant={history.logOk ? 'success' : 'error'}
          icon={history.logOk ? <ShieldCheck className="size-3" /> : <ShieldX className="size-3" />}
          label={history.logOk ? S.ops.logOk : S.ops.logBad}
        />
      </summary>
      <div className="flex flex-col gap-2 border-t border-slate-200 p-3">
        <Table data={data} columns={HISTORY_COLUMNS} idKey="n" density="compact" />
        <Text type="supporting" color="secondary" display="block">
          {S.ops.versions}: {history.versions}
        </Text>
        <Text type="supporting" color="secondary" display="block">
          {S.ops.window}: {S.ops.windowText(history.window.meters, history.window.start, history.window.end)}
        </Text>
        <Text type="supporting" color="secondary" display="block">
          {S.ops.snapshot}: {history.snapshot.file} · SHA-256 {history.snapshot.sha256.slice(0, 16)}…
        </Text>
      </div>
    </details>
  )
}
