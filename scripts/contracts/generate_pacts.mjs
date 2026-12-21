#!/usr/bin/env node
/**
 * Runs Pact JS (PactV3) consumer tests for:
 *   - library-frontend -> api-gateway (frontend-to-gateway)
 *   - api-gateway -> catalog-service / circulation-service / fines-service / notification-service
 * and writes Pact-format contract files into contracts/pact/.
 *
 * Real provider verification is performed by scripts/contracts/verify_pacts.py
 * against the running local stack (Keycloak tokens substituted at replay time).
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { PactV3 } from '@pact-foundation/pact';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..', '..');
const PACT_DIR = path.join(ROOT, 'contracts', 'pact');
const GOLDEN_DIR = path.join(ROOT, 'legacy', 'golden', 'scenarios');

function golden(id) {
  return JSON.parse(fs.readFileSync(path.join(GOLDEN_DIR, `${id}.json`), 'utf8'));
}

const catalogSearchBody = golden('JAVA-CAT-001').steps[0].expect.body;
const member3Body = golden('JAVA-MEM-002').steps[0].expect.body;
const finesMember11Body = golden('JAVA-FIN-006').steps[0].expect.body;
const overdueBody = golden('JAVA-OVD-001').steps[0].expect.body;
const checkoutBody = golden('JAVA-CHK-001').steps[0].expect.body;
const emptyLoansBody = { items: [], page: 0, size: 10, totalItems: 0, totalPages: 0 };
const emptyNotificationsBody = { items: [], page: 0, size: 10, totalItems: 0, totalPages: 0 };

async function runInteraction(provider, interaction) {
  provider
    .given(interaction.state)
    .uponReceiving(interaction.description)
    .withRequest(interaction.request)
    .willRespondWith(interaction.response);
  let checked = false;
  await provider.executeTest(async (mockServer) => {
    const url = `${mockServer.url}${interaction.consumerPath}`;
    const init = { method: interaction.request.method, headers: interaction.request.headers || {} };
    if (interaction.request.body !== undefined) {
      init.body = JSON.stringify(interaction.request.body);
    }
    const res = await fetch(url, init);
    if (res.status !== interaction.response.status) {
      throw new Error(`${interaction.description}: expected ${interaction.response.status}, got ${res.status}`);
    }
    const json = await res.json();
    assert.deepStrictEqual(json, interaction.response.body);
    checked = true;
  });
  if (!checked) {
    throw new Error(`Consumer test did not execute for ${interaction.description}`);
  }
  return interaction.description;
}

const authLibrarian = { Authorization: 'Bearer librarian-token' };
const authMember11 = { Authorization: 'Bearer member-011-token' };
const authMember1 = { Authorization: 'Bearer member-001-token' };

async function main() {
  fs.mkdirSync(PACT_DIR, { recursive: true });
  for (const f of fs.readdirSync(PACT_DIR)) {
    if (f.endsWith('.json')) fs.unlinkSync(path.join(PACT_DIR, f));
  }
  const passed = [];

  // 1. Frontend -> api-gateway
  const frontend = new PactV3({
    dir: PACT_DIR,
    consumer: 'library-frontend',
    provider: 'api-gateway',
  });
  const frontendInteractions = [
    {
      state: 'catalog is seeded with fictional books',
      description: 'a librarian searches catalog by title Modernization',
      request: {
        method: 'GET',
        path: '/api/v1/catalog/books',
        query: { q: 'Modernization', field: 'title', page: '0', size: '10' },
        headers: { Authorization: 'Bearer librarian-token' },
      },
      consumerPath: '/api/v1/catalog/books?q=Modernization&field=title&page=0&size=10',
      response: { status: 200, headers: { 'Content-Type': 'application/json' }, body: catalogSearchBody },
    },
    {
      state: 'member-001 has no active loans',
      description: 'a member views their own active loans',
      request: {
        method: 'GET',
        path: '/api/v1/circulation/me/loans',
        query: { page: '0', size: '10' },
        headers: { Authorization: 'Bearer member-001-token' },
      },
      consumerPath: '/api/v1/circulation/me/loans?page=0&size=10',
      response: { status: 200, headers: { 'Content-Type': 'application/json' }, body: emptyLoansBody },
    },
    {
      state: 'member-011 has seeded historical fines',
      description: 'a member views their own fines',
      request: {
        method: 'GET',
        path: '/api/v1/fines/me',
        query: { page: '0', size: '10' },
        headers: { Authorization: 'Bearer member-011-token' },
      },
      consumerPath: '/api/v1/fines/me?page=0&size=10',
      response: { status: 200, headers: { 'Content-Type': 'application/json' }, body: finesMember11Body },
    },
    {
      state: 'seeded base state and member 1 can borrow book 1',
      description: 'a librarian checks out book 1 to member 1',
      request: {
        method: 'POST',
        path: '/api/v1/circulation/loans/checkout',
        headers: {
          Authorization: 'Bearer librarian-token',
          'Content-Type': 'application/json',
          'Idempotency-Key': 'pact-checkout-1',
        },
        body: { memberId: 1, bookId: 1, asOf: '2020-03-15' },
      },
      consumerPath: '/api/v1/circulation/loans/checkout',
      response: { status: 201, headers: { 'Content-Type': 'application/json' }, body: checkoutBody },
    },
    {
      state: 'seeded base state as of 2020-03-15',
      description: 'a librarian views overdue loans and computed fines',
      request: {
        method: 'GET',
        path: '/api/v1/circulation/loans/overdue',
        query: { asOf: '2020-03-15' },
        headers: { Authorization: 'Bearer librarian-token' },
      },
      consumerPath: '/api/v1/circulation/loans/overdue?asOf=2020-03-15',
      response: { status: 200, headers: { 'Content-Type': 'application/json' }, body: overdueBody },
    },
  ];
  for (const interaction of frontendInteractions) {
    passed.push(await runInteraction(frontend, interaction));
  }

  // 2. api-gateway consumer -> downstream service providers
  const catalog = new PactV3({ dir: PACT_DIR, consumer: 'api-gateway', provider: 'catalog-service' });
  passed.push(await runInteraction(catalog, {
    state: 'catalog is seeded',
    description: 'gateway forwards catalog title search',
    request: {
      method: 'GET', path: '/api/v1/catalog/books',
      query: { q: 'Modernization', field: 'title', page: '0', size: '10' },
      headers: { Authorization: 'Bearer librarian-token' },
    },
    consumerPath: '/api/v1/catalog/books?q=Modernization&field=title&page=0&size=10',
    response: { status: 200, headers: { 'Content-Type': 'application/json' }, body: catalogSearchBody },
  }));

  const circulation = new PactV3({ dir: PACT_DIR, consumer: 'api-gateway', provider: 'circulation-service' });
  passed.push(await runInteraction(circulation, {
    state: 'member 3 has five active loans',
    description: 'gateway forwards member lookup',
    request: {
      method: 'GET', path: '/api/v1/circulation/members/3',
      headers: { Authorization: 'Bearer librarian-token' },
    },
    consumerPath: '/api/v1/circulation/members/3',
    response: { status: 200, headers: { 'Content-Type': 'application/json' }, body: member3Body },
  }));

  const fines = new PactV3({ dir: PACT_DIR, consumer: 'api-gateway', provider: 'fines-service' });
  passed.push(await runInteraction(fines, {
    state: 'member 11 has two seeded historical fines',
    description: 'gateway forwards fines list filtered by member',
    request: {
      method: 'GET', path: '/api/v1/fines',
      query: { memberId: '11', page: '0', size: '10' },
      headers: { Authorization: 'Bearer librarian-token' },
    },
    consumerPath: '/api/v1/fines?memberId=11&page=0&size=10',
    response: { status: 200, headers: { 'Content-Type': 'application/json' }, body: finesMember11Body },
  }));

  const notifications = new PactV3({ dir: PACT_DIR, consumer: 'api-gateway', provider: 'notification-service' });
  passed.push(await runInteraction(notifications, {
    state: 'notification store has no notifications for member 1',
    description: 'gateway forwards notification history list',
    request: {
      method: 'GET', path: '/api/v1/notifications',
      query: { memberId: '1', page: '0', size: '10' },
      headers: { Authorization: 'Bearer librarian-token' },
    },
    consumerPath: '/api/v1/notifications?memberId=1&page=0&size=10',
    response: { status: 200, headers: { 'Content-Type': 'application/json' }, body: emptyNotificationsBody },
  }));

  const files = fs.readdirSync(PACT_DIR).filter((f) => f.endsWith('.json')).sort();
  const summary = {
    consumerTestsPassed: passed.length,
    consumerTests: passed,
    pactFiles: files,
  };
  const evidence = {
    runAtUtc: new Date().toISOString(),
    tool: 'Pact JS (PactV3)',
    consumerTestsPassed: passed.length,
    consumerTests: passed,
    pactFiles: files,
  };
  fs.mkdirSync(path.join(ROOT, 'docs', 'evidence'), { recursive: true });
  fs.writeFileSync(path.join(ROOT, 'docs', 'evidence', 'm2-pact-consumer.json'), JSON.stringify(evidence, null, 2) + '\n');
  console.log(JSON.stringify(summary, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
