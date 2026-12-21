CREATE SEQUENCE loan_id_seq START WITH 1122 INCREMENT BY 1;

CREATE TABLE members (
    member_id  INTEGER PRIMARY KEY,
    full_name  VARCHAR(160) NOT NULL,
    email      VARCHAR(200) NOT NULL UNIQUE,
    status     VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    joined_on  DATE NOT NULL
);

CREATE TABLE loans (
    loan_id         INTEGER PRIMARY KEY DEFAULT nextval('loan_id_seq'),
    member_id       INTEGER NOT NULL REFERENCES members(member_id),
    book_id         INTEGER NOT NULL,
    book_title      VARCHAR(200) NOT NULL,
    checked_out_at  DATE NOT NULL,
    due_at          DATE NOT NULL,
    returned_at     DATE,
    renewal_count   INTEGER NOT NULL DEFAULT 0 CHECK (renewal_count >= 0),
    status          VARCHAR(16) NOT NULL CHECK (status IN ('ACTIVE', 'RETURNED')),
    CHECK ((status = 'RETURNED' AND returned_at IS NOT NULL) OR (status = 'ACTIVE' AND returned_at IS NULL))
);

ALTER SEQUENCE loan_id_seq OWNED BY loans.loan_id;

CREATE INDEX idx_loans_member_status ON loans(member_id, status);
CREATE INDEX idx_loans_status_due ON loans(status, due_at);
CREATE UNIQUE INDEX uq_loans_active_member_book ON loans(member_id, book_id) WHERE status = 'ACTIVE';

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

CREATE INDEX idx_outbox_unpublished ON outbox_events(created_at) WHERE published_at IS NULL;
