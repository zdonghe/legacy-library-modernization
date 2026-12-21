import { SpanKind, SpanStatusCode } from '@opentelemetry/api';
import { getTracer, injectTraceparent } from './telemetry';
import type {
  AiCapability,
  AiHealth,
  Artifact,
  Book,
  CalculateFinesResponse,
  EvalReport,
  Fine,
  ImportFinesResponse,
  Loan,
  Member,
  NotificationItem,
  OverdueResponse,
  Paged,
  ReconciliationResponse,
} from './types';

const rawBase = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api/v1';
export const API_BASE = rawBase.endsWith('/') ? rawBase.slice(0, -1) : rawBase;

export class ApiError extends Error {
  status: number;
  code: string;
  detail: string;
  fieldErrors?: Record<string, string>;

  constructor(status: number, code: string, detail: string, fieldErrors?: Record<string, string>) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.detail = detail;
    this.fieldErrors = fieldErrors;
  }
}

export function newIdempotencyKey(prefix: string): string {
  const random =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  return `${prefix}-${random}`;
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  idempotencyKey?: string;
  signal?: AbortSignal;
}

function queryString(params: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null) {
      search.append(key, String(value));
    }
  }
  const text = search.toString();
  return text ? `?${text}` : '';
}

async function request<T>(token: string, path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method || 'GET';
  const run = async (): Promise<T> => {
    const headers: Record<string, string> = {
      Accept: 'application/json',
      Authorization: `Bearer ${token}`,
    };
    injectTraceparent(headers);
    if (options.body !== undefined) {
      headers['Content-Type'] = 'application/json';
    }
    if (options.idempotencyKey) {
      headers['Idempotency-Key'] = options.idempotencyKey;
    }
    const response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    });
    if (!response.ok) {
      const payload: any = await response.json().catch(() => null);
      const code = payload?.code || payload?.error || `HTTP_${response.status}`;
      const detail = payload?.detail || payload?.message || `Request failed with status ${response.status}`;
      throw new ApiError(response.status, code, detail, payload?.errors);
    }
    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  };
  const tracer = getTracer();
  if (!tracer) {
    return run();
  }
  return tracer.startActiveSpan(`${method} ${path.split('?')[0]}`, { kind: SpanKind.CLIENT }, async (span) => {
    try {
      const result = await run();
      span.setStatus({ code: SpanStatusCode.OK });
      return result;
    } catch (error) {
      span.recordException(error as Error);
      span.setStatus({ code: SpanStatusCode.ERROR, message: (error as Error).message });
      throw error;
    } finally {
      span.end();
    }
  });
}

export const api = {
  newIdempotencyKey,
  searchBooks(token: string, q: string, field: string, page: number, size: number) {
    return request<Paged<Book>>(token, `/catalog/books${queryString({ q, field, page, size })}`);
  },
  getBook(token: string, bookId: number) {
    return request<Book>(token, `/catalog/books/${bookId}`);
  },
  getMember(token: string, memberId: number) {
    return request<Member>(token, `/circulation/members/${memberId}`);
  },
  getMemberLoans(token: string, memberId: number, page = 0, size = 10) {
    return request<Paged<Loan>>(token, `/circulation/members/${memberId}/loans${queryString({ page, size })}`);
  },
  getMyLoans(token: string, page = 0, size = 20) {
    return request<Paged<Loan>>(token, `/circulation/me/loans${queryString({ page, size })}`);
  },
  getOverdue(token: string, asOf: string) {
    return request<OverdueResponse>(token, `/circulation/loans/overdue${queryString({ asOf })}`);
  },
  checkout(token: string, body: { memberId: number; bookId: number; asOf: string }, idempotencyKey: string) {
    return request<Loan>(token, '/circulation/loans/checkout', { method: 'POST', body, idempotencyKey });
  },
  returnLoan(token: string, loanId: number, asOf: string, idempotencyKey: string) {
    return request<Loan>(token, `/circulation/loans/${loanId}/return`, { method: 'POST', body: { asOf }, idempotencyKey });
  },
  renewLoan(token: string, loanId: number, asOf: string, idempotencyKey: string) {
    return request<Loan>(token, `/circulation/loans/${loanId}/renew`, { method: 'POST', body: { asOf }, idempotencyKey });
  },
  listFines(token: string, page = 0, size = 50) {
    return request<Paged<Fine>>(token, `/fines${queryString({ page, size })}`);
  },
  getMyFines(token: string, page = 0, size = 20) {
    return request<Paged<Fine>>(token, `/fines/me${queryString({ page, size })}`);
  },
  calculateFines(token: string, asOf: string, idempotencyKey: string) {
    return request<CalculateFinesResponse>(token, '/fines/calculate', { method: 'POST', body: { asOf }, idempotencyKey });
  },
  importFines(token: string, finesData: string, idempotencyKey: string) {
    return request<ImportFinesResponse>(token, '/fines/import', { method: 'POST', body: { finesData }, idempotencyKey });
  },
  reconcileFines(token: string, asOf: string) {
    return request<ReconciliationResponse>(token, `/fines/reconciliation${queryString({ asOf })}`);
  },
  listNotifications(token: string, memberId: number | null, page = 0, size = 50) {
    return request<Paged<NotificationItem>>(token, `/notifications${queryString({ memberId, page, size })}`);
  },
  getMyNotifications(token: string, page = 0, size = 50) {
    return request<Paged<NotificationItem>>(token, `/notifications/me${queryString({ page, size })}`);
  },
  markNotificationRead(token: string, id: string, read: boolean, revision: string) {
    return request<NotificationItem>(token, `/notifications/${encodeURIComponent(id)}/read`, {
      method: 'PATCH',
      body: { read, revision },
    });
  },
  aiHealth(token: string) {
    return request<AiHealth>(token, '/ai/health');
  },
  retrieve(token: string, query: string, topK = 5, component?: string) {
    return request<{ query: string; results: Array<Record<string, unknown>> }>(token, '/ai/retrieve', {
      method: 'POST',
      body: { query, topK, ...(component ? { component } : {}) },
    });
  },
  generateArtifact(token: string, capability: AiCapability, component: string, instructions: string) {
    const path =
      capability === 'assessment'
        ? '/ai/generate/assessment'
        : capability === 'openapi'
          ? '/ai/generate/openapi'
          : capability === 'java-scaffold'
            ? '/ai/generate/java-scaffold'
            : '/ai/generate/cobol-fines';
    return request<Artifact>(token, path, {
      method: 'POST',
      body: { component, instructions: instructions || undefined },
    });
  },
  listArtifacts(token: string, page = 0, size = 20) {
    return request<Paged<Artifact>>(token, `/ai/artifacts${queryString({ page, size })}`);
  },
  getArtifact(token: string, artifactId: string) {
    return request<Artifact>(token, `/ai/artifacts/${encodeURIComponent(artifactId)}`);
  },
  decideArtifact(token: string, artifactId: string, decision: 'APPROVED' | 'REJECTED', reviewerNote: string) {
    return request<Artifact>(token, `/ai/artifacts/${encodeURIComponent(artifactId)}/decision`, {
      method: 'POST',
      body: { decision, reviewerNote },
    });
  },
  getLatestEval(token: string) {
    return request<EvalReport>(token, '/ai/eval/latest');
  },
};

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const fields = error.fieldErrors
      ? ` (${Object.entries(error.fieldErrors)
          .map(([key, value]) => `${key}: ${value}`)
          .join(', ')})`
      : '';
    return `${error.detail}${fields} [${error.code}]`;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return 'Unexpected error';
}
