TRUNCATE TABLE idempotency_keys, outbox_events, loans, members RESTART IDENTITY CASCADE;
ALTER SEQUENCE loan_id_seq RESTART WITH 1122;

INSERT INTO members (member_id, full_name, email, status, joined_on) VALUES
  (1, 'Maya Thompson', 'member001@example.test', 'ACTIVE', DATE '2019-09-01'),
  (2, 'Liam Okafor', 'member002@example.test', 'ACTIVE', DATE '2019-09-12'),
  (3, 'Sofia Martinez', 'member003@example.test', 'ACTIVE', DATE '2019-09-23'),
  (4, 'Ethan Park', 'member004@example.test', 'ACTIVE', DATE '2019-10-04'),
  (5, 'Zara Ahmed', 'member005@example.test', 'ACTIVE', DATE '2019-10-15'),
  (6, 'Noah Bennett', 'member006@example.test', 'ACTIVE', DATE '2019-10-26'),
  (7, 'Amara Singh', 'member007@example.test', 'ACTIVE', DATE '2019-11-06'),
  (8, 'Lucas Ferreira', 'member008@example.test', 'ACTIVE', DATE '2019-11-17'),
  (9, 'Chloe Dubois', 'member009@example.test', 'ACTIVE', DATE '2019-11-28'),
  (10, 'Owen Murphy', 'member010@example.test', 'ACTIVE', DATE '2019-12-09'),
  (11, 'Priya Shah', 'member011@example.test', 'ACTIVE', DATE '2019-12-20'),
  (12, 'Mateo Alvarez', 'member012@example.test', 'ACTIVE', DATE '2019-12-31');

INSERT INTO loans (loan_id, member_id, book_id, book_title, checked_out_at, due_at, returned_at, renewal_count, status) VALUES
  (1001, 4, 6, 'Legacy Systems Field Guide', DATE '2020-03-15', DATE '2020-03-29', NULL, 0, 'ACTIVE'),
  (1002, 4, 7, 'Events and Workflows in Libraries', DATE '2020-03-14', DATE '2020-03-28', NULL, 0, 'ACTIVE'),
  (1003, 6, 8, 'Reference Desk Reimagined', DATE '2020-02-20', DATE '2020-03-05', NULL, 0, 'ACTIVE'),
  (1004, 6, 9, 'Preserving Digital Newspapers', DATE '2020-03-14', DATE '2020-03-28', NULL, 0, 'ACTIVE'),
  (1005, 7, 10, 'Metadata for Shared Collections', DATE '2020-03-11', DATE '2020-03-25', NULL, 0, 'ACTIVE'),
  (1006, 7, 11, 'The Reading Room Ledger', DATE '2020-03-15', DATE '2020-03-29', NULL, 0, 'ACTIVE'),
  (1007, 8, 12, 'Scholarship in the Open', DATE '2020-03-11', DATE '2020-03-25', NULL, 1, 'ACTIVE'),
  (1008, 8, 13, 'Cataloging with Confidence', DATE '2020-03-13', DATE '2020-03-27', NULL, 0, 'ACTIVE'),
  (1009, 9, 14, 'Discovery Layers Explained', DATE '2020-03-01', DATE '2020-03-15', NULL, 0, 'ACTIVE'),
  (1010, 9, 15, 'Archival Storage Handbook', DATE '2020-03-12', DATE '2020-03-26', NULL, 0, 'ACTIVE'),
  (1011, 10, 16, 'Library Data Ethics', DATE '2020-02-29', DATE '2020-03-14', NULL, 0, 'ACTIVE'),
  (1012, 10, 17, 'Interlibrary Loan Patterns', DATE '2020-03-11', DATE '2020-03-25', NULL, 0, 'ACTIVE'),
  (1013, 11, 18, 'Serials Management Today', DATE '2020-01-20', DATE '2020-02-03', NULL, 0, 'ACTIVE'),
  (1014, 11, 19, 'Reference Services by Design', DATE '2020-02-16', DATE '2020-03-01', NULL, 0, 'ACTIVE'),
  (1015, 11, 20, 'Digital Preservation Playbook', DATE '2020-03-14', DATE '2020-03-28', NULL, 0, 'ACTIVE'),
  (1016, 12, 21, 'Collections in Transition', DATE '2020-02-25', DATE '2020-03-10', NULL, 0, 'ACTIVE'),
  (1017, 12, 22, 'The Accessible Library', DATE '2020-03-13', DATE '2020-03-27', NULL, 1, 'ACTIVE'),
  (1018, 12, 23, 'Search Relevance for Archives', DATE '2020-03-12', DATE '2020-03-26', NULL, 0, 'ACTIVE'),
  (1062, 4, 9, 'Preserving Digital Newspapers', DATE '2020-01-05', DATE '2020-01-19', DATE '2020-01-10', 1, 'RETURNED');

-- Member 2 already has 4 active loans; member 3 has 5 active loans.
INSERT INTO loans (loan_id, member_id, book_id, book_title, checked_out_at, due_at, returned_at, renewal_count, status) VALUES
  (1201, 2, 24, 'Research Data Stewardship', DATE '2020-03-10', DATE '2020-03-24', NULL, 0, 'ACTIVE'),
  (1202, 2, 25, 'Open Access Pathways', DATE '2020-03-10', DATE '2020-03-24', NULL, 0, 'ACTIVE'),
  (1203, 2, 26, 'Library Service Blueprints', DATE '2020-03-10', DATE '2020-03-24', NULL, 0, 'ACTIVE'),
  (1204, 2, 27, 'Records Retention Essentials', DATE '2020-03-10', DATE '2020-03-24', NULL, 0, 'ACTIVE'),
  (1205, 3, 28, 'Community Reading Programs', DATE '2020-03-10', DATE '2020-03-24', NULL, 0, 'ACTIVE'),
  (1206, 3, 29, 'Metadata Quality Metrics', DATE '2020-03-10', DATE '2020-03-24', NULL, 0, 'ACTIVE'),
  (1207, 3, 30, 'Acquisitions in Practice', DATE '2020-03-10', DATE '2020-03-24', NULL, 0, 'ACTIVE'),
  (1208, 3, 31, 'The Curated Shelf', DATE '2020-03-10', DATE '2020-03-24', NULL, 0, 'ACTIVE'),
  (1209, 3, 32, 'Foundations of Information Work', DATE '2020-03-10', DATE '2020-03-24', NULL, 0, 'ACTIVE');
