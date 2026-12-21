package ca.library.circulation.service;

import ca.library.circulation.api.CirculationDtos.LoanResponse;
import ca.library.circulation.domain.OutboxEventEntity;
import ca.library.circulation.domain.OutboxEventRepository;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.ObjectMapper;
import org.slf4j.MDC;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

/**
 * Writes domain events into the transactional outbox in the caller's transaction.
 */
@Service
public class OutboxService {
    public static final String TOPIC = "loan-events";
    private final OutboxEventRepository repository;
    private final ObjectMapper objectMapper;

    public OutboxService(OutboxEventRepository repository, ObjectMapper objectMapper) {
        this.repository = repository;
        this.objectMapper = objectMapper;
    }

    public UUID appendLoanEvent(String eventType, LoanResponse loan) {
        UUID eventId = UUID.randomUUID();
        Map<String, Object> envelope = new LinkedHashMap<>();
        envelope.put("eventId", eventId.toString());
        envelope.put("eventType", eventType);
        envelope.put("schemaVersion", 1);
        envelope.put("occurredAt", Instant.now().toString());
        envelope.put("aggregateId", String.valueOf(loan.id()));
        envelope.put("correlationId", MDC.get("correlationId"));
        envelope.put("data", Map.of("loan", loan));
        try {
            String payload = objectMapper.writeValueAsString(envelope);
            OutboxEventEntity entity = new OutboxEventEntity(eventId, "LOAN", String.valueOf(loan.id()),
                    eventType, TOPIC, payload, Instant.now());
            repository.save(entity);
            return eventId;
        } catch (JacksonException e) {
            throw new IllegalStateException("Failed to serialize loan event", e);
        }
    }
}
