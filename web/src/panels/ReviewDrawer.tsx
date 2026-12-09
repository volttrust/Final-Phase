import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { decisionFor, useTwin, type Choice } from '../store'
import { S } from '../strings.en'
import type { Alert, Neighborhood, Run } from '../types'
import { DecisionButtons } from './DecisionButtons'
import { EvidenceTable } from './EvidenceTable'
import { ExplanationList } from './ExplanationList'

const CHOICES: Choice[] = ['approve', 'override', 'escalate']

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
  nb: Neighborhood
  run: Run
  alert: Alert
  runId: string
}

export function ReviewDrawer({ open, onOpenChange, nb, run, alert, runId }: Props) {
  const decision = useTwin((s) => decisionFor(s, nb.id, runId))
  const decide = useTwin((s) => s.decide)
  const stageMode = useTwin((s) => s.stageMode)
  const ex = run.explanations[alert.alert_id]
  const evidence = run.evidence[alert.alert_id] ?? []

  function choose(choice: Choice, reason: string) {
    if (decision) return
    decide(nb.id, runId, { choice, reason, at: new Date().toLocaleTimeString() }, run.pattern?.key ?? null)
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        className={`w-[420px] overflow-y-auto sm:max-w-[420px] motion-reduce:animate-none! motion-reduce:transition-none! ${stageMode ? 'text-lg' : 'text-sm'}`}
      >
        <SheetHeader>
          <SheetTitle className="text-[length:inherit]">{ex?.headline ?? S.review.title}</SheetTitle>
          <SheetDescription className="text-[length:inherit]">
            {alert.asset} · {alert.t_start}
          </SheetDescription>
        </SheetHeader>
        {ex && <ExplanationList ex={ex} className="px-4" />}
        <EvidenceTable rows={evidence} className="px-4" />
        <div className="flex flex-col gap-2 px-4 pb-4">
          {/* attack runs are demo data: their decisions stay on this screen and never reach the real log */}
          <DecisionButtons
            choices={CHOICES}
            label={(c) => S.review[c]}
            reasonRequired={(c) => c === 'override'}
            reasonLabel={S.review.reason}
            needReasonText={S.review.needReason}
            disabled={decision !== null}
            onDecide={choose}
          />
          {decision && (
            <p role="status" className="rounded-md bg-confirmed/40 p-2">
              {S.review.decided(S.review[decision.choice], decision.at, S.review.operator)}
              {decision.reason && ` · ${decision.reason}`}
            </p>
          )}
          <p className="text-slate-600">{S.review.demoNote}</p>
        </div>
      </SheetContent>
    </Sheet>
  )
}
