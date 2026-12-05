import { existsSync, readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'
import type { Neighborhood, Run } from '../src/types'

const fixture = new URL('../public/fixtures/', import.meta.url)
const read = <T>(file: string): T => JSON.parse(readFileSync(new URL(file, fixture), 'utf8')) as T
const { neighborhoods } = read<{ neighborhoods: Neighborhood[] }>('neighborhoods.json')
const n1 = neighborhoods[0]
const collude = n1.runs.find((r) => r.id === 'collude')
const bias = n1.runs.find((r) => r.id === 'bias')
const gridStep = n1.runs.find((r) => r.id === 'grid_step')
const solarHome = n1.homes.find((h) => h.hasPv)

function headlineOf(file: string): string {
  const run = read<Run>(file)
  const top = [...run.alerts].sort((a, b) => b.confidence - a.confidence)[0]
  return run.explanations[top.alert_id].headline
}

const INTRO = 'Simulated neighborhoods, placed near Tunis'

async function skipIntro(page: Page) {
  await expect(page.getByText('VoltTrust twin')).toBeVisible()
  const label = page.getByText(INTRO)
  if (await label.isVisible()) {
    await page.keyboard.press('Escape')
    await expect(label).toBeHidden()
  }
}

async function openHome(page: Page, meterId: string) {
  await page.getByPlaceholder('Find a home').fill(meterId)
  await page.getByRole('option', { name: new RegExp(`^${meterId}`) }).click()
}

// With reduced motion the app skips the 0.8 s pause, so the loading status is gone before it can be asserted.
async function injectAndWait(page: Page, chip: RegExp, headline: string, { pause = true } = {}) {
  await page.getByRole('button', { name: chip }).click()
  await page.getByRole('button', { name: 'Show the result' }).click()
  if (pause) await expect(page.getByRole('status')).toHaveText(/Loading the recorded result/)
  await expect(page.getByText(headline).first()).toBeVisible({ timeout: 30_000 })
}

test('overview → solar card → collusion → approve → minimise spreads the pattern', async ({ page }) => {
  test.skip(!collude || !solarHome, 'neighborhood 1 has no collusion run or no solar home in the fixtures')
  await page.goto('/')
  await skipIntro(page)
  await page.screenshot({ path: `test-results/overview-${test.info().project.name}.png` })
  await page.getByRole('button', { name: new RegExp(n1.label) }).click()

  await openHome(page, solarHome!.meterId)
  await expect(page.getByText(`Rooftop solar · ${solarHome!.pvKwp.toFixed(1)} kWp`)).toBeVisible()

  await openHome(page, collude!.meter)
  await injectAndWait(page, /Up to 6 on one feeder/, headlineOf(collude!.file))
  await page.screenshot({ path: `test-results/result-${test.info().project.name}.png` })

  await page.getByRole('button', { name: 'Review' }).click()
  await page.getByRole('button', { name: 'Override' }).click()
  await expect(page.getByRole('alert')).toHaveText('Write a reason before overriding.')
  await page.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByText(/^Approve at/)).toBeVisible()
  await page.keyboard.press('Escape')

  await page.getByRole('button', { name: 'Minimise' }).click()
  await expect(page.getByRole('button', { name: new RegExp(`${n1.label}.*Attack confirmed`) })).toBeVisible()
  for (const other of neighborhoods.slice(1)) {
    await expect(page.getByRole('button', { name: new RegExp(`${other.label}.*Watching`) })).toBeVisible({
      timeout: 10_000,
    })
  }
})

test('approving a grid event confirms no attack and sends no pattern', async ({ page }) => {
  test.skip(!gridStep, 'neighborhood 1 has no supply step run in the fixtures')
  await page.goto('/')
  await skipIntro(page)
  await expect(page).toHaveTitle('VoltTrust twin')
  await page.getByRole('button', { name: new RegExp(n1.label) }).click()
  await openHome(page, gridStep!.meter)
  await injectAndWait(page, /^Supply step/, headlineOf(gridStep!.file))
  await expect(page.getByText(/readings? to check/)).toHaveCount(0)
  await page.getByRole('button', { name: 'Review' }).click()
  await page.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByText(/^Approve at .* · Demo operator/)).toBeVisible()
  await page.keyboard.press('Escape')

  await page.getByRole('button', { name: 'Minimise' }).click()
  await expect(page.getByRole('button', { name: new RegExp(n1.label) })).toBeVisible()
  await expect(page.getByRole('button', { name: /Attack confirmed|Watching/ })).toHaveCount(0)
})

test('truth view shows the simulator value; stage mode enlarges text', async ({ page }) => {
  test.skip(!bias, 'neighborhood 1 has no bias run in the fixtures')
  await page.goto('/')
  await skipIntro(page)
  await page.getByRole('button', { name: new RegExp(n1.label) }).click()
  await openHome(page, bias!.meter)
  await injectAndWait(page, /^Bias/, headlineOf(bias!.file))
  await page.getByRole('switch', { name: 'Show the truth' }).click()
  await expect(page.getByText('Truth (simulator)')).toBeVisible()
  await page.screenshot({ path: `test-results/truth-${test.info().project.name}.png` })
  await page.getByRole('switch', { name: 'Stage mode' }).click()
  await expect(page.locator('main')).toHaveClass(/text-lg/)
})

test('keyboard only: expand, find a home, read its card', async ({ page }) => {
  await page.goto('/')
  await skipIntro(page)
  await page.getByRole('button', { name: new RegExp(n1.label) }).focus()
  await page.keyboard.press('Enter')
  await page.getByPlaceholder('Find a home').focus()
  await page.keyboard.type(n1.homes[0].meterId)
  await page.keyboard.press('Enter')
  await expect(
    page.getByText(new RegExp(`^Feeder ${n1.homes[0].feeder.slice(1)}, pole`)).first(),
  ).toBeVisible()
})

test('reduced motion still completes the path', async ({ browser }) => {
  test.skip(!bias, 'neighborhood 1 has no bias run in the fixtures')
  const context = await browser.newContext({ reducedMotion: 'reduce' })
  const page = await context.newPage()
  await page.goto('/')
  await expect(page.getByText('VoltTrust twin')).toBeVisible()
  await expect(page.getByText(INTRO)).toBeHidden() // reduced motion never plays the intro
  await page.getByRole('button', { name: new RegExp(n1.label) }).click()
  await openHome(page, bias!.meter)
  await injectAndWait(page, /^Bias/, headlineOf(bias!.file), { pause: false })
  await page.getByRole('button', { name: 'Minimise' }).click()
  await expect(page.getByRole('button', { name: new RegExp(n1.label) })).toBeVisible()
  await context.close()
})

test('upstream event lights every neighborhood', async ({ page }) => {
  test.skip(!existsSync(new URL('upstream_event.json', fixture)), 'upstream_event.json comes with Task 13')
  await page.goto('/')
  await skipIntro(page)
  await page.getByRole('button', { name: 'Upstream event' }).click()
  for (const n of neighborhoods) {
    await expect(
      page.getByRole('button', { name: new RegExp(`${n.label}.*(Grid event|No alert)`) }),
    ).toBeVisible()
  }
})

test('the vote: alone blames honest homes, asking the neighbors catches the liars', async ({ page }) => {
  await page.goto('/')
  await skipIntro(page)
  await page.getByRole('button', { name: new RegExp(n1.label) }).click()
  await page.getByRole('button', { name: 'Show what Neighborhood 1 decides alone' }).click()
  await expect(page.getByText(headlineOf('runs/n1/vote_alone.json')).first()).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: 'Ask the other neighborhoods' }).click()
  await expect(page.getByText('no change').first()).toBeVisible()
  await expect(page.getByText(headlineOf('runs/n1/vote_network.json')).first()).toBeVisible({
    timeout: 30_000,
  })
})

test('the map intro shows the label, any key skips it, Map replays it', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText(INTRO)).toBeVisible()
  await page.keyboard.press('Space')
  await expect(page.getByText(INTRO)).toBeHidden()
  await page.getByRole('button', { name: 'Map' }).click()
  await expect(page.getByText(INTRO)).toBeVisible()
  await page.keyboard.press('Space') // the Map button must not keep focus and replay the intro
  await expect(page.getByText(INTRO)).toBeHidden()
})
