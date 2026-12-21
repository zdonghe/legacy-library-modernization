package ca.library.fines.service;

import ca.library.fines.domain.LoanProjectionEntity;
import ca.library.fines.domain.LoanProjectionRepository;
import ca.library.fines.domain.ProcessedEventEntity;
import ca.library.fines.domain.ProcessedEventRepository;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;

/**
 * At-least-once consumer logic for loan-events. Upserts the local read model
 * used by fines calculation/reconciliation and records processed event ids
 * for idempotency.
 */
@Service
public class LoanEventConsumerService {
    public static final String CONSUMER_GROUP = "fines-service";
    private final ProcessedEventRepository processedEventRepository;
    private final LoanProjectionRepository projectionRepository;
    private final ObjectMapper objectMapper;

    public LoanEventConsumerService(ProcessedEventRepository processedEventRepository,
                                    LoanProjectionRepository projectionRepository,
                                    ObjectMapper objectMapper) {
        this.processedEventRepository = processedEventRepository;
        this.projectionRepository = projectionRepository;
        this.objectMapper = objectMapper;
    }

    @Transactional
    public boolean consume(String payload) {
        JsonNode root;
        try {
            root = objectMapper.readTree(payload);
        } catch (Exception e) {
            throw new IllegalArgumentException("Loan event payload is not valid JSON", e);
        }
        String eventIdRaw = root.path("eventId").asText("");
        if (eventIdRaw.isBlank()) {
            throw new IllegalArgumentException("Loan event is missing eventId");
        }
        UUID eventId;
        try {
            eventId = UUID.fromString(eventIdRaw);
        } catch (IllegalArgumentException e) {
            throw new IllegalArgumentException("Loan event eventId is not a UUID", e);
        }
        if (processedEventRepository.existsById(eventId)) {
            return false;
        }
        JsonNode loan = root.path("data").path("loan");
        if (loan.isMissingNode() || loan.isNull()) {
            throw new IllegalArgumentException("Loan event is missing data.loan");
        }
        int loanId = requiredInt(loan, "id");
        int memberId = requiredInt(loan, "memberId");
        int bookId = requiredInt(loan, "bookId");
        String bookTitle = requiredText(loan, "bookTitle");
        LocalDate checkedOutAt = LocalDate.parse(requiredText(loan, "checkedOutAt"));
        LocalDate dueAt = LocalDate.parse(requiredText(loan, "dueAt"));
        LocalDate returnedAt = loan.hasNonNull("returnedAt") ? LocalDate.parse(loan.get("returnedAt").asText()) : null;
        int renewalCount = requiredInt(loan, "renewalCount");
        String status = requiredText(loan, "status");
        Instant now = Instant.now();

        LoanProjectionEntity entity = projectionRepository.findById(loanId)
                .orElseGet(() -> new LoanProjectionEntity(loanId, memberId, bookId, bookTitle,
                        checkedOutAt, dueAt, returnedAt, renewalCount, status, now));
        entity.setMemberId(memberId);
        entity.setBookId(bookId);
        entity.setBookTitle(bookTitle);
        entity.setCheckedOutAt(checkedOutAt);
        entity.setDueAt(dueAt);
        entity.setReturnedAt(returnedAt);
        entity.setRenewalCount(renewalCount);
        entity.setStatus(status);
        entity.setUpdatedAt(now);
        projectionRepository.save(entity);
        processedEventRepository.save(new ProcessedEventEntity(eventId, CONSUMER_GROUP, now));
        return true;
    }

    private static int requiredInt(JsonNode node, String field) {
        JsonNode value = node.get(field);
        if (value == null || !value.isIntegralNumber()) {
            throw new IllegalArgumentException("Loan event field " + field + " must be an integer");
        }
        return value.asInt();
    }

    private static String requiredText(JsonNode node, String field) {
        JsonNode value = node.get(field);
        if (value == null || !value.isTextual() || value.asText().isBlank()) {
            throw new IllegalArgumentException("Loan event field " + field + " is required");
        }
        return value.asText();
    }
}
