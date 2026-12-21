import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../api')>();
  return {
    ...actual,
    api: {
      newIdempotencyKey: vi.fn(() => 'test-idem-key'),
      searchBooks: vi.fn(),
      getBook: vi.fn(),
      getMember: vi.fn(),
      getMemberLoans: vi.fn(),
      getMyLoans: vi.fn(),
      getOverdue: vi.fn(),
      checkout: vi.fn(),
      returnLoan: vi.fn(),
      renewLoan: vi.fn(),
      listFines: vi.fn(),
      getMyFines: vi.fn(),
      calculateFines: vi.fn(),
      importFines: vi.fn(),
      reconcileFines: vi.fn(),
      listNotifications: vi.fn(),
      getMyNotifications: vi.fn(),
      markNotificationRead: vi.fn(),
      aiHealth: vi.fn(),
      retrieve: vi.fn(),
      generateArtifact: vi.fn(),
      listArtifacts: vi.fn(),
      getArtifact: vi.fn(),
      decideArtifact: vi.fn(),
      getLatestEval: vi.fn(),
    },
  };
});

import { api } from '../api';
import { CatalogView } from '../views/CatalogView';
import { CirculationView } from '../views/CirculationView';
import { MemberLoansView } from '../views/MemberLoansView';
import { MemberFinesView } from '../views/MemberFinesView';
import { OverdueFinesView } from '../views/OverdueFinesView';
import { NotificationsView } from '../views/NotificationsView';
import { AiAssistantView } from '../views/AiAssistantView';
import type { Artifact } from '../types';

const book1 = {
  id: 1,
  title: 'Modernization Patterns for Library Systems',
  author: 'Avery Chen',
  isbn: '9780555010013',
  publishedYear: 2021,
  copiesTotal: 3,
  copiesAvailable: 3,
};

const activeLoan = {
  id: 1005,
  memberId: 7,
  bookId: 10,
  bookTitle: 'Metadata for Shared Collections',
  checkedOutAt: '2020-03-11',
  dueAt: '2020-03-25',
  returnedAt: null,
  renewalCount: 0,
  status: 'ACTIVE' as const,
};

const artifact: Artifact = {
  id: '11111111-1111-1111-1111-111111111111',
  capability: 'assessment',
  title: 'Assessment draft: catalog',
  component: 'catalog',
  provider: 'extractive-baseline',
  model: 'deterministic-test',
  status: 'DRAFT',
  draft: {
    recommendation: 'Replatform',
    rationale: 'Low-complexity catalog read path.',
    risks: ['Search pagination drift'],
    dependencies: ['catalog_db'],
    migrationNotes: ['Shift Wave 1 read traffic first'],
  },
  citations: [{ path: 'legacy/monolith/src/main/java/ca/library/legacy/LegacyApiServlet.java', component: 'catalog', startLine: 140, endLine: 180 }],
  validation: { valid: true, checks: ['JSON schema valid', 'Citations present'] },
  createdAt: '2026-12-20T12:00:00Z',
  decisions: [],
};

describe('views', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('catalog view searches, opens checkout dialog and submits checkout', async () => {
    vi.mocked(api.searchBooks).mockResolvedValue({ items: [book1], page: 0, size: 5, totalItems: 1, totalPages: 1 });
    vi.mocked(api.checkout).mockResolvedValue({
      id: 1122, memberId: 1, bookId: 1, bookTitle: book1.title, checkedOutAt: '2020-03-15',
      dueAt: '2020-03-29', returnedAt: null, renewalCount: 0, status: 'ACTIVE',
    });
    const user = userEvent.setup();
    render(<CatalogView token="token-1" isLibrarian />);
    expect(await screen.findByText(book1.title)).toBeInTheDocument();
    expect(screen.getByText(/3 of 3 available/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Checkout' }));
    expect(screen.getByRole('dialog', { name: 'Check out book' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Confirm checkout' }));
    await waitFor(() =>
      expect(api.checkout).toHaveBeenCalledWith('token-1', { memberId: 1, bookId: 1, asOf: '2020-03-15' }, 'test-idem-key'),
    );
    expect(await screen.findByText(/Checked out "Modernization Patterns/)).toBeInTheDocument();
  });

  it('catalog view hides checkout action for members', async () => {
    vi.mocked(api.searchBooks).mockResolvedValue({ items: [book1], page: 0, size: 5, totalItems: 1, totalPages: 1 });
    render(<CatalogView token="token-1" isLibrarian={false} />);
    expect(await screen.findByText(book1.title)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Checkout' })).not.toBeInTheDocument();
  });

  it('circulation view looks up a member and renews an active loan', async () => {
    vi.mocked(api.getMember).mockResolvedValue({
      id: 7, name: 'Amara Singh', email: 'member007@example.test', status: 'ACTIVE',
      activeLoanCount: 1, activeLoanLimit: 5, canBorrow: true,
    });
    vi.mocked(api.getMemberLoans).mockResolvedValue({ items: [activeLoan], page: 0, size: 20, totalItems: 1, totalPages: 1 });
    vi.mocked(api.renewLoan).mockResolvedValue({ ...activeLoan, dueAt: '2020-04-08', renewalCount: 1 });
    const user = userEvent.setup();
    render(<CirculationView token="token-1" />);
    const memberInput = document.querySelector('#member-lookup-id') as HTMLInputElement;
    await user.clear(memberInput);
    await user.type(memberInput, '7');
    await user.click(screen.getByRole('button', { name: 'Look up member' }));
    expect(await screen.findByText('Amara Singh')).toBeInTheDocument();
    expect(await screen.findByText('Metadata for Shared Collections')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Renew' }));
    await waitFor(() => expect(api.renewLoan).toHaveBeenCalledWith('token-1', 1005, '2020-03-15', 'test-idem-key'));
    expect(await screen.findByText(/renewed; new due date 2020-04-08/)).toBeInTheDocument();
  });

  it('overdue and fines view renders overdue, reconciliation and persists fines', async () => {
    vi.mocked(api.getOverdue).mockResolvedValue({
      asOf: '2020-03-15',
      items: [{ loanId: 1003, memberId: 6, bookId: 8, dueAt: '2020-03-05', daysOverdue: 10, fineCents: 500 }],
    });
    vi.mocked(api.listFines).mockResolvedValue({
      items: [{ loanId: 1003, memberId: 6, bookId: 8, daysOverdue: 10, fineCents: 500, asOf: '2020-03-15' }],
      page: 0, size: 50, totalItems: 1, totalPages: 1,
    });
    vi.mocked(api.reconcileFines).mockResolvedValue({
      asOf: '2020-03-15', computedCount: 1, persistedCount: 1, matched: true, missing: [], extra: [], mismatched: [],
      totalComputedCents: 500, totalPersistedCents: 500,
    });
    vi.mocked(api.calculateFines).mockResolvedValue({
      asOf: '2020-03-15', items: [], calculated: 5, persisted: 5,
    });
    const user = userEvent.setup();
    render(<OverdueFinesView token="token-1" />);
    expect(await screen.findByText('Matched')).toBeInTheDocument();
    expect(screen.getAllByText('CA$5.00').length).toBeGreaterThan(0);
    await user.click(screen.getByRole('button', { name: 'Calculate & persist fines' }));
    await waitFor(() => expect(api.calculateFines).toHaveBeenCalledWith('token-1', '2020-03-15', 'test-idem-key'));
    expect(await screen.findByText(/Calculated 5 overdue fine/)).toBeInTheDocument();
  });

  it('notifications view marks an unread notification as read using its revision', async () => {
    vi.mocked(api.listNotifications).mockResolvedValue({
      items: [{
        id: 'notif-1', revision: '1-cloudant', memberId: 1, loanId: 1122, eventType: 'LoanCheckedOut',
        title: 'Book checked out', message: '"Modernization Patterns" checked out; due 2020-03-29.',
        createdAt: '2026-12-20T12:00:00Z', read: false,
      }],
      page: 0, size: 50, totalItems: 1, totalPages: 1,
    });
    vi.mocked(api.markNotificationRead).mockResolvedValue({
      id: 'notif-1', revision: '2-local', memberId: 1, loanId: 1122, eventType: 'LoanCheckedOut',
      title: 'Book checked out', message: '"Modernization Patterns" checked out; due 2020-03-29.',
      createdAt: '2026-12-20T12:00:00Z', read: true,
    });
    const user = userEvent.setup();
    render(<NotificationsView token="token-1" isLibrarian memberId={null} />);
    expect(await screen.findByText('Book checked out')).toBeInTheDocument();
    expect(screen.getByText('Unread')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Mark as read' }));
    await waitFor(() => expect(api.markNotificationRead).toHaveBeenCalledWith('token-1', 'notif-1', true, '1-cloudant'));
    expect(await screen.findByText(/revision 2-local/)).toBeInTheDocument();
    expect(screen.getByText('Read')).toBeInTheDocument();
  });

  it('member loans and member fines views render self-service data', async () => {
    vi.mocked(api.getMyLoans).mockResolvedValue({ items: [activeLoan], page: 0, size: 20, totalItems: 1, totalPages: 1 });
    vi.mocked(api.getMyFines).mockResolvedValue({
      items: [{ loanId: 1013, memberId: 11, bookId: 18, daysOverdue: 36, fineCents: 1800, asOf: '2020-03-10' }],
      page: 0, size: 20, totalItems: 1, totalPages: 1,
    });
    render(<MemberLoansView token="token-1" memberId={7} />);
    expect(await screen.findByText('Metadata for Shared Collections')).toBeInTheDocument();
    expect(screen.getByText(/member account #7/)).toBeInTheDocument();

    render(<MemberFinesView token="token-1" />);
    expect((await screen.findAllByText('CA$18.00')).length).toBeGreaterThan(0);
    expect(
      screen.getByText((_, element) => element?.tagName === 'P' && (element.textContent ?? '').includes('1 fine record')),
    ).toBeInTheDocument();
  });

  it('AI assistant generates a cited draft and requires a reviewer note before approval', async () => {
    vi.mocked(api.aiHealth).mockResolvedValue({
      status: 'UP', provider: 'extractive-baseline', model: 'deterministic-test', vectorStore: 'chroma', indexedChunks: 42,
    });
    vi.mocked(api.listArtifacts).mockResolvedValue({ items: [], page: 0, size: 20, totalItems: 0, totalPages: 0 });
    vi.mocked(api.getLatestEval).mockResolvedValue({
      provider: 'extractive-baseline', model: 'deterministic-test', runAt: '2026-12-20T12:00:00Z', tasks: 40,
      metrics: { schemaValidity: 1.0 },
    });
    vi.mocked(api.generateArtifact).mockResolvedValue(artifact);
    vi.mocked(api.decideArtifact).mockResolvedValue({
      ...artifact,
      status: 'APPROVED',
      decisions: [{ decision: 'APPROVED', reviewer: 'librarian-001', reviewerNote: 'Citations checked', decidedAt: '2026-12-20T13:00:00Z' }],
    });
    const user = userEvent.setup();
    render(<AiAssistantView token="token-1" />);
    expect(await screen.findByText('AI online')).toBeInTheDocument();
    expect(
      await screen.findByText(
        (_, element) =>
          element?.tagName === 'P' &&
          (element.textContent ?? '').includes('Provider') &&
          (element.textContent ?? '').includes('extractive-baseline'),
      ),
    ).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Generate draft' }));
    await waitFor(() => expect(api.generateArtifact).toHaveBeenCalledWith('token-1', 'assessment', 'catalog', ''));
    expect(await screen.findByText('Assessment draft: catalog')).toBeInTheDocument();
    expect(screen.getByText(/LegacyApiServlet.java:140-180/)).toBeInTheDocument();
    expect(screen.getByText('Replatform')).toBeInTheDocument();

    const approve = screen.getByRole('button', { name: 'Approve draft' });
    expect(approve).toBeDisabled();
    await user.type(screen.getByLabelText(/Reviewer note/), 'Citations checked');
    expect(approve).toBeEnabled();
    await user.click(approve);
    await waitFor(() => expect(api.decideArtifact).toHaveBeenCalledWith(
      'token-1', artifact.id, 'APPROVED', 'Citations checked',
    ));
    expect(await screen.findByText(/human reviewer/)).toBeInTheDocument();
    expect((await screen.findAllByText('APPROVED')).length).toBeGreaterThan(0);
  });

  it('AI assistant shows an offline warning when the service is unavailable', async () => {
    vi.mocked(api.aiHealth).mockRejectedValue(new Error('connection refused'));
    vi.mocked(api.listArtifacts).mockRejectedValue(new Error('connection refused'));
    vi.mocked(api.getLatestEval).mockRejectedValue(new Error('connection refused'));
    render(<AiAssistantView token="token-1" />);
    expect(await screen.findByText(/AI service is not reachable/)).toBeInTheDocument();
  });
});
