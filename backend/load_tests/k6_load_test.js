// FASHIONVERSE AI — k6 Load Testing Script
// Run ONLY against a deployed or local test instance to measure real concurrency.
// Do NOT claim 1,000 CCU support until actual test output confirms SLA targets.
//
// Usage:
//   k6 run -e BASE_URL=http://127.0.0.1:8000 backend/load_tests/k6_load_test.js

import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';

export const options = {
  scenarios: {
    browse_catalog: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '30s', target: 100 },
        { duration: '1m', target: 500 },
        { duration: '1m', target: 1000 },
        { duration: '30s', target: 0 },
      ],
      exec: 'browseScenario',
    },
    ai_endpoints_limited: {
      executor: 'constant-vus',
      vus: 10,
      duration: '1m',
      exec: 'aiScenario',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.02'],
    'http_req_duration{scenario:browse_catalog}': ['p(95)<600'],
    'http_req_duration{scenario:ai_endpoints_limited}': ['p(95)<3000'],
  },
};

export function browseScenario() {
  const res = http.get(`${BASE_URL}/api/v1/catalog/products?page=1&page_size=12`);
  check(res, { 'catalog 200': (r) => r.status === 200 });
  sleep(1);
}

export function aiScenario() {
  const res = http.get(`${BASE_URL}/api/v1/sustainability/audit/prod-linen-blazer-olive`);
  check(res, { 'audit 200 or 429': (r) => r.status === 200 || r.status === 429 });
  sleep(2);
}
