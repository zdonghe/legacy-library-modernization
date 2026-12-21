import { expect, test } from '@playwright/test';
import { loginThroughKeycloak, openNav, resetBackendState } from './helpers';

test.describe('Librarian critical flows', () => {
  test.beforeEach(async ({ page }) => {
    resetBackendState();
    await loginThroughKeycloak(page, 'librarian-001', 'library-librarian-dev');
  });

  test('searches catalog and checks out a book through the catalog dialog', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Catalog search' })).toBeVisible();
    await expect(page.getByText('Modernization Patterns for Library Systems')).toBeVisible();
    await page.getByLabel('Search text').fill('Modernization');
    await page.getByLabel('Search field').selectOption('title');
    await page.getByRole('button', { name: 'Search catalog' }).click();
    await expect(page.getByText('Catalog results 1–1 of 1')).toBeVisible();
    await expect(page.getByText('3 of 3 available')).toBeVisible();

    await page.getByRole('button', { name: 'Checkout', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'Check out book' });
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: 'Confirm checkout' }).click();
    await expect(page.getByText(/Checked out "Modernization Patterns for Library Systems" to member 1/)).toBeVisible();
    await expect(page.getByText('2 of 3 available')).toBeVisible();
  });

  test('circulation desk lookup, checkout, renew, return and rule failures', async ({ page }) => {
    await openNav(page, 'Circulation Desk');
    await expect(page.getByRole('heading', { name: 'Circulation desk' })).toBeVisible();

    await page.getByRole('button', { name: 'Look up member' }).click();
    await expect(page.locator('.member-card h4')).toContainText('Maya Thompson');
    await expect(page.getByText('0 of 5 active loans')).toBeVisible();

    const checkoutSection = page.locator('form[aria-labelledby="checkout-heading"]');
    await checkoutSection.getByLabel('Member id').fill('1');
    await checkoutSection.getByLabel('Book id').fill('2');
    await checkoutSection.getByRole('button', { name: 'Check out' }).click();
    await expect(page.getByText(/Checked out "Cloud Native Archival Practices" to member 1/)).toBeVisible();
    const row = page.locator('tbody tr', { hasText: 'Cloud Native Archival Practices' });
    await expect(row).toBeVisible();

    await row.getByRole('button', { name: 'Renew' }).click();
    await expect(page.getByText(/renewed; new due date 2020-04-12/)).toBeVisible();
    await expect(row).toContainText('1 / 1');

    await row.getByRole('button', { name: 'Return' }).click();
    await expect(page.getByText(/Loan #\d+ returned on 2020-03-15/)).toBeVisible();
    await expect(page.getByText('This member has no active loans.')).toBeVisible();

    // Member 3 has five active loans -> LOAN_LIMIT_REACHED.
    const lookupInput = page.locator('#member-lookup-id');
    await lookupInput.fill('3');
    await page.getByRole('button', { name: 'Look up member' }).click();
    await expect(page.locator('.member-card h4')).toContainText('Sofia Martinez');
    await expect(page.getByText('5 of 5 active loans')).toBeVisible();
    await checkoutSection.getByLabel('Member id').fill('3');
    await checkoutSection.getByLabel('Book id').fill('1');
    await checkoutSection.getByRole('button', { name: 'Check out' }).click();
    await expect(page.getByRole('alert')).toContainText('LOAN_LIMIT_REACHED');

    // Member 4 already has an active loan on book 6 -> ALREADY_ACTIVE_LOAN.
    await lookupInput.fill('4');
    await page.getByRole('button', { name: 'Look up member' }).click();
    await expect(page.locator('.member-card h4')).toContainText('Ethan Park');
    await checkoutSection.getByLabel('Member id').fill('4');
    await checkoutSection.getByLabel('Book id').fill('6');
    await checkoutSection.getByRole('button', { name: 'Check out' }).click();
    await expect(page.getByRole('alert')).toContainText('ALREADY_ACTIVE_LOAN');

    // Member 7 loan 1005 is renewable on 2020-03-15.
    await lookupInput.fill('7');
    await page.getByRole('button', { name: 'Look up member' }).click();
    await expect(page.locator('.member-card h4')).toContainText('Amara Singh');
    const renewableRow = page.locator('tbody tr', { hasText: 'Metadata for Shared Collections' });
    await renewableRow.getByRole('button', { name: 'Renew' }).click();
    await expect(page.getByText(/Loan #1005 renewed; new due date 2020-04-08/)).toBeVisible();
  });

  test('overdue and fines calculate, reconciliation and notification history', async ({ page }) => {
    await openNav(page, 'Overdue & Fines');
    await expect(page.getByRole('heading', { name: 'Overdue & fines' })).toBeVisible();
    await expect(page.getByText('Overdue loans as of 2020-03-15')).toBeVisible();
    await expect(page.locator('table').first().locator('tbody tr')).toHaveCount(5);
    // Persisted fines only exist for 2020-03-10 in the base seed, so 2020-03-15 is initially mismatched.
    await expect(page.getByText('Mismatch')).toBeVisible();

    await page.getByRole('button', { name: 'Calculate & persist fines' }).click();
    await expect(page.getByText(/Calculated 5 overdue fine\(s\) as of 2020-03-15; newly persisted 5/)).toBeVisible();
    await expect(page.getByText('Matched', { exact: true })).toBeVisible();
    await expect(page.getByText('8 persisted fine record(s), sorted by as-of date then loan id')).toBeVisible();

    await openNav(page, 'Notifications');
    await expect(page.getByRole('heading', { name: 'Notification history' })).toBeVisible();
    await expect
      .poll(
        async () => {
          await page.getByRole('button', { name: 'Refresh' }).click();
          return page.locator('.notification-card').count();
        },
        { timeout: 20_000, intervals: [1500, 1500, 2000, 2000] },
      )
      .toBeGreaterThan(0);
    await expect(page.getByText('Fine recorded').first()).toBeVisible();
    await expect(page.getByText(/Member #/).first()).toBeVisible();
  });
});
