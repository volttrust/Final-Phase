import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { attackSpan, chartRows, shortTime } from '../lib/format'
import { S } from '../strings.en'
import { COLORS } from '../theme'
import type { Run } from '../types'

const TICK = { fontSize: 14 }

export function VoltageChart({ run }: { run: Run }) {
  const rows = chartRows(run)
  const [x1, x2] = attackSpan(run)
  return (
    <figure>
      <figcaption className="uppercase tracking-wide text-slate-600">{S.result.chartTitle}</figcaption>
      <div className="h-52">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows} margin={{ top: 4, right: 4, bottom: 0, left: -8 }}>
            <CartesianGrid stroke="#e2e8f0" vertical={false} />
            <XAxis dataKey="t" tickFormatter={shortTime} minTickGap={40} tick={TICK} />
            <YAxis domain={['auto', 'auto']} tick={TICK} width={56} unit=" V" />
            <Tooltip labelFormatter={(l) => shortTime(String(l))} />
            <Legend wrapperStyle={{ fontSize: 14 }} />
            <ReferenceArea x1={x1} x2={x2} fill={COLORS.flagged} fillOpacity={0.18} />
            <Line
              dataKey="true"
              name={S.result.legendTrue}
              stroke={COLORS.trueDark}
              strokeWidth={2}
              dot={false}
              isAnimationActive={false}
            />
            <Line
              dataKey="reported"
              name={S.result.legendReported}
              stroke={COLORS.reportedDark}
              strokeWidth={1.5}
              dot={false}
              isAnimationActive={false}
            />
            {run.cleaned_series && (
              <Line
                dataKey="cleaned"
                name={S.result.legendCleaned}
                stroke={COLORS.navy}
                strokeDasharray="4 3"
                dot={false}
                isAnimationActive={false}
              />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  )
}
