import { Table } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import { S } from '../strings.en'
import type { EvidenceRow } from '../types'

// a type alias, not the EvidenceRow interface: Table's rows must be assignable to Record<string, unknown>
type EvidenceData = { rule: string; measured: string; allowed: string }

const COLUMNS: TableColumn<EvidenceData>[] = [
  { key: 'rule', header: S.review.rule },
  // every row is a check that fired: the measured value is over what is allowed
  {
    key: 'measured',
    header: S.review.measured,
    renderCell: (r) => <span className="font-semibold text-rose-700 tabular-nums">{r.measured}</span>,
  },
  {
    key: 'allowed',
    header: S.review.allowed,
    renderCell: (r) => <span className="text-slate-500 tabular-nums">{r.allowed}</span>,
  },
]

/** The checks that fired: what was measured against what is allowed. */
export function EvidenceTable({ rows, className }: { rows: EvidenceRow[]; className?: string }) {
  const data: EvidenceData[] = rows.map((r) => ({ rule: r.rule, measured: r.measured, allowed: r.allowed }))
  return (
    <div className={className}>
      <Text weight="semibold" display="block">
        {S.review.evidence}
      </Text>
      <Table data={data} columns={COLUMNS} idKey="rule" density="compact" />
    </div>
  )
}
