import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { expect, type Page } from '@playwright/test';

export const REPO_ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1')), '..', '..');

export function resetBackendState(): void {
  const explicit = process.env.LIBRARY_PYTHON;
  const candidates = explicit
    ? [explicit]
    : [
        path.join(REPO_ROOT, '.venv', 'Scripts', 'python.exe'),
        path.join(REPO_ROOT, '.venv', 'bin', 'python'),
        'python',
        'python3',
      ];
  const script = path.join(REPO_ROOT, 'scripts', 'e2e', 'reset_for_e2e.py');
  let lastError: unknown = null;
  for (const python of candidates) {
    if ((python.includes('/') || python.includes('\\')) && !fs.existsSync(python)) {
      continue;
    }
    try {
      execFileSync(python, [script], { cwd: REPO_ROOT, stdio: 'pipe' });
      return;
    } catch (error) {
      lastError = error;
    }
  }
  throw new Error(`E2E backend reset failed: ${String(lastError)}`);
}

export async function loginThroughKeycloak(page: Page, username: string, password: string): Promise<void> {
  await page.goto('/');
  await page.getByRole('button', { name: 'Sign in with Keycloak' }).click();
  await page.waitForURL(/(localhost|127\.0\.0\.1|keycloak):8090\/realms\/library/);
  await page.locator('#username').fill(username);
  await page.locator('#password').fill(password);
  await page.locator('#kc-login').click();
  await page.waitForURL(/localhost:5173/);
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible();
}

export async function openNav(page: Page, label: string): Promise<void> {
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('button', { name: label, exact: true }).click();
}
