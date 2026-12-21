CREATE TABLE books (
    book_id          INTEGER PRIMARY KEY,
    isbn             VARCHAR(20) NOT NULL UNIQUE,
    title            VARCHAR(200) NOT NULL,
    author           VARCHAR(160) NOT NULL,
    published_year   INTEGER NOT NULL,
    copies_total     INTEGER NOT NULL CHECK (copies_total >= 1),
    copies_available INTEGER NOT NULL CHECK (copies_available >= 0 AND copies_available <= copies_total)
);

CREATE INDEX idx_books_title_lower ON books (LOWER(title));
CREATE INDEX idx_books_author_lower ON books (LOWER(author));
