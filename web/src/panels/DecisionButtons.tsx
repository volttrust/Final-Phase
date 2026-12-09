import { useState, type ReactNode } from 'react'
import { ArrowUpRight, Check, Undo2, X } from 'lucide-react'
import { Button } from '@astryxdesign/core/Button'
import { TextArea } from '@astryxdesign/core/TextArea'
import { cn } from '@/lib/utils'

// tinted icons tell the choices apart at a glance; the buttons keep one weight, so none is pushed on the operator
const ICONS: Record<string, ReactNode> = {
  approve: <Check className="size-4 text-emerald-600" />,
  override: <X className="size-4 text-rose-600" />,
  escalate: <ArrowUpRight className="size-4 text-sky-600" />,
  undo: <Undo2 className="size-4 text-slate-500" />,
}

/** A reason box and one button per choice. Nothing is preselected: the operator always makes the choice. */
export function DecisionButtons<C extends string>({
  choices,
  label,
  reasonRequired,
  reasonLabel,
  needReasonText,
  disabled,
  onDecide,
}: {
  choices: readonly C[]
  label: (c: C) => string
  reasonRequired: (c: C) => boolean
  reasonLabel: string
  needReasonText: string
  disabled: boolean
  onDecide: (choice: C, reason: string) => void
}) {
  const [reason, setReason] = useState('')
  const [needReason, setNeedReason] = useState(false)

  function choose(c: C) {
    if (reasonRequired(c) && !reason.trim()) {
      setNeedReason(true)
      return
    }
    setNeedReason(false)
    onDecide(c, reason.trim())
  }

  return (
    <div className="flex flex-col gap-2">
      <TextArea label={reasonLabel} value={reason} isDisabled={disabled} onChange={setReason} />
      {needReason && (
        <p role="alert" className="text-red-700">
          {needReasonText}
        </p>
      )}
      <div className={cn('grid gap-2', choices.length > 3 ? 'grid-cols-2' : 'grid-cols-3')}>
        {choices.map((c) => (
          <Button
            key={c}
            variant="secondary"
            width="100%"
            label={label(c)}
            icon={ICONS[c]}
            isDisabled={disabled}
            onClick={() => choose(c)}
          />
        ))}
      </div>
    </div>
  )
}
