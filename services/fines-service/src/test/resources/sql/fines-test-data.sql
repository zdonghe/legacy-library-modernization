TRUNCATE TABLE idempotency_keys, outbox_events, processed_events, fines, loan_projection RESTART IDENTITY CASCADE;

INSERT INTO loan_projection (loan_id, member_id, book_id, book_title, checked_out_at, due_at, returned_at, renewal_count, status) VALUES
  (1003, 6, 8, 'Reference Desk Reimagined', DATE '2020-02-20', DATE '2020-03-05', NULL, 0, 'ACTIVE'),
  (1005, 7, 10, 'Metadata for Shared Collections', DATE '2020-03-11', DATE '2020-03-25', NULL, 0, 'ACTIVE'),
  (1009, 9, 14, 'Discovery Layers Explained', DATE '2020-03-01', DATE '2020-03-15', NULL, 0, 'ACTIVE'),
  (1011, 10, 16, 'Library Data Ethics', DATE '2020-02-29', DATE '2020-03-14', NULL, 0, 'ACTIVE'),
  (1013, 11, 18, 'Serials Management Today', DATE '2020-01-20', DATE '2020-02-03', NULL, 0, 'ACTIVE'),
  (1014, 11, 19, 'Reference Services by Design', DATE '2020-02-16', DATE '2020-03-01', NULL, 0, 'ACTIVE'),
  (1015, 11, 20, 'Digital Preservation Playbook', DATE '2020-03-14', DATE '2020-03-28', NULL, 0, 'ACTIVE'),
  (1016, 12, 21, 'Collections in Transition', DATE '2020-02-25', DATE '2020-03-10', NULL, 0, 'ACTIVE'),
  (1017, 12, 22, 'The Accessible Library', DATE '2020-03-13', DATE '2020-03-27', NULL, 1, 'ACTIVE'),
  (1018, 12, 23, 'Search Relevance for Archives', DATE '2020-03-12', DATE '2020-03-26', NULL, 0, 'ACTIVE'),
  (1062, 4, 9, 'Preserving Digital Newspapers', DATE '2020-01-05', DATE '2020-01-19', DATE '2020-01-10', 1, 'RETURNED');

-- Historical fines as of 2020-03-10 exactly match the projected overdue loans for that date.
INSERT INTO fines (loan_id, member_id, book_id, days_overdue, fine_cents, as_of_date) VALUES
  (1003, 6, 8, 5, 250, DATE '2020-03-10'),
  (1013, 11, 18, 36, 1800, DATE '2020-03-10'),
  (1014, 11, 19, 9, 450, DATE '2020-03-10');
