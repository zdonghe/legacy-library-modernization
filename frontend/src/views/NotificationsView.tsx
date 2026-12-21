import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { api, errorMessage } from '../api';
import { formatDateTime } from '../format';
import type { NotificationItem } from '../types';

interface NotificationsViewProps {
  token: string;
  isLibrarian: boolean;
  memberId: number | null;
}

export function NotificationsView({ token, isLibrarian, memberId }: NotificationsViewProps) {
  const [filterId, setFilterId] = useState('');
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(
    async (filterValue: string) => {
      setLoading(true);
      setError(null);
      try {
        if (isLibrarian) {
          const parsed = filterValue.trim() === '' ? null : Number(filterValue);
          if (parsed !== null && (!Number.isInteger(parsed) || parsed <= 0)) {
            setError('Member filter must be a positive integer or blank for all members.');
            setLoading(false);
            return;
          }
          const result = await api.listNotifications(token, parsed, 0, 50);
          setItems(result.items);
        } else {
          const result = await api.getMyNotifications(token, 0, 50);
          setItems(result.items);
        }
      } catch (err) {
        setError(errorMessage(err));
      } finally {
        setLoading(false);
      }
    },
    [token, isLibrarian],
  );

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load('');
  }, [load]);

  function handleFilterSubmit(event: FormEvent) {
    event.preventDefault();
    setStatus(null);
    void load(filterId);
  }

  async function handleToggleRead(item: NotificationItem) {
    setBusyId(item.id);
    setError(null);
    setStatus(null);
    try {
      const updated = await api.markNotificationRead(token, item.id, !item.read, item.revision);
      setItems((current) => current.map((entry) => (entry.id === updated.id ? updated : entry)));
      setStatus(`Notification marked as ${updated.read ? 'read' : 'unread'} (revision ${updated.revision}).`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section aria-labelledby="notifications-heading" className="view">
      <div className="view-header">
        <div>
          <p className="eyebrow">Kafka consumers · Cloudant-compatible document store</p>
          <h2 id="notifications-heading">{isLibrarian ? 'Notification history' : 'My notifications'}</h2>
          <p className="view-lede">
            {isLibrarian
              ? 'Notifications and immutable audit documents created from loan-events and fine-events. Filter by member id to focus the list.'
              : `Event-driven notifications for member account${memberId ? ` #${memberId}` : ''}, derived from your loan and fine events.`}
          </p>
        </div>
        <button type="button" className="button button-secondary" onClick={() => void load(filterId)} disabled={loading}>
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {isLibrarian && (
        <form className="field-inline card" onSubmit={handleFilterSubmit}>
          <div className="field">
            <label htmlFor="notification-member-filter">Filter by member id (blank = all)</label>
            <input
              id="notification-member-filter"
              type="number"
              min={1}
              value={filterId}
              placeholder="e.g. 1"
              onChange={(event) => setFilterId(event.target.value)}
            />
          </div>
          <button type="submit" className="button button-secondary" disabled={loading}>
            Apply filter
          </button>
        </form>
      )}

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

      <div className="card">
        {loading && <p role="status">Refreshing notifications…</p>}
        {!loading && !error && items.length === 0 && (
          <p className="empty-state">
            No notifications yet. Perform a checkout, return or fine calculation and the event consumers will add records
            here.
          </p>
        )}
        {items.length > 0 && (
          <ul className="notification-list" aria-label="Notifications">
            {items.map((item) => (
              <li key={item.id} className={item.read ? 'notification-card' : 'notification-card notification-unread'}>
                <div className="notification-head">
                  <h3>{item.title}</h3>
                  <span className={item.read ? 'badge badge-neutral' : 'badge badge-info'}>
                    {item.read ? 'Read' : 'Unread'}
                  </span>
                </div>
                <p>{item.message}</p>
                <p className="muted small">
                  Member #{item.memberId} · Loan #{item.loanId} · {item.eventType} · {formatDateTime(item.createdAt)}
                </p>
                <button
                  type="button"
                  className="button button-secondary button-small"
                  disabled={busyId === item.id}
                  onClick={() => void handleToggleRead(item)}
                >
                  {busyId === item.id ? 'Updating…' : item.read ? 'Mark as unread' : 'Mark as read'}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
