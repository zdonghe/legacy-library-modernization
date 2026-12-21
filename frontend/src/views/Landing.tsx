interface LandingProps {
  onSignIn: () => void;
}

export function Landing({ onSignIn }: LandingProps) {
  return (
    <div className="landing">
      <header className="landing-header">
        <p className="brand-kicker">Fictional University Library · Legacy Modernization Program</p>
        <h1>One library, modernized without stopping the shelves.</h1>
        <p className="landing-lede">
          This portal demonstrates an end-to-end modernization of a fictional library&apos;s Java monolith and COBOL fines
          batch into secured REST services, event-driven notifications, and a human-reviewed AI modernization assistant.
          Sign in with a local Keycloak librarian or member account to explore catalog, circulation, fines, notifications,
          and cited AI drafts.
        </p>
        <div className="landing-actions">
          <button type="button" className="button button-primary button-large" onClick={onSignIn}>
            Sign in with Keycloak
          </button>
          <span className="landing-note">OIDC authorization code flow with PKCE · local demo identity provider</span>
        </div>
      </header>

      <section className="landing-grid" aria-label="Program highlights">
        <article className="card">
          <h2>Strangler modernization</h2>
          <p>
            Legacy monolith and GnuCOBOL fines batch stay runnable while Spring Boot services take over route by route
            with 75 deterministic parity scenarios.
          </p>
        </article>
        <article className="card">
          <h2>Event-driven and observable</h2>
          <p>
            Transactional outbox to Kafka, idempotent consumers, Cloudant-compatible document history, OpenTelemetry
            traces, Prometheus metrics, and SLO dashboards.
          </p>
        </article>
        <article className="card">
          <h2>AI with human review</h2>
          <p>
            Cited modernization drafts from a RAG assistant are validated, stored as drafts, and require an explicit
            approve or reject decision with a reviewer note.
          </p>
        </article>
      </section>

      <section className="demo-accounts" aria-labelledby="demo-accounts-heading">
        <h2 id="demo-accounts-heading">Local demo accounts (fictional)</h2>
        <p>
          These credentials exist only in the local Keycloak realm <code>library</code> and are documented in{' '}
          <code>.env.example</code>.
        </p>
        <dl>
          <div>
            <dt>Librarian</dt>
            <dd>
              <code>librarian-001</code> / <code>library-librarian-dev</code>
            </dd>
          </div>
          <div>
            <dt>Member</dt>
            <dd>
              <code>member-001</code> / <code>library-member-dev</code> (members 001–030 exist)
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
