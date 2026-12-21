-- Legacy shared schema: one database, no service boundaries, no ownership boundaries.
-- Deliberate legacy design: every workflow reads/writes the same five tables.
DROP TABLE IF EXISTS fines CASCADE;
DROP TABLE IF EXISTS legacy_audit CASCADE;
DROP TABLE IF EXISTS loans CASCADE;
DROP TABLE IF EXISTS members CASCADE;
DROP TABLE IF EXISTS books CASCADE;

CREATE TABLE books (
    book_id          INTEGER PRIMARY KEY,
    isbn             VARCHAR(20) NOT NULL UNIQUE,
    title            VARCHAR(200) NOT NULL,
    author           VARCHAR(160) NOT NULL,
    published_year   INTEGER NOT NULL,
    copies_total     INTEGER NOT NULL CHECK (copies_total >= 1),
    copies_available INTEGER NOT NULL CHECK (copies_available >= 0)
);

CREATE TABLE members (
    member_id  INTEGER PRIMARY KEY,
    full_name  VARCHAR(160) NOT NULL,
    email      VARCHAR(200) NOT NULL UNIQUE,
    status     VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    joined_on  DATE NOT NULL
);

CREATE TABLE loans (
    loan_id         INTEGER PRIMARY KEY,
    member_id       INTEGER NOT NULL REFERENCES members(member_id),
    book_id         INTEGER NOT NULL REFERENCES books(book_id),
    checked_out_at  DATE NOT NULL,
    due_at          DATE NOT NULL,
    returned_at     DATE,
    renewal_count   INTEGER NOT NULL DEFAULT 0 CHECK (renewal_count >= 0),
    status          VARCHAR(16) NOT NULL CHECK (status IN ('ACTIVE', 'RETURNED')),
    CHECK ((status = 'RETURNED' AND returned_at IS NOT NULL) OR (status = 'ACTIVE' AND returned_at IS NULL))
);

CREATE INDEX idx_loans_member_status ON loans(member_id, status);
CREATE INDEX idx_loans_status_due ON loans(status, due_at);

CREATE TABLE fines (
    fine_id      SERIAL PRIMARY KEY,
    loan_id      INTEGER NOT NULL REFERENCES loans(loan_id),
    member_id    INTEGER NOT NULL REFERENCES members(member_id),
    book_id      INTEGER NOT NULL REFERENCES books(book_id),
    days_overdue INTEGER NOT NULL CHECK (days_overdue >= 0),
    fine_cents   INTEGER NOT NULL CHECK (fine_cents >= 0),
    as_of_date   DATE NOT NULL,
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_fines_loan_asof UNIQUE (loan_id, as_of_date)
);

CREATE TABLE legacy_audit (
    audit_id    SERIAL PRIMARY KEY,
    event_type  VARCHAR(40) NOT NULL,
    entity_id   VARCHAR(40) NOT NULL,
    member_id   INTEGER,
    message     TEXT NOT NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
