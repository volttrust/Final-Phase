import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from '@/components/ui/command'
import { solarPercent } from '../lib/format'
import { homesOnPhase } from '../scene/layout'
import { useTwin } from '../store'
import { S } from '../strings.en'
import type { Home, Neighborhood } from '../types'

export function SelectionCard({ nb }: { nb: Neighborhood }) {
  const sel = useTwin((s) => s.selection[nb.id] ?? null)
  const select = useTwin((s) => s.select)
  const homes = sel ? nb.homes.filter((h) => sel.ids.includes(h.meterId)) : []
  const one = sel?.kind === 'home' ? (homes[0] ?? null) : null

  return (
    <Card>
      <CardHeader>
        <CardTitle>{S.selection.title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <Command className="rounded-md border" label={S.selection.search}>
          <CommandInput placeholder={S.selection.search} />
          <CommandList className="max-h-32">
            <CommandEmpty>{S.selection.noMatch}</CommandEmpty>
            {nb.homes.map((h) => (
              <CommandItem
                key={h.meterId}
                value={h.meterId}
                onSelect={() => select(nb.id, { kind: 'home', ids: [h.meterId] })}
              >
                {h.meterId}
                {h.hasPv ? ` · ${S.selection.solarTag}` : ''}
              </CommandItem>
            ))}
          </CommandList>
        </Command>
        {!sel && <p className="text-slate-500">{S.selection.none}</p>}
        {sel?.kind === 'pole' && homes[0] && (
          <p className="font-medium">
            {S.selection.pole(homes[0].feeder, homes[0].pole)}: {homes.map((h) => h.meterId).join(', ')}
          </p>
        )}
        {sel?.kind === 'phase' && homes[0] && (
          <p className="font-medium">
            {S.selection.phase(homes[0].feeder, homes[0].phase)}: {homes.map((h) => h.meterId).join(', ')}
          </p>
        )}
        {one && (
          <HomeDetails
            home={one}
            onSelectPhase={() =>
              select(nb.id, {
                kind: 'phase',
                ids: homesOnPhase(nb.homes, one.feeder, one.phase).map((h) => h.meterId),
              })
            }
          />
        )}
      </CardContent>
    </Card>
  )
}

function HomeDetails({ home, onSelectPhase }: { home: Home; onSelectPhase: () => void }) {
  const stageMode = useTwin((s) => s.stageMode)
  const pct = solarPercent(home)
  return (
    <div className="space-y-1">
      <p className="font-semibold">{home.meterId}</p>
      <p>{S.selection.where(home.feeder, home.pole, home.phase)}</p>
      {!stageMode && (
        <p className="text-slate-500">
          {S.selection.meterModel}: {home.meterModel}
        </p>
      )}
      {home.hasPv && (
        <div className="space-y-1 rounded-md bg-slate-50 p-2">
          <p className="font-medium">
            {S.selection.solar} · {S.selection.panelSize(home.pvKwp)}
          </p>
          {!stageMode && (
            <p>
              {home.pvSource === 'inverter_optin' ? S.selection.sourceInverter : S.selection.sourceEstimated}
            </p>
          )}
          {home.pvTodayKwh !== null && pct !== null && <p>{S.selection.today(home.pvTodayKwh, pct)}</p>}
          <Badge
            className={`h-auto text-[length:inherit] ${home.panelStatus === 'ok' ? 'bg-confirmed text-navy' : 'bg-flagged text-navy'}`}
          >
            {home.panelStatus === 'ok' ? S.selection.panelOk : S.selection.panelAlert(home.panelStatus ?? '')}
          </Badge>
        </div>
      )}
      {home.testable === 'no_collected_readings' && (
        <p className="text-slate-600">{S.selection.noReadings}</p>
      )}
      {home.testable === 'alert_already_running' && (
        <p className="text-slate-600">{S.selection.alertRunning}</p>
      )}
      <Button size="sm" variant="link" className="px-0" onClick={onSelectPhase}>
        {S.selection.selectPhase(home.feeder, home.phase)}
      </Button>
    </div>
  )
}
