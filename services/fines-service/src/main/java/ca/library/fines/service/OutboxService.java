package ca.library.fines.service;

import ca.library.fines.api.FinesDtos.FineResponse;
import ca.library.fines.domain.OutboxEventEntity;
import ca.library.fines.domain.OutboxEventRepository;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.ObjectMapper;
import org.slf4j.MDC;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

@Service
public class OutboxService {
    public static final String TOPIC = "fine-events";
    private final OutboxEventRepository repository;
    private final ObjectMapper objectMapper;

    public OutboxService(OutboxEventRepository repository, ObjectMapper objectMapper) {
        this.repository = repository;
        this.objectMapper = objectMapper;
    }

    public UUID appendFineEvent(String eventType, FineResponse fine) {
        UUID eventId = UUID.randomUUID();
        String aggregateId = fine.loanId() + "-" + fine.asOf();
        Map<String, Object> envelope = new LinkedHashMap<>();
        envelope.put("eventId", eventId.toString());
        envelope.put("eventType", eventType);
        envelope.put("schemaVersion", 1);
        envelope.put("occurredAt", Instant.now().toString());
        envelope.put("aggregateId", aggregateId);
        envelope.put("correlationId", MDC.get("correlationId"));
        envelope.put("data", Map.of("fine", fine));
        try {
            String payload = objectMapper.writeValueAsString(envelope);
            repository.save(new OutboxEventEntity(eventId, "FINE", aggregateId, eventType, TOPIC, payload, Instant.now()));
            return eventId;
        } catch (JacksonException e) {
            throw new IllegalStateException("Failed to serialize fine event", e);
        }
    }
}
