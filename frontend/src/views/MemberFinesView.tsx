import { useCallback, useEffect, useState } from 'react';
import { api, errorMessage } from '../api';
import { formatCad } from '../format';
import type { Fine } from '../types';

interface MemberFinesViewProps {
  token: string;
}

export function MemberFinesView({ token }: MemberFinesViewProps) {
  const [fines, setFines] = useState<Fine[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api.getMyFines(token);
      setFines(result.items);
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

  const totalCents = fines.reduce((sum, fine) => sum + fine.fineCents, 0);

  return (
    <section aria-labelledby="my-fines-heading" className="view">
      <div className="view-header">
        <div>
          <p className="eyebrow">Fines service · same rule as COBOL FINESCALC</p>
          <h2 id="my-fines-heading">My fines</h2>
          <p className="view-lede">
            Recorded fines: 50 cents per overdue day per loan, capped at CA$20.00. Returned loans never accrue fines.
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
        {loading && <p role="status">Loading your fines…</p>}
        {!loading && !error && fines.length === 0 && <p className="empty-state">No fines recorded for your account.</p>}
        {!loading && fines.length > 0 && (
          <>
            <p className="summary-line">
              <strong>{fines.length}</strong> fine record(s) · total <strong>{formatCad(totalCents)}</strong>
            </p>
            <div className="table-scroll">
              <table>
                <caption>Fine records for your member account</caption>
                <thead>
                  <tr>
                    <th scope="col">Loan</th>
                    <th scope="col">Book id</th>
                    <th scope="col">Days overdue</th>
                    <th scope="col">Fine</th>
                    <th scope="col">As of</th>
                  </tr>
                </thead>
                <tbody>
                  {fines.map((fine) => (
                    <tr key={`${fine.loanId}-${fine.asOf}`}>
                      <td>#{fine.loanId}</td>
                      <td>{fine.bookId}</td>
                      <td>{fine.daysOverdue}</td>
                      <td>{formatCad(fine.fineCents)}</td>
                      <td>{fine.asOf}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
