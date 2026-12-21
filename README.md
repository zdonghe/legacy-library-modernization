# Library Application Modernization

A solo proof-of-concept that moves a small fictional university library off a Java 11 Servlet/JDBC monolith and a GnuCOBOL fines batch, onto Java 21 Spring Boot REST services behind a Spring Cloud Gateway.

The modern side has a React 19 + TypeScript/JavaScript UI with Keycloak OIDC roles, service-owned PostgreSQL (SQL) databases with Flyway, Kafka transactional-outbox events, notification and audit documents in a NoSQL document store through an IBM Cloudant adapter (verified live against Cloudant Lite; MongoDB fallback locally), and a Python FastAPI assistant that drafts modernization work with file/line citations and requires human approval.

## What's in the repo

- `legacy/` - the Java 11 monolith, GnuCOBOL fines batch, schema/seed, and 75 golden scenarios.
- `services/` - the Spring Boot 4.2.1 services (`api-gateway`, `catalog-service`, `circulation-service`, `fines-service`, `notification-service`) and the Python FastAPI `ai-modernization-service`.
- `frontend/` - React 19 and TypeScript/JavaScript UI.
- `contracts/` - OpenAPI 3.1 specs, Pact contracts, and event JSON Schemas.
- `platform/` - Helm charts for Kubernetes/OpenShift (lint/template pass, 34 resources rendered), Terraform modules (fmt/validate pass for dev/staging), and observability configs.
- `scripts/` - parity, migration, event-flow, load, resilience, and evaluation tooling.
- `tests/` - Playwright E2E and accessibility specs, and AI evaluation tasks.
- `docs/` - architecture, results, and security notes.

## How it works

```text
Browser (React + Keycloak OIDC)
  |
  v
api-gateway :8080   JWT, coarse RBAC, rate limit, correlation IDs, strangler routing
  |--> catalog-service :8081 -------> catalog_db (Postgres)
  |--> circulation-service :8082 ---> circulation_db (Postgres) --> outbox --> Kafka
  |--> fines-service :8083 ---------> fines_db (Postgres) <------ Kafka
  |--> notification-service :8084 --> library_notifications + library_audit (Cloudant; MongoDB fallback) <-- Kafka
  |--> ai-modernization-service :8085 --> ai_db + FAISS index + LLM provider
  `--> legacy-monolith :8088 (Java 11; used for legacy, canary, and parallel modes)

Kafka topics: loan-events, fine-events, notification-events, dead-letter-events
```

The gateway is the only browser-facing API at `/api/v1/**`. Catalog, circulation, and fines routes each switch between `legacy`, `modern`, `parallel`, and `canary` with environment variables. Notifications and AI are modern-only.

More detail: [docs/architecture.md](docs/architecture.md).

## Results

- Golden baseline and modern parity pass 75/75 scenarios (65 Java/API, 10 COBOL).
- Parallel gateway comparison: 65 scenarios, 75 responses, 0 mismatches.
- Data migration: 327 records/documents, 0 reconciliation mismatches, identical second run.
- Live IBM Cloudant Lite: 7 notifications and 7 audit documents; Kafka replay left counts at 7/7; read-state update passed through `_rev`.
- Tests: 119 Java, 9 Python, 20 frontend unit, 8 Playwright E2E with axe; 35 OpenAPI operations; 9/9 Pact consumer and 9/9 provider checks.
- GitHub Actions CI/CD green on `main`: Java, Python, frontend/E2E on Docker Compose, parity/migration, CodeQL, Gitleaks, Trivy filesystem scan, CycloneDX SBOM, and dependency review.

Full numbers and commands: [docs/results.md](docs/results.md).

## Ports

| Piece | Port |
| --- | --- |
| Frontend dev server | 5173 |
| API gateway | 8080 |
| Catalog service | 8081 |
| Circulation service | 8082 |
| Fines service | 8083 |
| Notification service | 8084 |
| AI modernization service | 8085 |
| Legacy monolith | 8088 |
| Keycloak | 8090 |
| Prometheus | 9090 |
| Grafana | 3000 |
| Ollama | 11434 |

## Run it

### Docker Compose

```bash
docker compose up -d --build
curl -fsS http://localhost:8080/actuator/health
```

The Compose stack builds and runs in GitHub Actions for the parity and frontend E2E jobs.

### Native stack (Windows authoring setup)

Needs JDK 21, Maven 3.9, Python 3.13, Node 25, and local tools for PostgreSQL 17.6, Kafka 3.9, MongoDB 7.0, and Keycloak 26.4. Point the stack manager at the tool cache and Kafka install:

```powershell
$env:LIBRARY_TOOLS_DIR = 'C:\path\to\tools'
$env:LIBRARY_KAFKA_HOME = 'C:\k\kafka'
$env:AI_PROVIDER = 'extractive-baseline'   # or 'ollama' for local Granite
.\.venv\Scripts\python.exe scripts\dev\stack.py start-all
.\.venv\Scripts\python.exe scripts\dev\stack.py status
```

Then start the frontend:

```powershell
cd frontend
npm run dev
```

### Cloudant mode

By default `notification-service` uses MongoDB. To use IBM Cloudant instead:

```powershell
$env:DOCUMENT_STORE_MODE = 'cloudant'
$env:CLOUDANT_URL = 'https://<instance>.cloudantnosqldb.appdomain.cloud'
$env:CLOUDANT_APIKEY = '<iam api key>'
```

The service exchanges `CLOUDANT_APIKEY` for an IBM IAM bearer token and refreshes it before expiry. `CLOUDANT_BEARER_TOKEN` and `CLOUDANT_AUTH_HEADER` are fallbacks. It creates the two query indexes it needs on startup and retries Cloudant Lite 429 responses with bounded backoff.

## Limitations

- No OpenShift or Kubernetes application deployment was run. IBM Cloudant Lite was validated live as a managed NoSQL service; the services run locally. Helm and Terraform checks pass locally; no apply.
- No live IBM Event Streams or Instana. The watsonx.ai provider is implemented behind the adapter interface but was not run live; local Ollama Granite was used instead.
- The deploy workflow has not been run, and no container image push or scan has been done.
- No peer interviews or usability sessions were run. No narrated demo video.
- The legacy monolith has 24 accepted dependency findings and no tests.
- AI evaluation covers 40 tasks written for this repo with a small local model.

Security notes: [docs/security.md](docs/security.md).

## License

MIT - see [LICENSE](LICENSE).
