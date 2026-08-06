import { expect, test } from '@playwright/test'

/**
 * When the backend fails, the user must get a readable Turkish explanation and
 * a request id — never a stack trace and never a blank screen.
 */
test.describe('API hatası', () => {
  test('503 yanıtı kullanıcı dostu hata kartına dönüşür', async ({ page }) => {
    await page.route('**/api/v1/demo-scenarios/*/analyses', async (route) => {
      await route.fulfill({
        status: 503,
        contentType: 'application/json',
        body: JSON.stringify({
          error: {
            code: 'MODEL_LOAD_FAILED',
            message: 'Dil modeli yüklenemedi.',
            details: null,
            request_id: 'req-e2e-0001',
          },
        }),
      })
    })

    await page.goto('/')
    const demoCards = page.getByTestId('demo-scenario-card')
    await expect(demoCards.first()).toBeVisible({ timeout: 30_000 })
    await demoCards
      .first()
      .getByRole('button', { name: /çalıştır/i })
      .click()

    const errorCard = page.getByTestId('analysis-error-card')
    await expect(errorCard).toBeVisible()
    await expect(page.getByTestId('analysis-error-message')).toContainText(
      'Dil modeli yüklenemedi.',
    )
    await expect(page.getByTestId('analysis-error-code')).toContainText('MODEL_LOAD_FAILED')
    await expect(page.getByTestId('analysis-error-request-id')).toContainText('req-e2e-0001')

    // No Python traceback ever reaches the browser.
    await expect(errorCard).not.toContainText('Traceback')
    await expect(errorCard).not.toContainText('.py')
  })

  test('ağ hatası anlaşılır bir mesaj üretir', async ({ page }) => {
    await page.route('**/api/v1/demo-scenarios/*/analyses', (route) => route.abort('failed'))

    await page.goto('/')
    const demoCards = page.getByTestId('demo-scenario-card')
    await expect(demoCards.first()).toBeVisible({ timeout: 30_000 })
    await demoCards
      .first()
      .getByRole('button', { name: /çalıştır/i })
      .click()

    await expect(page.getByTestId('analysis-error-card')).toBeVisible()
    await expect(page.getByTestId('analysis-error-message')).toContainText(/Sunucuya ulaşılamadı/i)
  })
})
