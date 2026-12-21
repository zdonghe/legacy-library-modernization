import { expect, test } from '@playwright/test';
import { loginThroughKeycloak, openNav, resetBackendState } from './helpers';

test.describe('@ai AI assistant with citations and human review', () => {
  test.beforeEach(() => {
    resetBackendState();
  });

  test('librarian generates a cited assessment draft and approves it with a reviewer note', async ({ page }) => {
    test.setTimeout(120_000);
    await loginThroughKeycloak(page, 'librarian-001', 'library-librarian-dev');
    await openNav(page, 'AI Assistant');
    await expect(page.getByRole('heading', { name: 'AI modernization assistant' })).toBeVisible();
    await expect(page.getByText('AI online')).toBeVisible({ timeout: 20_000 });

    await page.getByLabel('Capability').selectOption('assessment');
    await page.getByLabel('Legacy component').selectOption('catalog');
    await page.getByRole('button', { name: 'Generate draft' }).click();
    await expect(page.getByRole('heading', { name: /Assessment draft/i })).toBeVisible({ timeout: 90_000 });
    await expect(page.getByText(/Source citations \([1-9]/)).toBeVisible();
    await expect(page.locator('.citation-list li').first()).toContainText(/legacy\//);
    await expect(page.getByText('DRAFT', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Approve draft' })).toBeDisabled();

    await page.getByLabel(/Reviewer note/).fill('Checked citations against legacy Catalog code; recommendation is consistent.');
    await page.getByRole('button', { name: 'Approve draft' }).click();
    await expect(page.getByText(/approved by human reviewer\. No auto-merge occurred\./)).toBeVisible();
    await expect(page.locator('.artifact-card').getByText('APPROVED', { exact: true }).first()).toBeVisible();
    await expect(page.getByText(/Checked citations against legacy Catalog code/)).toBeVisible();
  });
});
