import { expect, test, type Page } from '@playwright/test'
import { skipIntro } from './helpers'
import { DECIDED, DETAIL, DETAIL_AFTER, QUEUE, STATUS } from './opsFixtures'

const HEADLINE = DETAIL.focus.explanation.headline

/** A fake desk: nothing on port 8502 is needed, and nothing real is logged. */
async function mockDesk(page: Page) {
  let decided = false
  await page.route('**/ops/status', (r) => r.fulfill({ json: STATUS }))
  await page.route('**/ops/n1/queue', (r) => r.fulfill({ json: QUEUE }))
  await page.route('**/ops/n1/incidents/**', (r) => {
    if (r.request().method() !== 'POST') return r.fulfill({ json: decided ? DETAIL_AFTER : DETAIL })
    decided = true
    return r.fulfill({ json: DECIDED })
  })
}

async function openOperator(page: Page) {
  await page.goto('/')
  await skipIntro(page)
  await page.getByRole('radio', { name: 'Operator', exact: true }).click()
}

test('operator view: queue, incident, decision, log, and back through the twin', async ({ page }) => {
  await mockDesk(page)
  await openOperator(page)
  // like the dashboard, the console opens on an incident by itself
  await expect(page.getByRole('heading', { name: HEADLINE })).toBeVisible()
  await expect(page.getByText('Log chain intact')).toBeVisible()

  await page.getByRole('button', { name: 'Override' }).click()
  await expect(
    page.getByRole('alert').filter({ hasText: 'Write a reason before overriding or undoing.' }),
  ).toHaveCount(1)
  await page.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Logged: approve by op-demo.' })).toHaveCount(1)
  await expect(page.getByText(/Confidence of voltage_resid \(single detector\): 82 % → 83 %/)).toBeVisible()
  await page.getByText('Decision log (2)').click()
  await expect(page.getByRole('cell', { name: 'operator:op-demo' })).toBeVisible()
  await page.screenshot({ path: `test-results/operator-${test.info().project.name}.png` })

  await page.getByRole('button', { name: 'Locate in twin' }).click()
  await expect(page.getByText('Homes in the incident: M007')).toBeVisible()
  await page.getByRole('button', { name: 'Back to the incident' }).click()
  await expect(page.getByRole('heading', { name: HEADLINE })).toBeVisible()
})

test('the decision buttons wait while the next incident loads', async ({ page }) => {
  await mockDesk(page)
  let release = () => {}
  const held = new Promise<void>((done) => (release = done))
  await page.route('**/ops/n1/incidents/AL00100*', async (r) => {
    await held
    await r.fulfill({ json: { ...DETAIL, id: 'AL00100' } })
  })
  await openOperator(page)
  await expect(page.getByRole('heading', { name: HEADLINE })).toBeVisible()
  await page.getByRole('button', { name: /Supply step on feeder 2/ }).click()
  // the last incident stays on screen, dimmed: it must not take a decision meant for the one being opened
  await expect(page.getByRole('button', { name: 'Approve', exact: true })).toBeDisabled()
  release()
  await expect(page.getByRole('button', { name: 'Approve', exact: true })).toBeEnabled()
})

test('walking the queue with the arrow keys opens only the incident it stops on', async ({ page }) => {
  await mockDesk(page)
  const opened: string[] = []
  page.on('request', (r) => {
    const m = /ops\/n1\/incidents\/(AL\d+)/.exec(r.url())
    if (m && r.method() === 'GET') opened.push(m[1])
  })
  await openOperator(page)
  await expect(page.getByRole('heading', { name: HEADLINE })).toBeVisible()
  const queue = page.getByRole('complementary', { name: 'Incidents' })
  await queue.getByRole('button', { name: new RegExp(HEADLINE) }).focus()
  // opening an incident logs it: one passed on the way must not be opened. The page's clock stands still
  // between the two presses, so a slow machine cannot stretch the pause between them.
  const now = Date.now()
  await page.clock.install({ time: now })
  await page.clock.pauseAt(now + 1000)
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('ArrowUp')
  await page.clock.runFor(1000)
  expect(opened).not.toContain('AL00100')
  await expect(page.getByRole('heading', { name: HEADLINE })).toBeVisible()
})

test('filters narrow the queue; uncertain incidents say so', async ({ page }) => {
  await mockDesk(page)
  await openOperator(page)
  const queue = page.getByRole('complementary', { name: 'Incidents' })
  await expect(queue.getByText('2 incidents · 3 alerts')).toBeVisible()
  await expect(queue.getByRole('button', { name: /Supply step on feeder 2/ })).toContainText('Uncertain')
  await queue.getByRole('button', { name: 'Grid event', exact: true }).click()
  await expect(queue.getByRole('button', { name: /Supply step on feeder 2/ })).toHaveCount(0)
  await expect(queue.getByText('1 incident · 1 alert')).toBeVisible()
})

test('a neighborhood still loading, or failed, says so', async ({ page }) => {
  await mockDesk(page)
  await openOperator(page)
  await page.getByRole('radio', { name: 'Neighborhood 2', exact: true }).click()
  await expect(page.getByRole('heading', { name: "Loading Neighborhood 2's year…" })).toBeVisible()
  await page.getByRole('radio', { name: 'Neighborhood 3', exact: true }).click()
  await expect(
    page.getByRole('alert').filter({ hasText: 'FileNotFoundError: data_seed7/meters.parquet' }),
  ).toHaveCount(1)
})

test('without the back end the console says how to start it and links the dashboard', async ({ page }) => {
  await page.route('**/ops/**', (r) => r.abort())
  await openOperator(page)
  await expect(page.getByRole('heading', { name: 'The operator back end is not running' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Open the operator dashboard instead' })).toHaveAttribute(
    'href',
    'http://localhost:8501',
  )
})
