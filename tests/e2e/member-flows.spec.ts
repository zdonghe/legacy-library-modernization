import { expect, test } from '@playwright/test';
import { loginThroughKeycloak, openNav, resetBackendState } from './helpers';

test.describe('Member critical flows', () => {
  test.beforeEach(() => {
    resetBackendState();
  });

  test('member-001 sees member-only navigation and empty self-service data', async ({ page }) => {
    await loginThroughKeycloak(page, 'member-001', 'library-member-dev');
    const nav = page.getByRole('navigation', { name: 'Primary' });
    await expect(nav.getByRole('button')).toHaveText(['Catalog', 'My Loans', 'My Fines', 'Notifications']);
    await expect(nav.getByRole('button', { name: 'Circulation Desk' })).toHaveCount(0);
    await expect(nav.getByRole('button', { name: 'AI Assistant' })).toHaveCount(0);

    await expect(page.getByRole('heading', { name: 'Catalog search' })).toBeVisible();
    await page.getByLabel('Search text').fill('Modernization');
    await page.getByRole('button', { name: 'Search catalog' }).click();
    await expect(page.getByText('Modernization Patterns for Library Systems')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Checkout', exact: true })).toHaveCount(0);

    await openNav(page, 'My Loans');
    await expect(page.getByText('You have no active loans. Visit the catalog to see what is available.')).toBeVisible();

    await openNav(page, 'My Fines');
    await expect(page.getByText('No fines recorded for your account.')).toBeVisible();

    await openNav(page, 'Notifications');
    await expect(page.getByText(/No notifications yet/)).toBeVisible();
  });

  test('member-011 sees seeded fines total', async ({ page }) => {
    await loginThroughKeycloak(page, 'member-011', 'library-member-dev');
    await openNav(page, 'My Fines');
    await expect(page.getByRole('heading', { name: 'My fines' })).toBeVisible();
    await expect(page.getByText('2 fine record(s) · total')).toBeVisible();
    await expect(page.getByText('CA$22.50').first()).toBeVisible();
    await expect(page.locator('tbody tr')).toHaveCount(2);
  });
});
