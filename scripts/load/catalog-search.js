import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = __ENV.K6_BASE_URL || 'http://localhost:8080';
const TOKEN_URL = __ENV.KEYCLOAK_URL || 'http://localhost:8090';
const DURATION = __ENV.K6_DURATION || '30s';
const VUS = Number(__ENV.K6_CATALOG_VUS || 20);
const SUMMARY_OUT = __ENV.K6_SUMMARY_OUT || 'runtime/k6-catalog.json';

export const options = {
  vus: VUS,
  duration: DURATION,
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(50)', 'p(95)', 'p(99)'],
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<250'],
    checks: ['rate>0.99'],
  },
};

export function setup() {
  const tokens = [];
  for (let i = 1; i <= VUS; i += 1) {
    const username = `member-${String(i).padStart(3, '0')}`;
    const res = http.post(
      `${TOKEN_URL}/realms/library/protocol/openid-connect/token`,
      `grant_type=password&client_id=library-web&username=${username}&password=library-member-dev&scope=openid`,
      { headers: { 'Content-Type': 'application/x-www-form-urlencoded' } },
    );
    if (res.status !== 200) {
      throw new Error(`Keycloak token failed for ${username}: ${res.status}`);
    }
    tokens.push(res.json('access_token'));
  }
  return { tokens };
}

const QUERIES = ['Modernization', 'Library', 'Archive', 'Data', 'Collections'];

export default function (data) {
  const token = data.tokens[(__VU - 1) % data.tokens.length];
  const q = QUERIES[__ITER % QUERIES.length];
  const res = http.get(`${BASE}/api/v1/catalog/books?q=${encodeURIComponent(q)}&field=all&page=0&size=5`, {
    headers: { Authorization: `Bearer ${token}` },
    tags: { endpoint: 'catalog_search' },
  });
  check(res, {
    'catalog search 200': (r) => r.status === 200,
    'catalog payload has items': (r) => {
      try {
        return Array.isArray(r.json('items'));
      } catch (e) {
        return false;
      }
    },
  });
  sleep(0.05);
}

export function handleSummary(data) {
  return {
    [SUMMARY_OUT]: JSON.stringify(data, null, 2),
  };
}
