import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = __ENV.K6_BASE_URL || 'http://localhost:8080';
const TOKEN_URL = __ENV.KEYCLOAK_URL || 'http://localhost:8090';
const DURATION = __ENV.K6_DURATION || '30s';
const VUS = Number(__ENV.K6_CIRCULATION_VUS || 4);
const SUMMARY_OUT = __ENV.K6_SUMMARY_OUT || 'runtime/k6-circulation.json';

export const options = {
  vus: VUS,
  duration: DURATION,
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(50)', 'p(95)', 'p(99)'],
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<400'],
    checks: ['rate>0.99'],
  },
};

export function setup() {
  const res = http.post(
    `${TOKEN_URL}/realms/library/protocol/openid-connect/token`,
    'grant_type=password&client_id=library-web&username=librarian-001&password=library-librarian-dev&scope=openid',
    { headers: { 'Content-Type': 'application/x-www-form-urlencoded' } },
  );
  if (res.status !== 200) {
    throw new Error(`Keycloak librarian token failed: ${res.status}`);
  }
  return { token: res.json('access_token') };
}

const PAIRS = [
  { memberId: 1, bookId: 1 },
  { memberId: 5, bookId: 2 },
  { memberId: 1, bookId: 3 },
  { memberId: 5, bookId: 5 },
];

export default function (data) {
  const pair = PAIRS[(__VU - 1) % PAIRS.length];
  const headers = {
    Authorization: `Bearer ${data.token}`,
    'Content-Type': 'application/json',
  };
  const suffix = `${__VU}-${__ITER}-${Date.now()}`;

  const checkout = http.post(
    `${BASE}/api/v1/circulation/loans/checkout`,
    JSON.stringify({ memberId: pair.memberId, bookId: pair.bookId, asOf: '2020-03-15' }),
    { headers: { ...headers, 'Idempotency-Key': `load-chk-${suffix}` }, tags: { endpoint: 'checkout' } },
  );
  check(checkout, { 'checkout 201': (r) => r.status === 201 });
  if (checkout.status !== 201) {
    return;
  }
  const loanId = checkout.json('id');

  const renew = http.post(
    `${BASE}/api/v1/circulation/loans/${loanId}/renew`,
    JSON.stringify({ asOf: '2020-03-15' }),
    { headers: { ...headers, 'Idempotency-Key': `load-ren-${suffix}` }, tags: { endpoint: 'renew' } },
  );
  check(renew, { 'renew 200': (r) => r.status === 200 });

  const returned = http.post(
    `${BASE}/api/v1/circulation/loans/${loanId}/return`,
    JSON.stringify({ asOf: '2020-03-16' }),
    { headers: { ...headers, 'Idempotency-Key': `load-ret-${suffix}` }, tags: { endpoint: 'return' } },
  );
  check(returned, { 'return 200': (r) => r.status === 200 });

  sleep(0.15);
}

export function handleSummary(data) {
  return {
    [SUMMARY_OUT]: JSON.stringify(data, null, 2),
  };
}
