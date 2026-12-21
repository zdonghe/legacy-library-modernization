import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { loginThroughKeycloak, openNav, resetBackendState } from './helpers';

async function analyzePage(page: import('@playwright/test').Page): Promise<void> {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  const serious = results.violations.filter((violation) => violation.impact === 'serious' || violation.impact === 'critical');
  expect(serious, JSON.stringify(serious.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.map((n) => n.target) })), null, 2)).toEqual([]);
}

test.describe('Accessibility (axe-core WCAG A/AA serious+critical)', () => {
  test.beforeEach(() => {
    resetBackendState();
  });

  test('librarian views have no serious or critical axe violations', async ({ page }) => {
    await loginThroughKeycloak(page, 'librarian-001', 'library-librarian-dev');
    await expect(page.getByRole('heading', { name: 'Catalog search' })).toBeVisible();
    await analyzePage(page);

    await openNav(page, 'Circulation Desk');
    await expect(page.getByRole('heading', { name: 'Circulation desk' })).toBeVisible();
    await analyzePage(page);

    await openNav(page, 'Overdue & Fines');
    await expect(page.getByRole('heading', { name: 'Overdue & fines' })).toBeVisible();
    await analyzePage(page);

    await openNav(page, 'Notifications');
    await expect(page.getByRole('heading', { name: 'Notification history' })).toBeVisible();
    await analyzePage(page);

    await openNav(page, 'AI Assistant');
    await expect(page.getByRole('heading', { name: 'AI modernization assistant' })).toBeVisible();
    await analyzePage(page);
  });

  test('member views have no serious or critical axe violations', async ({ page }) => {
    await loginThroughKeycloak(page, 'member-001', 'library-member-dev');
    await expect(page.getByRole('heading', { name: 'Catalog search' })).toBeVisible();
    await analyzePage(page);

    await openNav(page, 'My Loans');
    await expect(page.getByRole('heading', { name: 'My loans' })).toBeVisible();
    await analyzePage(page);

    await openNav(page, 'My Fines');
    await expect(page.getByRole('heading', { name: 'My fines' })).toBeVisible();
    await analyzePage(page);

    await openNav(page, 'Notifications');
    await expect(page.getByRole('heading', { name: 'My notifications' })).toBeVisible();
    await analyzePage(page);
  });
});
