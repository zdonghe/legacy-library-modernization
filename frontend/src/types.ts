export interface Book {
  id: number;
  title: string;
  author: string;
  isbn: string;
  publishedYear: number;
  copiesTotal: number;
  copiesAvailable: number;
}

export interface Paged<T> {
  items: T[];
  page: number;
  size: number;
  totalItems: number;
  totalPages: number;
}

export interface Member {
  id: number;
  name: string;
  email: string;
  status: string;
  activeLoanCount: number;
  activeLoanLimit: number;
  canBorrow: boolean;
}

export interface Loan {
  id: number;
  memberId: number;
  bookId: number;
  bookTitle: string;
  checkedOutAt: string;
  dueAt: string;
  returnedAt: string | null;
  renewalCount: number;
  status: 'ACTIVE' | 'RETURNED';
}

export interface OverdueItem {
  loanId: number;
  memberId: number;
  bookId: number;
  dueAt: string;
  daysOverdue: number;
  fineCents: number;
}

export interface OverdueResponse {
  asOf: string;
  items: OverdueItem[];
}

export interface Fine {
  loanId: number;
  memberId: number;
  bookId: number;
  daysOverdue: number;
  fineCents: number;
  asOf: string;
}

export interface ImportFinesResponse {
  imported: number;
  skipped: number;
  items: Fine[];
}

export interface CalculateFinesResponse {
  asOf: string;
  items: Fine[];
  calculated: number;
  persisted: number;
}

export interface ReconciliationResponse {
  asOf: string;
  computedCount: number;
  persistedCount: number;
  matched: boolean;
  missing: Fine[];
  extra: Fine[];
  mismatched: unknown[];
  totalComputedCents: number;
  totalPersistedCents: number;
}

export interface NotificationItem {
  id: string;
  revision: string;
  memberId: number;
  loanId: number;
  eventType: string;
  title: string;
  message: string;
  createdAt: string;
  read: boolean;
}

export interface Citation {
  path: string;
  component: string;
  startLine: number;
  endLine: number;
}

export interface ValidationResult {
  valid: boolean;
  checks: string[];
  [key: string]: unknown;
}

export interface Decision {
  decision: 'APPROVED' | 'REJECTED';
  reviewer: string;
  reviewerNote: string;
  decidedAt: string;
}

export type AiCapability = 'assessment' | 'openapi' | 'java-scaffold' | 'cobol-fines';

export interface Artifact {
  id: string;
  capability: AiCapability;
  title: string;
  component: string;
  provider: string;
  model: string;
  status: 'DRAFT' | 'APPROVED' | 'REJECTED';
  draft: Record<string, unknown>;
  citations: Citation[];
  validation: ValidationResult;
  createdAt: string;
  decisions: Decision[];
}

export interface AiHealth {
  status: string;
  provider: string;
  model: string;
  vectorStore: string;
  indexedChunks: number;
}

export interface EvalReport {
  provider: string;
  model: string;
  runAt: string;
  tasks: number;
  metrics: Record<string, unknown>;
}

export interface RoleInfo {
  roles: string[];
  isLibrarian: boolean;
  isMember: boolean;
  memberId: number | null;
  displayName: string;
}
