import { useState, type FormEvent } from 'react';
import { api, errorMessage } from '../api';
import type { Loan, Member } from '../types';

interface CirculationViewProps {
  token: string;
}

export function CirculationView({ token }: CirculationViewProps) {
  const [lookupId, setLookupId] = useState('1');
  const [asOf, setAsOf] = useState('2020-03-15');
  const [member, setMember] = useState<Member | null>(null);
  const [loans, setLoans] = useState<Loan[]>([]);
  const [memberLoading, setMemberLoading] = useState(false);
  const [memberError, setMemberError] = useState<string | null>(null);
  const [checkoutMemberId, setCheckoutMemberId] = useState('1');
  const [checkoutBookId, setCheckoutBookId] = useState('2');
  const [checkoutBusy, setCheckoutBusy] = useState(false);
  const [actionLoanId, setActionLoanId] = useState<number | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadMember(rawId: string) {
    const memberId = Number(rawId);
    if (!Number.isInteger(memberId) || memberId <= 0) {
      setMemberError('Enter a positive integer member id.');
      return;
    }
    setMemberLoading(true);
    setMemberError(null);
    try {
      const [memberResult, loanResult] = await Promise.all([
        api.getMember(token, memberId),
        api.getMemberLoans(token, memberId, 0, 20),
      ]);
      setMember(memberResult);
      setLoans(loanResult.items);
    } catch (err) {
      setMember(null);
      setLoans([]);
      setMemberError(errorMessage(err));
    } finally {
      setMemberLoading(false);
    }
  }

  function handleLookup(event: FormEvent) {
    event.preventDefault();
    void loadMember(lookupId);
  }

  async function handleCheckout(event: FormEvent) {
    event.preventDefault();
    const memberId = Number(checkoutMemberId);
    const bookId = Number(checkoutBookId);
    if (!Number.isInteger(memberId) || memberId <= 0 || !Number.isInteger(bookId) || bookId <= 0) {
      setError('Member id and book id must be positive integers.');
      return;
    }
    setCheckoutBusy(true);
    setError(null);
    setStatus(null);
    try {
      const loan = await api.checkout(
        token,
        { memberId, bookId, asOf },
        api.newIdempotencyKey('ui-circulation-checkout'),
      );
      setStatus(
        `Checked out "${loan.bookTitle}" to member ${loan.memberId}. Loan #${loan.id}, due ${loan.dueAt}.`,
      );
      setLookupId(String(memberId));
      await loadMember(String(memberId));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCheckoutBusy(false);
    }
  }

  async function handleLoanAction(kind: 'return' | 'renew', loan: Loan) {
    setActionLoanId(loan.id);
    setError(null);
    setStatus(null);
    try {
      const updated =
        kind === 'return'
          ? await api.returnLoan(token, loan.id, asOf, api.newIdempotencyKey('ui-return'))
          : await api.renewLoan(token, loan.id, asOf, api.newIdempotencyKey('ui-renew'));
      setStatus(
        kind === 'return'
          ? `Loan #${updated.id} returned on ${updated.returnedAt}. Copy availability restored.`
          : `Loan #${updated.id} renewed; new due date ${updated.dueAt} (renewals used: ${updated.renewalCount}).`,
      );
      await loadMember(String(updated.memberId));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setActionLoanId(null);
    }
  }

  return (
    <section aria-labelledby="circulation-heading" className="view">
      <div className="view-header">
        <div>
          <p className="eyebrow">Circulation service · idempotency + transactional outbox</p>
          <h2 id="circulation-heading">Circulation desk</h2>
          <p className="view-lede">
            Check out, return and renew with the legacy rules: 14-day loans, five active loans maximum, one renewal,
            no renewals for overdue or returned loans.
          </p>
        </div>
      </div>

      <div className="field-inline card">
        <div className="field">
          <label htmlFor="circulation-asof">Business date (as-of) for all actions</label>
          <input id="circulation-asof" type="date" value={asOf} onChange={(event) => setAsOf(event.target.value)} />
        </div>
        <p className="hint">Seed data is frozen around 2020-03-15 so outcomes are deterministic.</p>
      </div>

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

      <div className="two-column">
        <form className="card form-stack" onSubmit={handleLookup} aria-labelledby="member-lookup-heading">
          <h3 id="member-lookup-heading">Member lookup</h3>
          <div className="field">
            <label htmlFor="member-lookup-id">Member id</label>
            <input
              id="member-lookup-id"
              type="number"
              min={1}
              value={lookupId}
              onChange={(event) => setLookupId(event.target.value)}
            />
            <span className="hint">Try 1 (eligible), 3 (limit reached), 4 (duplicate book), 7 (renewable).</span>
          </div>
          <div>
            <button type="submit" className="button button-secondary" disabled={memberLoading}>
              {memberLoading ? 'Looking up…' : 'Look up member'}
            </button>
          </div>
          {memberError && (
            <p className="alert alert-error" role="alert">
              {memberError}
            </p>
          )}
          {member && (
            <div className="member-card" aria-live="polite">
              <h4>
                {member.name} <span className="muted">#{member.id}</span>
              </h4>
              <p className="muted small">{member.email}</p>
              <p>
                <span className={member.canBorrow ? 'badge badge-success' : 'badge badge-danger'}>
                  {member.activeLoanCount} of {member.activeLoanLimit} active loans
                </span>{' '}
                <span className="muted small">{member.canBorrow ? 'Can borrow' : 'Borrowing limit reached'}</span>
              </p>
            </div>
          )}
        </form>

        <form className="card form-stack" onSubmit={handleCheckout} aria-labelledby="checkout-heading">
          <h3 id="checkout-heading">Check out a book</h3>
          <div className="field-row">
            <div className="field">
              <label htmlFor="checkout-member">Member id</label>
              <input
                id="checkout-member"
                type="number"
                min={1}
                required
                value={checkoutMemberId}
                onChange={(event) => setCheckoutMemberId(event.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="checkout-book">Book id</label>
              <input
                id="checkout-book"
                type="number"
                min={1}
                required
                value={checkoutBookId}
                onChange={(event) => setCheckoutBookId(event.target.value)}
              />
            </div>
          </div>
          <p className="hint">
            Book 1 is available (3 copies). Book 8 has no available copies. Each submission sends a fresh
            Idempotency-Key; retries with the same key replay the original result.
          </p>
          <div>
            <button type="submit" className="button button-primary" disabled={checkoutBusy}>
              {checkoutBusy ? 'Checking out…' : 'Check out'}
            </button>
          </div>
        </form>
      </div>

      <div className="card table-card">
        <h3>Active loans {member ? `for ${member.name}` : ''}</h3>
        {!member && <p className="empty-state">Look up a member to see their active loans and return or renew them.</p>}
        {member && loans.length === 0 && <p className="empty-state">This member has no active loans.</p>}
        {member && loans.length > 0 && (
          <div className="table-scroll">
            <table>
              <caption>
                {loans.length} active loan{loans.length === 1 ? '' : 's'} for member {member.id}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Loan</th>
                  <th scope="col">Book</th>
                  <th scope="col">Checked out</th>
                  <th scope="col">Due</th>
                  <th scope="col">Renewals</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {loans.map((loan) => (
                  <tr key={loan.id}>
                    <td>#{loan.id}</td>
                    <td>{loan.bookTitle}</td>
                    <td>{loan.checkedOutAt}</td>
                    <td>{loan.dueAt}</td>
                    <td>{loan.renewalCount} / 1</td>
                    <td className="button-cell">
                      <button
                        type="button"
                        className="button button-secondary button-small"
                        disabled={actionLoanId === loan.id}
                        onClick={() => void handleLoanAction('return', loan)}
                      >
                        Return
                      </button>
                      <button
                        type="button"
                        className="button button-secondary button-small"
                        disabled={actionLoanId === loan.id}
                        onClick={() => void handleLoanAction('renew', loan)}
                      >
                        Renew
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
