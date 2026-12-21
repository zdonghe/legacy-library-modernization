import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, api, errorMessage, newIdempotencyKey } from '../api';

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  });
  vi.stubGlobal('fetch', fn);
  return fn;
}

describe('api client', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('calls catalog search with JWT and query parameters', async () => {
    const fetchMock = mockFetch(200, { items: [], page: 0, size: 5, totalItems: 0, totalPages: 0 });
    const result = await api.searchBooks('jwt-123', 'Library', 'title', 0, 5);
    expect(result.items).toEqual([]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/catalog/books?q=Library&field=title&page=0&size=5');
    expect(init.method).toBe('GET');
    expect(init.headers.Authorization).toBe('Bearer jwt-123');
    expect(init.body).toBeUndefined();
  });

  it('sends idempotency key and JSON body for checkout', async () => {
    const loan = {
      id: 1122, memberId: 1, bookId: 1, bookTitle: 'Modernization Patterns for Library Systems',
      checkedOutAt: '2020-03-15', dueAt: '2020-03-29', returnedAt: null, renewalCount: 0, status: 'ACTIVE',
    };
    const fetchMock = mockFetch(201, loan);
    const result = await api.checkout('jwt-1', { memberId: 1, bookId: 1, asOf: '2020-03-15' }, 'idem-key-1');
    expect(result.id).toBe(1122);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/circulation/loans/checkout');
    expect(init.method).toBe('POST');
    expect(init.headers['Idempotency-Key']).toBe('idem-key-1');
    expect(init.headers['Content-Type']).toBe('application/json');
    expect(JSON.parse(init.body)).toEqual({ memberId: 1, bookId: 1, asOf: '2020-03-15' });
  });

  it('maps RFC 7807 problem details into ApiError with field errors', async () => {
    mockFetch(400, {
      type: 'https://library.example/problems/validation-error',
      title: 'Bad Request',
      status: 400,
      detail: 'Request validation failed',
      code: 'VALIDATION_ERROR',
      errors: { memberId: 'must be positive' },
    });
    await expect(api.checkout('t', { memberId: 0, bookId: 1, asOf: '2020-03-15' }, 'k')).rejects.toMatchObject({
      name: 'ApiError',
      status: 400,
      code: 'VALIDATION_ERROR',
      detail: 'Request validation failed',
      fieldErrors: { memberId: 'must be positive' },
    });
    try {
      await api.getMember('t', 3);
    } catch (error) {
      expect(errorMessage(error)).toContain('Request validation failed');
      expect(errorMessage(error)).toContain('VALIDATION_ERROR');
    }
  });

  it('falls back cleanly when an error response has no JSON body', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: async () => {
          throw new Error('not json');
        },
      }),
    );
    await expect(api.getMember('t', 1)).rejects.toEqual(new ApiError(503, 'HTTP_503', 'Request failed with status 503'));
  });

  it('sends optimistic-locking revision on notification read updates', async () => {
    const fetchMock = mockFetch(200, {
      id: 'notif-1', revision: '2-local', memberId: 1, loanId: 1122, eventType: 'LoanCheckedOut',
      title: 'Book checked out', message: 'msg', createdAt: '2020-03-15T00:00:00Z', read: true,
    });
    const result = await api.markNotificationRead('t', 'notif-1', true, '1-cloudant');
    expect(result.revision).toBe('2-local');
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/notifications/notif-1/read');
    expect(init.method).toBe('PATCH');
    expect(JSON.parse(init.body)).toEqual({ read: true, revision: '1-cloudant' });
  });

  it('maps AI capabilities to endpoints and sends reviewer decisions', async () => {
    const fetchMock = mockFetch(200, { id: 'a1', status: 'DRAFT' });
    await api.generateArtifact('t', 'openapi', 'catalog', 'focus on validation');
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/ai/generate/openapi');
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ component: 'catalog', instructions: 'focus on validation' });

    fetchMock.mockClear();
    await api.generateArtifact('t', 'java-scaffold', 'circulation', '');
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/ai/generate/java-scaffold');
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ component: 'circulation' });

    fetchMock.mockClear();
    await api.decideArtifact('t', 'a1', 'APPROVED', 'Checked citations');
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/ai/artifacts/a1/decision');
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ decision: 'APPROVED', reviewerNote: 'Checked citations' });
  });

  it('builds unique prefixed idempotency keys', () => {
    const first = newIdempotencyKey('ui');
    const second = newIdempotencyKey('ui');
    expect(first).toMatch(/^ui-/);
    expect(second).toMatch(/^ui-/);
    expect(first).not.toBe(second);
  });
});
