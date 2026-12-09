import { useMemo } from 'react'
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
import { Card } from '@astryxdesign/core/Card'
import { Text } from '@astryxdesign/core/Text'
import { signalRows } from '../../lib/ops'
import { S } from '../../strings.en'
import { COLORS } from '../../theme'
import type { SignalData } from '../../types'

const TICK = { fontSize: 13 }
// the alert's own asset first (navy), then its neighbours or the substation
const LINE_COLORS = [COLORS.navy, '#8a9bb0', COLORS.trueDark, COLORS.reportedDark]
const when = (t: string) => t.slice(5, 16).replace('T', ' ')

/** The raw signal around the alert, its span shaded, as the dashboard draws it. */
export function SignalChart({ signal }: { signal: SignalData }) {
  const rows = useMemo(() => signalRows(signal), [signal])
  const names = Object.keys(signal.series)
  return (
    <Card padding={4}>
      <figure>
        <figcaption className="mb-2">
          <Text weight="semibold">{S.ops.chart}</Text>
        </figcaption>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="t" tickFormatter={when} minTickGap={48} tick={TICK} />
              <YAxis
                domain={['auto', 'auto']}
                tick={TICK}
                width={60}
                label={{ value: signal.unit, angle: -90, position: 'insideLeft', style: { fontSize: 12 } }}
              />
              <Tooltip labelFormatter={(l) => String(l).replace('T', ' ')} />
              <Legend wrapperStyle={{ fontSize: 13 }} />
              <ReferenceArea
                x1={signal.span[0]}
                x2={signal.span[1]}
                fill={COLORS.flagged}
                fillOpacity={0.18}
              />
              {names.map((n, i) => (
                <Line
                  key={n}
                  dataKey={n}
                  name={n}
                  stroke={LINE_COLORS[i % LINE_COLORS.length]}
                  strokeWidth={i === 0 ? 2 : 1.5}
                  dot={false}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </figure>
    </Card>
  )
}
