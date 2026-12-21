# Architecture

Services are split by domain and own their data. The gateway can route catalog, circulation, and fines to the legacy monolith or modern service; notifications and AI are modern-only.

## Services and data

| Domain | Service | Store | Notes |
| --- | --- | --- | --- |
| Catalog | `catalog-service` | Postgres `catalog_db` | books, search, pagination; Flyway migrations |
| Circulation | `circulation-service` | Postgres `circulation_db` | members, loans, idempotency keys, outbox |
| Fines | `fines-service` | Postgres `fines_db` | fines, loan projection, processed events, outbox |
| Notifications / audit | `notification-service` | Cloudant `library_notifications`, `library_audit` (MongoDB fallback) | consumes loan/fine events, dedupes by event id, appends audit docs |
| AI | `ai-modernization-service` | Postgres `ai_db` + local FAISS index | artifacts, human decisions, evaluation report |
| Legacy | `legacy-monolith` | Postgres `legacy_db` | Java 11 Servlet/JDBC; golden baseline and fallback target |

Money is stored as integer cents everywhere. Java services use controller -> service -> repository layering, DTOs, Java records, and domain-owned schemas.

## Strangler gateway

`api-gateway` is a Spring Cloud Gateway app and the only public API entry point (`/api/v1/**`).

- Validates Keycloak JWTs and applies coarse role checks (`LIBRARIAN` / `MEMBER`).
- Adds correlation IDs, returns RFC 7807 `application/problem+json` errors, and rate limits requests. The rate limiter is in-memory, so limits apply per instance.
- Routes each domain with `STRANGLER_CATALOG_MODE`, `STRANGLER_CIRCULATION_MODE`, and `STRANGLER_FINES_MODE` set to `legacy`, `modern`, `parallel`, or `canary`.
- In `parallel` mode it calls both the legacy monolith and the modern service, returns the modern response, and records diffs for comparison. The diff buffer is also in-memory.
- Rolling back a domain is a gateway mode change. Database recovery is handled separately.

The parallel-run harness runs 65 scenarios through the gateway and compares 75 responses against golden expectations; all 75 matched.

## Data and migration

Each modern service owns its database and runs its own Flyway migrations. Migration reads the legacy shared schema. Modern services don't share it.

- The migration script upserts into the service databases and copies `legacy_audit` rows into `library_audit`. Running it again gives the same row counts and checksums.
- The reconciliation script compares every table and the audit documents against the legacy source, with checksums and per-row mismatch samples.
- A separate parity runner executes 75 golden scenarios (65 Java/API, 10 COBOL) against the modern services and checks exact JSON bodies, status codes, error codes, and fine calculations.

## Cloudant adapter

`notification-service` has one `DocumentStore` interface with two adapters: MongoDB and Cloudant.

Cloudant specifics:

- Notifications are mutable. Updates send `If-Match` with the current `_rev`; a stale revision returns 409 `REVISION_CONFLICT`.
- Audit documents are append-only and created without `_rev`. A duplicate create returns 409, which the service treats as already stored.
- Event idempotency markers are stored as `processed_event` docs in `library_notifications`. Consumers check the marker before applying an event and again on conflict, so at-least-once Kafka delivery does not create duplicate notifications or audits.
- The adapter ensures two Cloudant Query indexes on startup: `(type, createdAt)` and `(type, memberId, createdAt)`. Without them `_find` with a sort returns `no_usable_index`.
- Auth precedence: `CLOUDANT_AUTH_HEADER`, then `CLOUDANT_APIKEY` exchanged at IBM IAM with automatic refresh, then a static `CLOUDANT_BEARER_TOKEN`. The service reads these from environment variables and does not write their values to logs.
- Cloudant Lite can return 429 under short request bursts. The Java adapter and Python helper retry with exponential backoff and honor `Retry-After`.

The MongoDB adapter keeps the same logical shape for local dev: same databases, same `_rev` string behavior, append-only audit semantics. Revision format and HTTP behavior differ from Cloudant.

## Events

`circulation-service` and `fines-service` write domain rows and outbox rows in the same transaction. A background publisher sends pending outbox rows to Kafka.

Topics: `loan-events`, `fine-events`, `notification-events`, `dead-letter-events`.

- `fines-service` consumes loan events idempotently and updates `loan_projection`.
- `notification-service` consumes loan and fine events, writes notification + audit documents, marks the event processed, then publishes `NotificationCreated` on `notification-events` as a best-effort side effect.
- A `DefaultErrorHandler` routes failing records to the dead-letter topic after retries. Unit tests cover the handler; it has not been tested against a live broker failure.
- When Kafka is down during checkout, the request still returns 201 and outbox rows are published once the broker is back.

## Auth

Keycloak 26.4 realm `library`, public client `library-web`, roles `LIBRARIAN` and `MEMBER`. The React SPA uses OIDC Authorization Code + PKCE.

The gateway and each Java service validate JWTs as resource servers. Members are scoped to `/api/v1/notifications/me` and their own loans/fines by claims; librarians get the staff operations. The checked-in realm and demo accounts are local development defaults.

## AI modernization assistant

A Python 3.13 FastAPI service exposes four draft generators and an artifact workflow:

- `assessment`
- `openapi`
- `java-scaffold`
- `cobol-fines`

Retrieval chunks legacy Java, COBOL/copybooks, SQL schema, OpenAPI specs, and ADR/legacy-rule notes when present, keeping file paths and line ranges. The local vector index is FAISS over deterministic hashed token vectors with lexical overlap.

Providers behind one interface:

| Provider | Status | Notes |
| --- | --- | --- |
| `watsonx` | Implemented, not run live | IBM IAM token exchange + REST text generation; needs watsonx API key and project ID |
| `ollama` | Run locally | `granite3.2:2b`, structured JSON output, temperature 0, seed 42 |
| `extractive-baseline` | CI/deterministic baseline | Non-LLM; returns deterministic JSON; used for CI sanity checks |

Generated artifacts start as `DRAFT`. Approving or rejecting requires a reviewer note and records the reviewer and timestamp. A second decision returns 409. No generated artifact is merged or applied automatically. Validation checks JSON schema, OpenAPI path overlap, generated Java compile + tests, and COBOL fines parity against golden cases.

## Why these choices

- **Strangler routing.** Each legacy-backed domain stays routable to the legacy monolith, and parallel mode compares responses before traffic moves. A modular monolith would be simpler for a small client; the split is deliberate to demonstrate the strangler facade, service-owned data, and event flows in a small reproducible estate.
- **Relational for loans/fines, documents for notifications/audit.** Money and loan rules want transactions and constraints. Notification history and audit entries are natural documents and benefit from Cloudant revisions.
- **Transactional outbox instead of dual writes.** Writing the domain row and the event row in one transaction prevents lost or phantom events. Consumers still have to be idempotent because Kafka delivery is at least once.
- **Human approval for AI output.** Generated code needs a reviewer check before use. Citations, validators, and a recorded reviewer decision make that check explicit.

## Known rough edges

- Rate limiting and parallel-run diff storage are in-memory and single-instance.
- Cloudant mode creates its query indexes on startup; there is no separate schema migration step.
- The AI evaluation covers 40 tasks written for this repo, and citation precision is self-labeled. Retrieval changed after the full Ollama run, so citation precision on the final 181-chunk index comes from the baseline and CI runs only.
- The legacy monolith carries 24 accepted dependency findings. The modern services were upgraded to Spring Boot 4.2.1 / Spring Cloud 2026.0.1 to clear modern-service findings.
