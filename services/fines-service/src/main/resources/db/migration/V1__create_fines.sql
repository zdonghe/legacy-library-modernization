CREATE TABLE fines (
    fine_id      SERIAL PRIMARY KEY,
    loan_id      INTEGER NOT NULL,
    member_id    INTEGER NOT NULL,
    book_id      INTEGER NOT NULL,
    days_overdue INTEGER NOT NULL CHECK (days_overdue >= 0),
    fine_cents   INTEGER NOT NULL CHECK (fine_cents >= 0 AND fine_cents <= 2000),
    as_of_date   DATE NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_fines_loan_asof UNIQUE (loan_id, as_of_date)
);

CREATE INDEX idx_fines_member ON fines(member_id, as_of_date, loan_id);
CREATE INDEX idx_fines_asof ON fines(as_of_date, loan_id);

CREATE TABLE loan_projection (
    loan_id        INTEGER PRIMARY KEY,
    member_id      INTEGER NOT NULL,
    book_id        INTEGER NOT NULL,
    book_title     VARCHAR(200) NOT NULL,
    checked_out_at DATE NOT NULL,
    due_at         DATE NOT NULL,
    returned_at    DATE,
    renewal_count  INTEGER NOT NULL DEFAULT 0,
    status         VARCHAR(16) NOT NULL,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_loan_projection_due ON loan_projection(status, due_at, loan_id);

CREATE TABLE processed_events (
    event_id       UUID PRIMARY KEY,
    consumer_group VARCHAR(100) NOT NULL,
    processed_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE idempotency_keys (
    idempotency_key  VARCHAR(128) PRIMARY KEY,
    operation        VARCHAR(64) NOT NULL,
    request_hash     VARCHAR(64) NOT NULL,
    response_status  INTEGER NOT NULL,
    response_body    TEXT NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE outbox_events (
    id              UUID PRIMARY KEY,
    aggregate_type  VARCHAR(64) NOT NULL,
    aggregate_id    VARCHAR(64) NOT NULL,
    event_type      VARCHAR(64) NOT NULL,
    topic           VARCHAR(128) NOT NULL,
    payload         TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at    TIMESTAMPTZ,
    attempts        INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX idx_fines_outbox_unpublished ON outbox_events(created_at) WHERE published_at IS NULL;
