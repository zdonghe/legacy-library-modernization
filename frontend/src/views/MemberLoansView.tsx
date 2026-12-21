import { useCallback, useEffect, useState } from 'react';
import { api, errorMessage } from '../api';
import type { Loan } from '../types';

interface MemberLoansViewProps {
  token: string;
  memberId: number | null;
}

export function MemberLoansView({ token, memberId }: MemberLoansViewProps) {
  const [loans, setLoans] = useState<Loan[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api.getMyLoans(token);
      setLoans(result.items);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  return (
    <section aria-labelledby="my-loans-heading" className="view">
      <div className="view-header">
        <div>
          <p className="eyebrow">Member self-service · JWT memberId claim</p>
          <h2 id="my-loans-heading">My loans</h2>
          <p className="view-lede">
            Active loans for member account{memberId ? ` #${memberId}` : ''}. Loans are 14 days; each loan may be renewed
            once at the circulation desk before its due date.
          </p>
        </div>
        <button type="button" className="button button-secondary" onClick={() => void load()} disabled={loading}>
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>
      {error && (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      )}
      <div className="card table-card">
        {loading && <p role="status">Loading your loans…</p>}
        {!loading && !error && loans.length === 0 && (
          <p className="empty-state">You have no active loans. Visit the catalog to see what is available.</p>
        )}
        {!loading && loans.length > 0 && (
          <div className="table-scroll">
            <table>
              <caption>{loans.length} active loan(s)</caption>
              <thead>
                <tr>
                  <th scope="col">Loan</th>
                  <th scope="col">Book</th>
                  <th scope="col">Checked out</th>
                  <th scope="col">Due</th>
                  <th scope="col">Renewals used</th>
                  <th scope="col">Status</th>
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
                    <td>
                      <span className="badge badge-info">{loan.status}</span>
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
