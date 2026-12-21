# Results

Numbers come from local runs on the native stack on 2026-12-20, plus live IBM Cloudant Lite runs on 2026-12-21. Measurements are from one local machine.

## Parity and migration

| Check | Result | Command |
| --- | --- | --- |
| Legacy golden baseline | 75/75 scenarios (65 Java/API + 10 COBOL) | `python scripts/legacy/run_golden.py --target legacy` |
| Modern parity | 75/75 scenarios in 45.697 s | `python scripts/parity/run_parity.py` |
| Parallel gateway | 65/65 scenarios, 75 comparisons, 0 mismatches in 56.72 s | `python scripts/parity/run_parallel_gateway.py` |
| Data migration | 327 records/documents, 0 mismatches, identical rerun | `python scripts/migrate/run_reconciliation.py` |

The 327 migrated items: 50 books, 30 members, 121 loans, 121 loan projections, 3 fines, 2 audit documents.

Cloudant-mode reconciliation (`DOCUMENT_STORE_MODE=cloudant`) passed both runs with `allMatched: true`, `idempotentRerun: true`, and `totalMismatches: 0`. The two legacy audit rows landed in `library_audit`.

## Cloudant Lite (live)

`notification-service` ran against a live IBM Cloudant Lite instance with `DOCUMENT_STORE_MODE=cloudant` and IAM API key auth.

Event flow command: `python scripts/e2e/event_flow_check.py --out docs/evidence/cloudant-event-flow.json`

| Step | Measured |
| --- | --- |
| Total runtime | 15.732 s |
| Checkout through gateway | 201, loan 1122, notification visible after 1.018 s |
| Return through gateway | 200, book availability restored to 3 |
| Fine calculation | 5 calculated, 5 persisted |
| Documents before Kafka replay | 7 notifications, 7 audit documents |
| Replay of existing `LoanCheckedOut` event | notifications 7 -> 7, audit 7 -> 7, `deduplicated: true` |
| Read-state update | PATCH read true returned 200, PATCH read false returned 200; `_rev` changed each time |

Final document counts left in Cloudant after event flow and migration reconciliation:

| Database | Total docs | Breakdown |
| --- | --- | --- |
| `library_notifications` | 16 | 7 notifications, 7 processed-event markers, 2 Cloudant Query design/index docs |
| `library_audit` | 9 | 7 event audit docs, 2 legacy audit docs |

Auth used `CLOUDANT_APIKEY` exchanged at IBM IAM; the token was cached and refreshed before expiry. Static bearer token and explicit auth header are supported fallbacks. Cloudant `_find` with sort needs the two query indexes; the service creates them on startup and retries 429 responses.

## Tests and contracts

| Area | Result |
| --- | --- |
| Java | 119/119 tests (58 unit, 61 integration); JaCoCo line coverage 74.24%-88.16% across services |
| Python AI service | 9/9 pytest, 70.09% line coverage, Ruff clean |
| Frontend | 20/20 Vitest, 67.81% line coverage, ESLint clean, typecheck and Vite build pass |
| Playwright | 8/8 locally including the `@ai` spec; CI runs the non-AI suite with axe checks (0 serious/critical) |
| OpenAPI | 7 specs, 35 operations, Spectral 0 findings, openapi-spec-validator 7/7 |
| Pact | 9/9 consumer interactions, 9/9 provider verifications |
| Event schemas | 14/14 actual outbox/notification events valid |

## Load and resilience

k6 against the local native stack:

| Test | Rate | p50 | p95 | p99 | Errors |
| --- | --- | --- | --- | --- | --- |
| Catalog search, 30 s | 181.7 req/s | 26.44 ms | 157.92 ms | 287.55 ms | 0 |
| Circulation checkout/renew/return, 30 s | 41.54 req/s | 34.38 ms | 108.97 ms | 173.09 ms | 0 |

Resilience runs:

- Catalog service killed: gateway returns 503 `application/problem+json` with code `UPSTREAM_UNAVAILABLE`; recovery after restart 22.086 s.
- Kafka killed: checkout returns 201 with a `LoanCheckedOut` outbox row still unpublished; after Kafka restart the outbox finishes publishing in 28.235 s and the member notification appears.

## Observability

OTel Collector, Prometheus, and Grafana running locally:

- 230,032 spans total
- 36,784 unique trace IDs
- 14,202 multi-service traces
- 3,374 spans from `ai-modernization-service`
- 7/7 Prometheus targets up, 6 alert rules, provisioned Grafana dashboard

## AI evaluation

40 tasks, 10 each for `assessment`, `openapi`, `java-scaffold`, and `cobol-fines`, plus 3 negative regression controls.

| Provider | Schema valid | Compile | Generated tests | Fines parity | Citation precision | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Ollama `granite3.2:2b` | 100% | 100% | 100% | 100% (28 cases each) | 0.85 on full run | 40/40 valid, 0 model validation failures, 842.264 s; negatives skipped |
| `extractive-baseline` (non-LLM) | 100% | 100% | 100% | 100% | 0.70 (140/200) | Caught 3/3 negative controls; CI sanity check |

The 181-chunk index change came after the full Ollama run; citation precision on that index was measured on baseline and CI runs only. watsonx.ai was not run live. Citation precision uses labels from the eval task file.

## CI/CD and DevSecOps

GitHub Actions CI/CD is green on public `main`:

- Security: Gitleaks secret scan, Trivy filesystem scan (SARIF upload), CycloneDX SBOM, plus dependency review on PRs
- CodeQL for Java, Python, and JavaScript/TypeScript
- Java services, Python AI service, frontend unit/build
- Frontend E2E with the Docker Compose stack
- Parity and migration reconciliation with Docker Compose
- AI evaluation subset

Local security scans after the Spring Boot 4.2.1 upgrade:

- Trivy fs: 0 unique vulnerability IDs in modern services; 24 in the legacy monolith (13 HIGH, 10 MEDIUM, 1 LOW, 0 CRITICAL)
- 0 secrets, 0 HIGH misconfig findings
- Gitleaks 0 findings
- CycloneDX SBOM: 1,507 components

Container images are not scanned or signed, and the deploy workflow has not been run.

## Platform checks

- Helm: 1 shared library chart + 7 component charts + umbrella; `helm lint --strict` and `helm template` pass; umbrella renders 34 resources.
- Terraform: `fmt -check` and `validate` pass for dev and staging; no `terraform apply`.
- Docker Compose: `config -q` passes; full stack builds and runs in CI for parity and E2E jobs.
- actionlint: 0 findings.

## Reproduce

```powershell
mvn -q -f services/pom.xml verify
.\.venv\Scripts\python.exe scripts\legacy\run_golden.py --target legacy
.\.venv\Scripts\python.exe scripts\parity\run_parity.py
.\.venv\Scripts\python.exe scripts\parity\run_parallel_gateway.py
.\.venv\Scripts\python.exe scripts\migrate\run_reconciliation.py
.\.venv\Scripts\python.exe scripts\e2e\event_flow_check.py
.\.venv\Scripts\python.exe scripts\load\run_load.py
.\.venv\Scripts\python.exe scripts\resilience\run_resilience.py
.\.venv\Scripts\python.exe scripts\eval\run_eval.py --provider extractive-baseline --subset 12
npx playwright test --config playwright.config.ts --grep-invert @ai
```
