TRUNCATE TABLE books;
INSERT INTO books (book_id, isbn, title, author, published_year, copies_total, copies_available) VALUES
  (1, '9780555010013', 'Modernization Patterns for Library Systems', 'Avery Chen', 2021, 3, 3),
  (2, '9780555010020', 'Cloud Native Archival Practices', 'Priya Raman', 2022, 2, 1),
  (3, '9780555010037', 'The Quiet Catalog', 'Morgan Ellis', 2019, 2, 2),
  (4, '9780555010044', 'Data Modeling for Collections', 'Avery Chen', 2020, 1, 1),
  (5, '9780555010051', 'Service Design in Academic Libraries', 'Jordan Patel', 2023, 4, 0);
