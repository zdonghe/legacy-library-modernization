package ca.library.notification.service;

import ca.library.notification.api.NotificationDtos.NotificationResponse;
import ca.library.notification.api.NotificationDtos.PagedNotificationsResponse;
import ca.library.notification.model.AuditDocument;
import ca.library.notification.model.NotificationDocument;
import ca.library.notification.store.DocumentConflictException;
import ca.library.notification.store.DocumentStore;
import ca.library.notification.store.PagedDocuments;
import ca.library.notification.web.DomainException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

@Service
public class NotificationService {
    private static final Logger log = LoggerFactory.getLogger(NotificationService.class);
    public static final String CONSUMER_GROUP = "notification-service";
    private final DocumentStore store;
    private final ObjectMapper objectMapper;
    private final KafkaTemplate<String, String> kafkaTemplate;
    private final EmailNotifier emailNotifier;
    private final String notificationEventsTopic;

    public NotificationService(DocumentStore store, ObjectMapper objectMapper,
                               KafkaTemplate<String, String> kafkaTemplate,
                               EmailNotifier emailNotifier,
                               @Value("${kafka.topics.notification-events:notification-events}") String notificationEventsTopic) {
        this.store = store;
        this.objectMapper = objectMapper;
        this.kafkaTemplate = kafkaTemplate;
        this.emailNotifier = emailNotifier;
        this.notificationEventsTopic = notificationEventsTopic;
    }

    public PagedNotificationsResponse listNotifications(Integer memberId, int page, int size) {
        if (page < 0 || size < 1 || size > 50) {
            throw new DomainException(400, "VALIDATION_ERROR", "Invalid pagination");
        }
        PagedDocuments result = store.listNotifications(memberId, page, size);
        long total = result.totalItems();
        int totalPages = total == 0 ? 0 : (int) ((total + size - 1) / size);
        return new PagedNotificationsResponse(
                result.items().stream().map(NotificationResponse::from).toList(),
                page, size, total, totalPages);
    }

    public NotificationResponse markRead(String id, boolean read, String expectedRevision, boolean librarian, Integer callerMemberId) {
        Optional<NotificationDocument> existing = store.findNotification(id);
        if (existing.isEmpty()) {
            throw new DomainException(404, "NOTIFICATION_NOT_FOUND", "Notification " + id + " does not exist");
        }
        if (!librarian && (callerMemberId == null || !callerMemberId.equals(existing.get().memberId()))) {
            throw new DomainException(403, "FORBIDDEN", "Members may only update their own notifications");
        }
        try {
            return NotificationResponse.from(store.updateNotificationRead(id, read, expectedRevision));
        } catch (DocumentConflictException e) {
            throw new DomainException(409, "REVISION_CONFLICT", "Notification revision does not match current _rev");
        }
    }

    /**
     * Handles one loan/fine event with at-least-once idempotency:
     * processed marker lookup -> idempotent notification insert -> append-only
     * audit insert (duplicate tolerated as already appended) -> mark processed ->
     * publish NotificationCreated (best effort).
     */
    public boolean handleEvent(String payload) {
        EventView event = parseEvent(payload);
        if (store.isEventProcessed(event.eventId(), CONSUMER_GROUP)) {
            return false;
        }
        String notificationId = "notif-" + event.eventId();
        String auditId = "audit-" + event.eventId();
        String createdAt = Instant.now().toString();
        NotificationContent content = contentFor(event);
        NotificationDocument notification = new NotificationDocument(
                notificationId, "1-cloudant", "notification", content.memberId(), content.loanId(),
                event.eventType(), content.title(), content.message(), createdAt, false);
        store.putNotification(notification);
        try {
            store.appendAudit(new AuditDocument(
                    auditId, "1-cloudant", "audit", event.eventId(), event.eventType(), content.memberId(),
                    event.aggregateId(), content.message(), createdAt, event.correlationId()));
        } catch (DocumentConflictException alreadyAppended) {
            log.debug("Audit document {} already exists; continuing idempotent replay", auditId);
        }
        if (!store.markEventProcessedIfNew(event.eventId(), CONSUMER_GROUP)) {
            return false;
        }
        publishNotificationCreated(notification);
        emailNotifier.send("[Library] " + content.title(), content.message());
        return true;
    }

    private void publishNotificationCreated(NotificationDocument notification) {
        Map<String, Object> envelope = new LinkedHashMap<>();
        envelope.put("eventId", UUID.randomUUID().toString());
        envelope.put("eventType", "NotificationCreated");
        envelope.put("schemaVersion", 1);
        envelope.put("occurredAt", Instant.now().toString());
        envelope.put("aggregateId", notification.id());
        envelope.put("correlationId", null);
        envelope.put("data", Map.of("notification", NotificationResponse.from(notification)));
        try {
            String json = objectMapper.writeValueAsString(envelope);
            kafkaTemplate.send(notificationEventsTopic, notification.id(), json);
        } catch (Exception ex) {
            // Metadata/publish failure must not lose the stored notification.
            log.warn("NotificationCreated publish failed for {}: {}", notification.id(), ex.getMessage());
        }
    }

    private EventView parseEvent(String payload) {
        JsonNode root;
        try {
            root = objectMapper.readTree(payload);
        } catch (Exception e) {
            throw new IllegalArgumentException("Event payload is not valid JSON", e);
        }
        String eventId = root.path("eventId").asText("");
        String eventType = root.path("eventType").asText("");
        if (eventId.isBlank() || eventType.isBlank()) {
            throw new IllegalArgumentException("Event envelope requires eventId and eventType");
        }
        try {
            UUID.fromString(eventId);
        } catch (IllegalArgumentException e) {
            throw new IllegalArgumentException("Event eventId must be a UUID", e);
        }
        String aggregateId = root.path("aggregateId").asText("");
        String correlationId = root.hasNonNull("correlationId") ? root.get("correlationId").asText() : null;
        return new EventView(eventId, eventType, aggregateId, correlationId, root.path("data"));
    }

    private NotificationContent contentFor(EventView event) {
        return switch (event.eventType()) {
            case "LoanCheckedOut", "LoanReturned", "LoanRenewed" -> loanContent(event);
            case "FineRecorded", "FineImported" -> fineContent(event);
            default -> throw new IllegalArgumentException("Unsupported event type: " + event.eventType());
        };
    }

    private NotificationContent loanContent(EventView event) {
        JsonNode loan = event.data().path("loan");
        int loanId = requiredInt(loan, "id");
        int memberId = requiredInt(loan, "memberId");
        String title = requiredText(loan, "bookTitle");
        return switch (event.eventType()) {
            case "LoanCheckedOut" -> new NotificationContent(memberId, loanId, "Book checked out",
                    "\"" + title + "\" checked out; due " + requiredText(loan, "dueAt") + ".");
            case "LoanReturned" -> new NotificationContent(memberId, loanId, "Book returned",
                    "\"" + title + "\" returned on " + requiredText(loan, "returnedAt") + ".");
            case "LoanRenewed" -> new NotificationContent(memberId, loanId, "Loan renewed",
                    "\"" + title + "\" renewed; new due date " + requiredText(loan, "dueAt") + ".");
            default -> throw new IllegalArgumentException("Unexpected loan event " + event.eventType());
        };
    }

    private NotificationContent fineContent(EventView event) {
        JsonNode fine = event.data().path("fine");
        int loanId = requiredInt(fine, "loanId");
        int memberId = requiredInt(fine, "memberId");
        int cents = requiredInt(fine, "fineCents");
        String asOf = requiredText(fine, "asOf");
        BigDecimal dollars = BigDecimal.valueOf(cents, 2);
        return new NotificationContent(memberId, loanId, "Fine recorded",
                "Fine of CAD $" + dollars.toPlainString() + " recorded for loan " + loanId + " as of " + asOf + ".");
    }

    private static int requiredInt(JsonNode node, String field) {
        JsonNode value = node.get(field);
        if (value == null || !value.isIntegralNumber()) {
            throw new IllegalArgumentException("Event field " + field + " must be an integer");
        }
        return value.asInt();
    }

    private static String requiredText(JsonNode node, String field) {
        JsonNode value = node.get(field);
        if (value == null || !value.isTextual() || value.asText().isBlank()) {
            throw new IllegalArgumentException("Event field " + field + " is required");
        }
        return value.asText();
    }

    private record EventView(String eventId, String eventType, String aggregateId, String correlationId, JsonNode data) {
    }

    private record NotificationContent(int memberId, int loanId, String title, String message) {
    }
}
