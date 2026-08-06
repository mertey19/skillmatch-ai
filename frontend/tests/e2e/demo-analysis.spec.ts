import { expect, test } from '@playwright/test'

/**
 * The happy path a reviewer will actually try: land on the home page, run a
 * bundled demo, watch the real pipeline stages, and read the result.
 *
 * Nothing here is mocked — this spec runs against the real backend, which is
 * why it lives in the e2e suite and not in Vitest.
 */
test.describe('Demo analizi', () => {
  test('demo senaryosu uçtan uca gerçek bir skor üretir', async ({ page }) => {
    await page.goto('/')

    await expect(
      page.getByRole('heading', { name: /CV'nizin iş ilanıyla ne kadar eşleştiğini görün/i }),
    ).toBeVisible()

    const demoCards = page.getByTestId('demo-scenario-card')
    await expect(demoCards.first()).toBeVisible({ timeout: 30_000 })

    await demoCards
      .first()
      .getByRole('button', { name: /çalıştır/i })
      .click()

    // Progress route: the timeline must reflect a stage the backend reported.
    await expect(page).toHaveURL(/\/analiz\/[^/]+\/durum/)
    await expect(page.getByTestId('stage-timeline')).toBeVisible()

    // The model may need to load on a cold container, hence the generous wait.
    await page.waitForURL(/\/analiz\/[^/]+\/sonuc/, { timeout: 240_000 })

    const hero = page.getByTestId('score-hero-card')
    await expect(hero).toBeVisible()

    // The headline score must be a real number in 0..100.
    const scoreText = await page.getByTestId('overall-score-value').innerText()
    const score = Number(scoreText.replace(/[^\d]/g, ''))
    expect(Number.isFinite(score)).toBe(true)
    expect(score).toBeGreaterThanOrEqual(0)
    expect(score).toBeLessThanOrEqual(100)

    // Sub-scores are shown individually, not just as one number.
    await expect(page.getByTestId('sub-score-card').first()).toBeVisible()
    expect(await page.getByTestId('sub-score-card').count()).toBeGreaterThanOrEqual(5)

    // Missing skills are reachable from the comparison page.
    await page
      .getByRole('link', { name: /karşılaştırma/i })
      .first()
      .click()
    await expect(page).toHaveURL(/\/karsilastirma/)
    await expect(page.getByTestId('skill-comparison-table')).toBeVisible()
    await expect(page.getByTestId('skill-group').first()).toBeVisible()
  })

  test('öneriler sayfası öncelik etiketleriyle listelenir', async ({ page }) => {
    await page.goto('/')
    const demoCards = page.getByTestId('demo-scenario-card')
    await expect(demoCards.first()).toBeVisible({ timeout: 30_000 })
    await demoCards
      .nth(1)
      .getByRole('button', { name: /çalıştır/i })
      .click()

    await page.waitForURL(/\/analiz\/[^/]+\/sonuc/, { timeout: 240_000 })
    await page.getByRole('link', { name: /öneri/i }).first().click()

    await expect(page).toHaveURL(/\/oneriler/)
    await expect(page.getByTestId('recommendation-list')).toBeVisible()
    await expect(page.getByTestId('recommendation-card').first()).toBeVisible()
  })
})
