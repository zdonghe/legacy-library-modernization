import { useEffect, useState, type FormEvent } from 'react';
import { api, errorMessage } from '../api';
import type { Book, Paged } from '../types';

interface CatalogViewProps {
  token: string;
  isLibrarian: boolean;
}

const PAGE_SIZE = 5;

export function CatalogView({ token, isLibrarian }: CatalogViewProps) {
  const [q, setQ] = useState('');
  const [field, setField] = useState('all');
  const [page, setPage] = useState(0);
  const [data, setData] = useState<Paged<Book> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [checkoutBook, setCheckoutBook] = useState<Book | null>(null);
  const [checkoutMemberId, setCheckoutMemberId] = useState('1');
  const [checkoutAsOf, setCheckoutAsOf] = useState('2020-03-15');
  const [checkoutBusy, setCheckoutBusy] = useState(false);
  const [checkoutError, setCheckoutError] = useState<string | null>(null);

  async function runSearch(nextPage: number, searchQ: string, searchField: string) {
    setLoading(true);
    setError(null);
    try {
      const result = await api.searchBooks(token, searchQ, searchField, nextPage, PAGE_SIZE);
      setData(result);
      setPage(nextPage);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    api
      .searchBooks(token, '', 'all', 0, PAGE_SIZE)
      .then((result) => {
        if (!cancelled) {
          setData(result);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(errorMessage(err));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void runSearch(0, q, field);
  }

  async function handleCheckoutSubmit(event: FormEvent) {
    event.preventDefault();
    if (!checkoutBook) {
      return;
    }
    const memberId = Number(checkoutMemberId);
    if (!Number.isInteger(memberId) || memberId <= 0) {
      setCheckoutError('Enter a positive integer member id.');
      return;
    }
    setCheckoutBusy(true);
    setCheckoutError(null);
    try {
      const loan = await api.checkout(
        token,
        { memberId, bookId: checkoutBook.id, asOf: checkoutAsOf },
        api.newIdempotencyKey('ui-catalog-checkout'),
      );
      setStatus(
        `Checked out "${loan.bookTitle}" to member ${loan.memberId} (loan #${loan.id}, due ${loan.dueAt}).`,
      );
      setCheckoutBook(null);
      await runSearch(page, q, field);
    } catch (err) {
      setCheckoutError(errorMessage(err));
    } finally {
      setCheckoutBusy(false);
    }
  }

  const start = data && data.totalItems > 0 ? data.page * data.size + 1 : 0;
  const end = data ? Math.min((data.page + 1) * data.size, data.totalItems) : 0;

  return (
    <section aria-labelledby="catalog-heading" className="view">
      <div className="view-header">
        <div>
          <p className="eyebrow">Catalog service · PostgreSQL catalog_db</p>
          <h2 id="catalog-heading">Catalog search</h2>
          <p className="view-lede">Search fictional library holdings by title, author or ISBN and check live copy availability.</p>
        </div>
      </div>

      <form className="search-form card" onSubmit={handleSubmit} role="search" aria-label="Catalog search">
        <div className="field field-grow">
          <label htmlFor="catalog-q">Search text</label>
          <input
            id="catalog-q"
            type="search"
            value={q}
            placeholder="e.g. Modernization, Avery Chen, or an ISBN"
            onChange={(event) => setQ(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="catalog-field">Search field</label>
          <select id="catalog-field" value={field} onChange={(event) => setField(event.target.value)}>
            <option value="all">All fields</option>
            <option value="title">Title</option>
            <option value="author">Author</option>
            <option value="isbn">ISBN</option>
          </select>
        </div>
        <button type="submit" className="button button-primary" disabled={loading}>
          {loading ? 'Searching…' : 'Search catalog'}
        </button>
      </form>

      {status && (
        <p className="alert alert-success" role="status">
          {status}
        </p>
      )}
      {error && (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      )}

      <div className="card table-card">
        {loading && <p role="status">Loading catalog…</p>}
        {!loading && data && data.items.length === 0 && (
          <p className="empty-state">No books matched this search. Try a different term or field.</p>
        )}
        {!loading && data && data.items.length > 0 && (
          <>
            <div className="table-scroll">
              <table>
                <caption>
                  Catalog results {start}–{end} of {data.totalItems}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Title</th>
                    <th scope="col">Author</th>
                    <th scope="col">ISBN</th>
                    <th scope="col">Availability</th>
                    {isLibrarian && <th scope="col">Action</th>}
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((book) => (
                    <tr key={book.id}>
                      <td>
                        <strong>{book.title}</strong>
                        <div className="muted small">
                          Book #{book.id} · {book.publishedYear}
                        </div>
                      </td>
                      <td>{book.author}</td>
                      <td className="mono">{book.isbn}</td>
                      <td>
                        <span className={book.copiesAvailable > 0 ? 'badge badge-success' : 'badge badge-danger'}>
                          {book.copiesAvailable > 0
                            ? `${book.copiesAvailable} of ${book.copiesTotal} available`
                            : 'No copies available'}
                        </span>
                      </td>
                      {isLibrarian && (
                        <td>
                          <button
                            type="button"
                            className="button button-secondary button-small"
                            disabled={book.copiesAvailable <= 0}
                            onClick={() => {
                              setCheckoutBook(book);
                              setCheckoutError(null);
                              setCheckoutMemberId('1');
                              setCheckoutAsOf('2020-03-15');
                            }}
                          >
                            Checkout
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="pagination" aria-label="Catalog pagination">
              <button
                type="button"
                className="button button-secondary button-small"
                disabled={page <= 0 || loading}
                onClick={() => void runSearch(page - 1, q, field)}
              >
                Previous page
              </button>
              <span aria-live="polite">
                Page {page + 1} of {Math.max(1, data.totalPages)}
              </span>
              <button
                type="button"
                className="button button-secondary button-small"
                disabled={page + 1 >= data.totalPages || loading}
                onClick={() => void runSearch(page + 1, q, field)}
              >
                Next page
              </button>
            </div>
          </>
        )}
      </div>

      {checkoutBook && (
        <div className="modal-backdrop">
          <div className="modal card" role="dialog" aria-modal="true" aria-labelledby="catalog-checkout-title">
            <h3 id="catalog-checkout-title">Check out book</h3>
            <p>
              <strong>{checkoutBook.title}</strong> · {checkoutBook.copiesAvailable} available
            </p>
            <form onSubmit={handleCheckoutSubmit} className="form-stack">
              <div className="field">
                <label htmlFor="catalog-checkout-member">Member id</label>
                <input
                  id="catalog-checkout-member"
                  type="number"
                  min={1}
                  required
                  value={checkoutMemberId}
                  onChange={(event) => setCheckoutMemberId(event.target.value)}
                />
                <span className="hint">Seed members: 1 (no loans), 2 (four loans), 3 (limit reached).</span>
              </div>
              <div className="field">
                <label htmlFor="catalog-checkout-date">Business date (as-of)</label>
                <input
                  id="catalog-checkout-date"
                  type="date"
                  required
                  value={checkoutAsOf}
                  onChange={(event) => setCheckoutAsOf(event.target.value)}
                />
              </div>
              {checkoutError && (
                <p className="alert alert-error" role="alert">
                  {checkoutError}
                </p>
              )}
              <div className="modal-actions">
                <button type="button" className="button button-secondary" onClick={() => setCheckoutBook(null)} disabled={checkoutBusy}>
                  Cancel
                </button>
                <button type="submit" className="button button-primary" disabled={checkoutBusy}>
                  {checkoutBusy ? 'Checking out…' : 'Confirm checkout'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}
