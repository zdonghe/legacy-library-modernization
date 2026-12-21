package ca.library.fines.service;

import ca.library.fines.api.FinesDtos.BatchPreviewResponse;
import ca.library.fines.api.FinesDtos.CalculateFinesResponse;
import ca.library.fines.api.FinesDtos.FineResponse;
import ca.library.fines.api.FinesDtos.ImportFinesResponse;
import ca.library.fines.api.FinesDtos.Mismatch;
import ca.library.fines.api.FinesDtos.PagedFinesResponse;
import ca.library.fines.api.FinesDtos.ReconciliationResponse;
import ca.library.fines.domain.FineEntity;
import ca.library.fines.domain.FineRepository;
import ca.library.fines.domain.LoanProjectionEntity;
import ca.library.fines.domain.LoanProjectionRepository;
import ca.library.fines.web.DomainException;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@Service
public class FinesService {
    private final FineRepository fineRepository;
    private final LoanProjectionRepository projectionRepository;
    private final OutboxService outboxService;
    private final Clock clock;

    public FinesService(FineRepository fineRepository, LoanProjectionRepository projectionRepository,
                        OutboxService outboxService, Clock clock) {
        this.fineRepository = fineRepository;
        this.projectionRepository = projectionRepository;
        this.outboxService = outboxService;
        this.clock = clock;
    }

    @Transactional(readOnly = true)
    public PagedFinesResponse listFines(Integer memberId, int page, int size) {
        if (page < 0 || size < 1 || size > 50) {
            throw new DomainException(400, "VALIDATION_ERROR", "Invalid pagination");
        }
        PageRequest pageable = PageRequest.of(page, size, Sort.by(Sort.Direction.ASC, "asOfDate", "loanId"));
        Page<FineEntity> result = memberId == null
                ? fineRepository.findAll(pageable)
                : fineRepository.findByMemberId(memberId, pageable);
        return new PagedFinesResponse(
                result.getContent().stream().map(FineResponse::from).toList(),
                page, size, result.getTotalElements(), result.getTotalPages());
    }

    @Transactional(readOnly = true)
    public BatchPreviewResponse batchPreview(String loansData) {
        FineBatchParser.ParsedLoans parsed = FineBatchParser.parseLoansData(loansData);
        return FineBatchParser.preview(parsed);
    }

    @Transactional
    public ImportFinesResponse importFines(String finesData) {
        List<FineBatchParser.ParsedFine> parsed = FineBatchParser.parseFinesData(finesData);
        int imported = 0;
        int skipped = 0;
        List<FineResponse> items = new ArrayList<>();
        for (FineBatchParser.ParsedFine record : parsed) {
            LoanProjectionEntity loan = projectionRepository.findById(record.loanId())
                    .orElseThrow(() -> new DomainException(400, "VALIDATION_ERROR",
                            "Fine record references unknown loan " + record.loanId()));
            if (loan.getMemberId() != record.memberId() || loan.getBookId() != record.bookId()) {
                throw new DomainException(400, "VALIDATION_ERROR",
                        "Fine record references mismatched loan/member/book for loan " + record.loanId());
            }
            if (fineRepository.findByLoanIdAndAsOfDate(record.loanId(), record.asOfDate()).isPresent()) {
                skipped++;
                continue;
            }
            FineEntity saved = fineRepository.saveAndFlush(new FineEntity(
                    record.loanId(), record.memberId(), record.bookId(), record.daysOverdue(),
                    record.fineCents(), record.asOfDate(), Instant.now()));
            FineResponse response = FineResponse.from(saved);
            outboxService.appendFineEvent("FineRecorded", response);
            items.add(response);
            imported++;
        }
        return new ImportFinesResponse(imported, skipped, items);
    }

    @Transactional
    public CalculateFinesResponse calculate(LocalDate requestedAsOf) {
        LocalDate asOf = requestedAsOf != null ? requestedAsOf : LocalDate.now(clock);
        List<LoanProjectionEntity> overdueLoans = projectionRepository
                .findByStatusAndDueAtBeforeOrderByDueAtAscLoanIdAsc("ACTIVE", asOf);
        List<FineResponse> items = new ArrayList<>();
        int persisted = 0;
        for (LoanProjectionEntity loan : overdueLoans) {
            int days = FineRules.daysOverdue(loan.getDueAt(), asOf, loan.getStatus());
            int cents = FineRules.fineCents(loan.getDueAt(), asOf, loan.getStatus());
            FineResponse computed = new FineResponse(loan.getLoanId(), loan.getMemberId(), loan.getBookId(),
                    days, cents, asOf.toString());
            items.add(computed);
            if (fineRepository.findByLoanIdAndAsOfDate(loan.getLoanId(), asOf).isEmpty()) {
                FineEntity saved = fineRepository.saveAndFlush(new FineEntity(
                        loan.getLoanId(), loan.getMemberId(), loan.getBookId(), days, cents, asOf, Instant.now()));
                outboxService.appendFineEvent("FineRecorded", FineResponse.from(saved));
                persisted++;
            }
        }
        return new CalculateFinesResponse(asOf.toString(), items, items.size(), persisted);
    }

    @Transactional(readOnly = true)
    public ReconciliationResponse reconciliation(LocalDate asOf) {
        if (asOf == null) {
            throw new DomainException(400, "VALIDATION_ERROR", "asOf is required (YYYY-MM-DD)");
        }
        List<LoanProjectionEntity> overdueLoans = projectionRepository
                .findByStatusAndDueAtBeforeOrderByDueAtAscLoanIdAsc("ACTIVE", asOf);
        Map<Integer, FineResponse> computed = new LinkedHashMap<>();
        for (LoanProjectionEntity loan : overdueLoans) {
            int days = FineRules.daysOverdue(loan.getDueAt(), asOf, loan.getStatus());
            int cents = FineRules.fineCents(loan.getDueAt(), asOf, loan.getStatus());
            computed.put(loan.getLoanId(), new FineResponse(loan.getLoanId(), loan.getMemberId(), loan.getBookId(),
                    days, cents, asOf.toString()));
        }
        Map<Integer, FineResponse> persisted = new LinkedHashMap<>();
        for (FineEntity entity : fineRepository.findByAsOfDateOrderByLoanIdAsc(asOf)) {
            persisted.put(entity.getLoanId(), FineResponse.from(entity));
        }
        List<FineResponse> missing = new ArrayList<>();
        List<FineResponse> extra = new ArrayList<>();
        List<Mismatch> mismatched = new ArrayList<>();
        for (Map.Entry<Integer, FineResponse> entry : computed.entrySet()) {
            FineResponse actual = persisted.get(entry.getKey());
            if (actual == null) {
                missing.add(entry.getValue());
            } else if (!actual.equals(entry.getValue())) {
                mismatched.add(new Mismatch(entry.getValue(), actual));
            }
        }
        for (Map.Entry<Integer, FineResponse> entry : persisted.entrySet()) {
            if (!computed.containsKey(entry.getKey())) {
                extra.add(entry.getValue());
            }
        }
        int computedCents = computed.values().stream().mapToInt(FineResponse::fineCents).sum();
        int persistedCents = persisted.values().stream().mapToInt(FineResponse::fineCents).sum();
        return new ReconciliationResponse(asOf.toString(), computed.size(), persisted.size(),
                missing.isEmpty() && extra.isEmpty() && mismatched.isEmpty(),
                missing, extra, mismatched, computedCents, persistedCents);
    }
}
