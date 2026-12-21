# Security notes

Controls in the project and the gaps that remain.

## Auth and access

- Keycloak 26.4 realm `library`, client `library-web`, roles `LIBRARIAN` and `MEMBER`.
- The SPA uses Authorization Code + PKCE. The gateway and every Java service validate JWTs as OAuth2 resource servers.
- Role checks happen at the gateway and again in services. Member endpoints are scoped to the caller's `memberId`; `/api/v1/notifications/me` only returns that member's notifications.
- Internal catalog reserve/release calls use the `X-Internal-Token` header (`INTERNAL_API_TOKEN`); the default value is a local dev placeholder.
- Local setup runs over HTTP and imports demo accounts from the Keycloak realm file. TLS, an external IdP, secret storage, and account lifecycle are not set up.

## Secrets

- `.env`, Terraform state, and runtime output are gitignored.
- Cloudant auth supports `CLOUDANT_APIKEY` (exchanged and refreshed at IBM IAM), `CLOUDANT_BEARER_TOKEN` as fallback, and an explicit `CLOUDANT_AUTH_HEADER` override. Values are not written to logs.
- Gitleaks runs locally and in GitHub Actions. Current result: 0 findings.
- `.gitleaks.toml` allowlists `.env.example`, the local Keycloak realm import, and `docs/evidence/`.

## Supply chain

- Modern services run Spring Boot 4.2.1 / Spring Cloud 2026.0.1 / Spring Framework 7.1.1, Spring Security 7.2.1, Tomcat 11.0.30, Netty 4.2.22, Jackson 3.1.9, Kafka client 4.4.0, Flyway 12.11.0. snappy-java 1.1.10.12 and lz4-java 1.16.0 are pinned above Boot-managed versions.
- The upgrade cleared all Trivy vulnerability IDs in the modern services. The legacy monolith keeps 24 accepted findings (13 HIGH, 10 MEDIUM, 1 LOW, 0 CRITICAL) until it is retired.
- Trivy filesystem scan and CycloneDX SBOM generation run in GitHub Actions. The Trivy workflow uploads SARIF and runs with `exit-code: 0`, so it reports findings instead of failing the job. Local SBOM has 1,507 components.
- CodeQL runs in GitHub Actions for Java, Python, and JavaScript/TypeScript.
- Dependency review runs on pull requests.
- Container images are not scanned or signed, and the deploy workflow has not been run.

## Data and API controls

- Service-owned Postgres databases with Flyway migrations. Modern services do not write to the legacy schema.
- Transactions and row locks for loan/fine operations. Money is stored in integer cents.
- `Idempotency-Key` on checkout, return, renew, and fine calculation; key reuse returns the stored response or 409 on body mismatch.
- Cloudant notifications use `_rev` optimistic locking (`If-Match`). Audit documents are create-only. Event consumers dedupe by event id using a processed-event marker; duplicate replay kept counts at 7/7.
- Errors use RFC 7807 `application/problem+json` and omit stack traces and internal messages.
- Pagination bounds are enforced (`page >= 0`, `1 <= size <= 50` on notification APIs).

## AI-specific controls

- Generated artifacts start as `DRAFT` and need an explicit `APPROVED` or `REJECTED` decision with a reviewer note and name. A second decision returns 409. No generated artifact is merged or applied automatically.
- Drafts carry file/line citations back to legacy source, schema, contracts, or notes.
- Validation checks JSON schema and OpenAPI overlap, generates and compiles Java, runs generated JUnit tests, and checks COBOL fines parity against golden cases.
- AI service auth can be disabled for local test runs with `AI_AUTH_DISABLED=true`.

## Known gaps

- No TLS, MFA, vault, mTLS, WAF, or shared rate-limit storage. Gateway rate limiting and parallel-run diff storage are in-memory, single-instance.
- The legacy monolith has no tests and 24 older dependency findings.
- No penetration test, container escape review, image scan, or supply-chain attestation.
- AI evaluation covers 40 tasks written for this repo with self-labeled citations; watsonx.ai was not run live.
- The Gitleaks allowlist is limited to `.env.example`, the local Keycloak realm import, and `docs/evidence/`.
