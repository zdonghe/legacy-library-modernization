package ca.library.circulation.service;

import ca.library.circulation.api.CirculationDtos.CheckoutRequest;
import ca.library.circulation.api.CirculationDtos.LoanResponse;
import ca.library.circulation.api.CirculationDtos.MemberResponse;
import ca.library.circulation.api.CirculationDtos.OverdueItem;
import ca.library.circulation.api.CirculationDtos.OverdueResponse;
import ca.library.circulation.api.CirculationDtos.PagedLoansResponse;
import ca.library.circulation.domain.LoanEntity;
import ca.library.circulation.domain.LoanRepository;
import ca.library.circulation.domain.MemberEntity;
import ca.library.circulation.domain.MemberRepository;
import ca.library.circulation.web.DomainException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import java.time.Clock;
import java.time.LocalDate;
import java.util.List;

@Service
public class CirculationService {
    private static final Logger log = LoggerFactory.getLogger(CirculationService.class);
    public static final int LOAN_PERIOD_DAYS = 14;
    public static final int MAX_ACTIVE_LOANS = 5;
    public static final int MAX_RENEWALS = 1;

    private final MemberRepository memberRepository;
    private final LoanRepository loanRepository;
    private final CatalogClient catalogClient;
    private final OutboxService outboxService;
    private final Clock clock;

    public CirculationService(MemberRepository memberRepository, LoanRepository loanRepository,
                              CatalogClient catalogClient, OutboxService outboxService, Clock clock) {
        this.memberRepository = memberRepository;
        this.loanRepository = loanRepository;
        this.catalogClient = catalogClient;
        this.outboxService = outboxService;
        this.clock = clock;
    }

    @Transactional(readOnly = true)
    public MemberResponse getMember(Integer memberId) {
        MemberEntity member = memberRepository.findById(memberId)
                .orElseThrow(() -> new DomainException(404, "MEMBER_NOT_FOUND", "Member " + memberId + " does not exist"));
        return MemberResponse.from(member, loanRepository.countByMemberIdAndStatus(memberId, "ACTIVE"));
    }

    @Transactional(readOnly = true)
    public PagedLoansResponse getMemberLoans(Integer memberId, int page, int size) {
        validatePaging(page, size);
        if (!memberRepository.existsById(memberId)) {
            throw new DomainException(404, "MEMBER_NOT_FOUND", "Member " + memberId + " does not exist");
        }
        Page<LoanEntity> result = loanRepository.findByMemberIdAndStatus(memberId, "ACTIVE",
                PageRequest.of(page, size, Sort.by(Sort.Direction.ASC, "id")));
        return toPaged(result, page, size);
    }

    @Transactional(readOnly = true)
    public LoanResponse getLoan(Integer loanId) {
        return loanRepository.findById(loanId)
                .map(LoanResponse::from)
                .orElseThrow(() -> new DomainException(404, "LOAN_NOT_FOUND", "Loan " + loanId + " does not exist"));
    }

    @Transactional(readOnly = true)
    public OverdueResponse getOverdue(LocalDate asOf) {
        if (asOf == null) {
            throw new DomainException(400, "VALIDATION_ERROR", "asOf is required (YYYY-MM-DD)");
        }
        List<OverdueItem> items = loanRepository
                .findByStatusAndDueAtBeforeOrderByDueAtAscIdAsc("ACTIVE", asOf)
                .stream()
                .map(loan -> new OverdueItem(
                        loan.getId(),
                        loan.getMemberId(),
                        loan.getBookId(),
                        loan.getDueAt().toString(),
                        FinePolicy.daysOverdue(loan.getDueAt(), asOf, loan.getStatus()),
                        FinePolicy.fineCents(loan.getDueAt(), asOf, loan.getStatus())))
                .toList();
        return new OverdueResponse(asOf.toString(), items);
    }

    @Transactional
    public LoanResponse checkout(CheckoutRequest request) {
        LocalDate asOf = resolveAsOf(request.asOf());
        // Locking the member row serializes concurrent checkouts for the same member (5-loan limit).
        MemberEntity member = memberRepository.findByIdForUpdate(request.memberId())
                .orElseThrow(() -> new DomainException(404, "MEMBER_NOT_FOUND", "Member " + request.memberId() + " does not exist"));

        // Exact evaluation order from docs/assessment/legacy-rules.md:
        // member -> book -> active limit -> duplicate active book -> availability.
        CatalogClient.CatalogBook book = catalogClient.getBook(request.bookId());
        long activeCount = loanRepository.countByMemberIdAndStatus(member.getId(), "ACTIVE");
        if (activeCount >= MAX_ACTIVE_LOANS) {
            throw new DomainException(409, "LOAN_LIMIT_REACHED", "Member already has " + activeCount + " active loans");
        }
        if (loanRepository.existsByMemberIdAndBookIdAndStatus(member.getId(), request.bookId(), "ACTIVE")) {
            throw new DomainException(409, "ALREADY_ACTIVE_LOAN", "Member already has an active loan for this book");
        }
        if (book.copiesAvailable() == null || book.copiesAvailable() <= 0) {
            throw new DomainException(409, "BOOK_UNAVAILABLE", "No copy of book " + request.bookId() + " is available");
        }

        // Atomic decrement in catalog-service; compensate if this local transaction rolls back.
        catalogClient.reserve(request.bookId());
        registerRollbackCompensation("release catalog copy " + request.bookId(),
                () -> catalogClient.release(request.bookId()));

        LoanEntity loan = new LoanEntity(member.getId(), request.bookId(), book.title(), asOf,
                asOf.plusDays(LOAN_PERIOD_DAYS), null, 0, "ACTIVE");
        loanRepository.saveAndFlush(loan);
        LoanResponse response = LoanResponse.from(loan);
        outboxService.appendLoanEvent("LoanCheckedOut", response);
        return response;
    }

    @Transactional
    public LoanResponse returnLoan(Integer loanId, LocalDate requestedAsOf) {
        LocalDate asOf = resolveAsOf(requestedAsOf);
        LoanEntity loan = loanRepository.findByIdForUpdate(loanId)
                .orElseThrow(() -> new DomainException(404, "LOAN_NOT_FOUND", "Loan " + loanId + " does not exist"));
        if (!"ACTIVE".equals(loan.getStatus())) {
            throw new DomainException(409, "LOAN_NOT_ACTIVE", "Loan " + loanId + " is not active");
        }
        loan.setStatus("RETURNED");
        loan.setReturnedAt(asOf);
        loanRepository.saveAndFlush(loan);

        catalogClient.release(loan.getBookId());
        registerRollbackCompensation("reserve catalog copy " + loan.getBookId(),
                () -> catalogClient.reserve(loan.getBookId()));

        LoanResponse response = LoanResponse.from(loan);
        outboxService.appendLoanEvent("LoanReturned", response);
        return response;
    }

    @Transactional
    public LoanResponse renewLoan(Integer loanId, LocalDate requestedAsOf) {
        LocalDate asOf = resolveAsOf(requestedAsOf);
        LoanEntity loan = loanRepository.findByIdForUpdate(loanId)
                .orElseThrow(() -> new DomainException(404, "LOAN_NOT_FOUND", "Loan " + loanId + " does not exist"));
        if (!"ACTIVE".equals(loan.getStatus())) {
            throw new DomainException(409, "LOAN_NOT_ACTIVE", "Loan " + loanId + " is not active");
        }
        if (loan.getDueAt().isBefore(asOf)) {
            throw new DomainException(409, "LOAN_OVERDUE", "Overdue loan " + loanId + " cannot be renewed");
        }
        if (loan.getRenewalCount() >= MAX_RENEWALS) {
            throw new DomainException(409, "RENEWAL_LIMIT_REACHED", "Loan " + loanId + " has already been renewed once");
        }
        loan.setDueAt(loan.getDueAt().plusDays(LOAN_PERIOD_DAYS));
        loan.setRenewalCount(loan.getRenewalCount() + 1);
        loanRepository.saveAndFlush(loan);
        LoanResponse response = LoanResponse.from(loan);
        outboxService.appendLoanEvent("LoanRenewed", response);
        return response;
    }

    private LocalDate resolveAsOf(LocalDate requested) {
        return requested != null ? requested : LocalDate.now(clock);
    }

    private void registerRollbackCompensation(String description, Runnable compensation) {
        if (!TransactionSynchronizationManager.isSynchronizationActive()) {
            return;
        }
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCompletion(int status) {
                if (status != TransactionSynchronization.STATUS_COMMITTED) {
                    try {
                        compensation.run();
                    } catch (Exception ex) {
                        log.error("Catalog compensation failed ({}): {}", description, ex.getMessage());
                    }
                }
            }
        });
    }

    private void validatePaging(int page, int size) {
        if (page < 0 || size < 1 || size > 50) {
            throw new DomainException(400, "VALIDATION_ERROR", "Invalid pagination");
        }
    }

    private PagedLoansResponse toPaged(Page<LoanEntity> result, int page, int size) {
        return new PagedLoansResponse(
                result.getContent().stream().map(LoanResponse::from).toList(),
                page, size, result.getTotalElements(), result.getTotalPages());
    }
}
