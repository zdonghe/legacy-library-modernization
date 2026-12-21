import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { api, errorMessage } from '../api';
import { formatCad } from '../format';
import type { Fine, OverdueResponse, ReconciliationResponse } from '../types';

interface OverdueFinesViewProps {
  token: string;
}

export function OverdueFinesView({ token }: OverdueFinesViewProps) {
  const [asOf, setAsOf] = useState('2020-03-15');
  const [overdue, setOverdue] = useState<OverdueResponse | null>(null);
  const [fines, setFines] = useState<Fine[]>([]);
  const [reconciliation, setReconciliation] = useState<ReconciliationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [calcBusy, setCalcBusy] = useState(false);
  const [importBusy, setImportBusy] = useState(false);
  const [importText, setImportText] = useState('');

  const load = useCallback(
    async (date: string) => {
      setLoading(true);
      setError(null);
      try {
        const [overdueResult, finesResult, reconciliationResult] = await Promise.all([
          api.getOverdue(token, date),
          api.listFines(token, 0, 50),
          api.reconcileFines(token, date),
        ]);
        setOverdue(overdueResult);
        setFines(finesResult.items);
        setReconciliation(reconciliationResult);
      } catch (err) {
        setError(errorMessage(err));
      } finally {
        setLoading(false);
      }
    },
    [token],
  );

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load('2020-03-15');
  }, [load]);

  function handleLoad(event: FormEvent) {
    event.preventDefault();
    setStatus(null);
    void load(asOf);
  }

  async function handleCalculate() {
    setCalcBusy(true);
    setError(null);
    setStatus(null);
    try {
      const result = await api.calculateFines(token, asOf, api.newIdempotencyKey('ui-calculate-fines'));
      setStatus(
        `Calculated ${result.calculated} overdue fine(s) as of ${result.asOf}; newly persisted ${result.persisted}.`,
      );
      await load(asOf);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCalcBusy(false);
    }
  }

  async function handleImport(event: FormEvent) {
    event.preventDefault();
    if (!importText.trim()) {
      setError('Paste fixed-width fines.dat content before importing.');
      return;
    }
    setImportBusy(true);
    setError(null);
    setStatus(null);
    try {
      const result = await api.importFines(token, importText, api.newIdempotencyKey('ui-import-fines'));
      setStatus(`Imported ${result.imported} fine record(s); skipped ${result.skipped} duplicate(s).`);
      await load(asOf);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setImportBusy(false);
    }
  }

  const overdueTotalCents = overdue ? overdue.items.reduce((sum, item) => sum + item.fineCents, 0) : 0;

  return (
    <section aria-labelledby="overdue-fines-heading" className="view">
      <div className="view-header">
        <div>
          <p className="eyebrow">Circulation overdue projection · Fines service · COBOL parity rule</p>
          <h2 id="overdue-fines-heading">Overdue &amp; fines</h2>
          <p className="view-lede">
            Inspect overdue loans, compare persisted fines against recomputed fines, calculate new fines, or import the
            fixed-width <code>fines.dat</code> produced by the GnuCOBOL batch.
          </p>
        </div>
      </div>

      <form className="field-inline card" onSubmit={handleLoad}>
        <div className="field">
          <label htmlFor="overdue-asof">Business date (as-of)</label>
          <input id="overdue-asof" type="date" value={asOf} onChange={(event) => setAsOf(event.target.value)} />
        </div>
        <div className="button-row">
          <button type="submit" className="button button-secondary" disabled={loading}>
            {loading ? 'Loading…' : 'Load overdue & reconciliation'}
          </button>
          <button type="button" className="button button-primary" onClick={() => void handleCalculate()} disabled={calcBusy}>
            {calcBusy ? 'Calculating…' : 'Calculate & persist fines'}
          </button>
        </div>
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

      {overdue && reconciliation && (
        <div className="stat-grid" aria-label="Fines summary">
          <div className="stat-card">
            <span className="stat-label">Overdue loans</span>
            <span className="stat-value">{overdue.items.length}</span>
            <span className="stat-note">as of {overdue.asOf}</span>
          </div>
          <div className="stat-card">
            <span className="stat-label">Computed overdue fines</span>
            <span className="stat-value">{formatCad(overdueTotalCents)}</span>
            <span className="stat-note">cap CA$20.00 per loan</span>
          </div>
          <div className="stat-card">
            <span className="stat-label">Persisted fines</span>
            <span className="stat-value">{fines.length}</span>
            <span className="stat-note">fines_db.fines</span>
          </div>
          <div className="stat-card">
            <span className="stat-label">Reconciliation</span>
            <span className={reconciliation.matched ? 'badge badge-success' : 'badge badge-danger'}>
              {reconciliation.matched ? 'Matched' : 'Mismatch'}
            </span>
            <span className="stat-note">
              computed {reconciliation.computedCount} · persisted {reconciliation.persistedCount} · total{' '}
              {formatCad(reconciliation.totalComputedCents)}
            </span>
          </div>
        </div>
      )}

      <div className="card table-card">
        <h3>Overdue loans as of {overdue?.asOf ?? asOf}</h3>
        {overdue && overdue.items.length === 0 && <p className="empty-state">No active loans are overdue on this date.</p>}
        {overdue && overdue.items.length > 0 && (
          <div className="table-scroll">
            <table>
              <caption>{overdue.items.length} overdue active loan(s), sorted by due date then loan id</caption>
              <thead>
                <tr>
                  <th scope="col">Loan</th>
                  <th scope="col">Member</th>
                  <th scope="col">Book</th>
                  <th scope="col">Due date</th>
                  <th scope="col">Days overdue</th>
                  <th scope="col">Fine</th>
                </tr>
              </thead>
              <tbody>
                {overdue.items.map((item) => (
                  <tr key={item.loanId}>
                    <td>#{item.loanId}</td>
                    <td>#{item.memberId}</td>
                    <td>#{item.bookId}</td>
                    <td>{item.dueAt}</td>
                    <td>{item.daysOverdue}</td>
                    <td>{formatCad(item.fineCents)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card table-card">
        <h3>Persisted fine records</h3>
        {fines.length === 0 && <p className="empty-state">No fines persisted yet. Use Calculate &amp; persist fines to create them.</p>}
        {fines.length > 0 && (
          <div className="table-scroll">
            <table>
              <caption>{fines.length} persisted fine record(s), sorted by as-of date then loan id</caption>
              <thead>
                <tr>
                  <th scope="col">Loan</th>
                  <th scope="col">Member</th>
                  <th scope="col">Book</th>
                  <th scope="col">Days overdue</th>
                  <th scope="col">Fine</th>
                  <th scope="col">As of</th>
                </tr>
              </thead>
              <tbody>
                {fines.map((fine) => (
                  <tr key={`${fine.loanId}-${fine.asOf}`}>
                    <td>#{fine.loanId}</td>
                    <td>#{fine.memberId}</td>
                    <td>#{fine.bookId}</td>
                    <td>{fine.daysOverdue}</td>
                    <td>{formatCad(fine.fineCents)}</td>
                    <td>{fine.asOf}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <details className="card import-panel">
        <summary>Import COBOL fixed-width fines.dat</summary>
        <form onSubmit={handleImport} className="form-stack">
          <p className="hint">
            Paste 32-character fixed-width <code>F</code> records from the GnuCOBOL batch output. Duplicate (loanId, asOf)
            rows are skipped; malformed rows reject the whole batch.
          </p>
          <div className="field">
            <label htmlFor="fines-import-data">Fixed-width fines data</label>
            <textarea
              id="fines-import-data"
              rows={4}
              className="mono"
              value={importText}
              placeholder="F0101100010000160010005020200315"
              onChange={(event) => setImportText(event.target.value)}
            />
          </div>
          <div>
            <button type="submit" className="button button-secondary" disabled={importBusy}>
              {importBusy ? 'Importing…' : 'Import fixed-width fines'}
            </button>
          </div>
        </form>
      </details>
    </section>
  );
}
