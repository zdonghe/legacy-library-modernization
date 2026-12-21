import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const testDir = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(testDir, '..', '..');

function pythonCandidates(): string[] {
  if (process.env.LIBRARY_PYTHON) {
    return [process.env.LIBRARY_PYTHON];
  }
  return [
    path.join(root, '.venv', 'Scripts', 'python.exe'),
    path.join(root, '.venv', 'bin', 'python'),
    'python',
    'python3',
  ];
}

export default function globalSetup(): void {
  const script = path.join(root, 'scripts', 'e2e', 'reset_for_e2e.py');
  let lastError: unknown = null;
  for (const python of pythonCandidates()) {
    if ((python.includes('/') || python.includes('\\')) && !fs.existsSync(python)) {
      continue;
    }
    try {
      execFileSync(python, [script], { cwd: root, stdio: 'inherit' });
      return;
    } catch (error) {
      lastError = error;
    }
  }
  throw new Error(`Unable to reset backend state for E2E tests: ${String(lastError)}`);
}
