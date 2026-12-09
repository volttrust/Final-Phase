import { useMemo } from 'react'
import { motion } from 'motion/react'
import { ArrowLeft, Sun } from 'lucide-react'
import { Badge } from '@astryxdesign/core/Badge'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { ProgressBar } from '@astryxdesign/core/ProgressBar'
import { Heading } from '@astryxdesign/core/Heading'
import { Text } from '@astryxdesign/core/Text'
import { Typeahead } from '@astryxdesign/core/Typeahead'
import type { SearchableItem, SearchSource } from '@astryxdesign/core/Typeahead'
import { solarPercent } from '../lib/format'
import { useArrive } from '../lib/useArrive'
import { homesOnPhase } from '../scene/layout'
import { useTwin } from '../store'
import { S } from '../strings.en'
import type { Home, Neighborhood } from '../types'

/** Step 1: find a home, or read the pole or phase picked in the twin. */
export function SelectionCard({ nb }: { nb: Neighborhood }) {
  const sel = useTwin((s) => s.selection[nb.id] ?? null)
  const select = useTwin((s) => s.select)
  const setMode = useTwin((s) => s.setMode)
  const homes = sel ? nb.homes.filter((h) => sel.ids.includes(h.meterId)) : []
  const one = sel?.kind === 'home' ? (homes[0] ?? null) : null

  // the option's name starts with the meter id: the e2e suite finds homes by /^M001/
  const items = useMemo<SearchableItem[]>(
    () =>
      nb.homes.map((h) => ({
        id: h.meterId,
        label: h.hasPv ? `${h.meterId} · ${S.selection.solarTag}` : h.meterId,
      })),
    [nb.homes],
  )
  const source = useMemo<SearchSource>(
    () => ({
      search: (query: string) => items.filter((i) => i.label.toLowerCase().includes(query.toLowerCase())),
      bootstrap: () => items,
    }),
    [items],
  )

  return (
    <>
      <Typeahead
        label={S.selection.search}
        isLabelHidden
        placeholder={S.selection.search}
        startIcon="search"
        searchSource={source}
        // never holds the pick: the field always reads Find a home, and the card below shows the home
        value={null}
        onChange={(item) => select(nb.id, item ? { kind: 'home', ids: [String(item.id)] } : null)}
        hasEntriesOnFocus
        debounceMs={0}
        maxMenuItems={8}
        emptySearchText={S.selection.noMatch}
      />
      {!sel && <Text color="secondary">{S.selection.none}</Text>}
      {sel?.kind === 'pole' && homes[0] && (
        <Text weight="medium">
          {S.selection.pole(homes[0].feeder, homes[0].pole)}: {homes.map((h) => h.meterId).join(', ')}
        </Text>
      )}
      {sel?.kind === 'phase' && homes[0] && (
        <Text weight="medium">
          {S.selection.phase(homes[0].feeder, homes[0].phase)}: {homes.map((h) => h.meterId).join(', ')}
        </Text>
      )}
      {sel?.kind === 'incident' && (
        <div className="flex flex-col items-start gap-2">
          <Text weight="medium">
            {S.selection.incident}: {sel.ids.join(', ')}
          </Text>
          <Button
            size="sm"
            variant="secondary"
            icon={<ArrowLeft className="size-4" />}
            label={S.selection.backToIncident}
            onClick={() => setMode('operator')}
          />
        </div>
      )}
      {one && (
        // keyed: the next home's card fades in instead of changing under the reader's eyes
        <motion.div
          key={one.meterId}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.175 }}
        >
          <HomeDetails
            home={one}
            onSelectPhase={() =>
              select(nb.id, {
                kind: 'phase',
                ids: homesOnPhase(nb.homes, one.feeder, one.phase).map((h) => h.meterId),
              })
            }
          />
        </motion.div>
      )}
    </>
  )
}

function HomeDetails({ home, onSelectPhase }: { home: Home; onSelectPhase: () => void }) {
  const stageMode = useTwin((s) => s.stageMode)
  const pct = solarPercent(home)
  const shown = useArrive(Math.min(pct ?? 0, 100))
  return (
    <Card variant="muted" padding={3}>
      <div className="flex flex-col gap-2">
        <div>
          <Heading level={3}>{home.meterId}</Heading>
          <Text display="block">{S.selection.where(home.feeder, home.pole, home.phase)}</Text>
          {!stageMode && (
            <Text display="block" color="secondary">
              {S.selection.meterModel}: {home.meterModel}
            </Text>
          )}
        </div>
        {home.hasPv && (
          <Card padding={2}>
            <div className="flex flex-col gap-1.5">
              <span className="flex items-center gap-1.5">
                <Sun aria-hidden className="size-4 text-amber-600" />
                {/* one element holds this exact text: the e2e suite finds it with getByText */}
                <Text weight="semibold">
                  {S.selection.solar} · {S.selection.panelSize(home.pvKwp)}
                </Text>
              </span>
              {!stageMode && (
                <Text display="block" color="secondary">
                  {home.pvSource === 'inverter_optin'
                    ? S.selection.sourceInverter
                    : S.selection.sourceEstimated}
                </Text>
              )}
              {home.pvTodayKwh !== null && pct !== null && (
                <ProgressBar
                  label={S.selection.today(home.pvTodayKwh, pct)}
                  value={shown}
                  variant="warning"
                />
              )}
              <Badge
                variant={home.panelStatus === 'ok' ? 'success' : 'error'}
                label={
                  home.panelStatus === 'ok'
                    ? S.selection.panelOk
                    : S.selection.panelAlert(home.panelStatus ?? '')
                }
              />
            </div>
          </Card>
        )}
        {home.testable === 'no_collected_readings' && <Text color="secondary">{S.selection.noReadings}</Text>}
        {home.testable === 'alert_already_running' && (
          <Text color="secondary">{S.selection.alertRunning}</Text>
        )}
        <div>
          <Button
            size="sm"
            variant="ghost"
            label={S.selection.selectPhase(home.feeder, home.phase)}
            onClick={onSelectPhase}
          />
        </div>
      </div>
    </Card>
  )
}
