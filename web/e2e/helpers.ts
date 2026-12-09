import { expect, type Page } from '@playwright/test'

export const INTRO = 'Simulated neighborhoods, placed near Tunis'

export async function skipIntro(page: Page) {
  await expect(page.getByText('VoltTrust twin')).toBeVisible()
  const label = page.getByText(INTRO)
  if (await label.isVisible()) {
    await page.keyboard.press('Escape')
    // the first frames compile every shader and light the sky; in software WebGL that blocks for seconds
    await expect(label).toBeHidden({ timeout: 20_000 })
  }
}
