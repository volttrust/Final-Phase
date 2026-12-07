import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { Textarea } from '@/components/ui/textarea'
import { decisionFor, useTwin, type Choice } from '../store'
import { S } from '../strings.en'
import type { Alert, Neighborhood, Run } from '../types'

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
  const [reason, setReason] = useState('')
  const [needReason, setNeedReason] = useState(false)
  const ex = run.explanations[alert.alert_id]
  const evidence = run.evidence[alert.alert_id] ?? []

  function choose(choice: Choice) {
    if (decision) return
    if (choice === 'override' && !reason.trim()) {
      setNeedReason(true)
      return
    }
    setNeedReason(false)
    decide(
      nb.id,
      runId,
      { choice, reason: reason.trim(), at: new Date().toLocaleTimeString() },
      run.pattern?.key ?? null,
    )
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
        {ex && (
          <dl className="space-y-2 px-4">
            {(
              [
                ['saw', ex.saw],
                ['why', ex.why],
                ['check', ex.check],
              ] as const
            ).map(([k, v]) => (
              <div key={k}>
                <dt className="font-semibold">{S.review[k]}</dt>
                <dd>{v}</dd>
              </div>
            ))}
            {ex.notes.map((n) => (
              <p key={n} className="text-slate-600">
                {S.review.noteMark} {n}
              </p>
            ))}
          </dl>
        )}
        <div className="px-4">
          <p className="font-semibold">{S.review.evidence}</p>
          <table className="w-full text-left">
            <thead>
              <tr>
                <th>{S.review.rule}</th>
                <th>{S.review.measured}</th>
                <th>{S.review.allowed}</th>
              </tr>
            </thead>
            <tbody>
              {evidence.map((r) => (
                <tr key={r.rule}>
                  <td>{r.rule}</td>
                  <td>{r.measured}</td>
                  <td>{r.allowed}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="space-y-2 px-4 pb-4">
          <Textarea
            aria-label={S.review.reason}
            placeholder={S.review.reason}
            value={reason}
            disabled={decision !== null}
            onChange={(e) => setReason(e.target.value)}
          />
          {needReason && (
            <p role="alert" className="text-red-700">
              {S.review.needReason}
            </p>
          )}
          {/* nothing preselected: the operator always makes the choice */}
          <div className="grid grid-cols-3 gap-2">
            <Button variant="outline" disabled={decision !== null} onClick={() => choose('approve')}>
              {S.review.approve}
            </Button>
            <Button variant="outline" disabled={decision !== null} onClick={() => choose('override')}>
              {S.review.override}
            </Button>
            <Button variant="outline" disabled={decision !== null} onClick={() => choose('escalate')}>
              {S.review.escalate}
            </Button>
          </div>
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
