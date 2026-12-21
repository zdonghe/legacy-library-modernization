package ca.library.notification.store;

import ca.library.notification.model.AuditDocument;
import ca.library.notification.model.NotificationDocument;
import tools.jackson.databind.ObjectMapper;
import org.springframework.http.MediaType;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;

/**
 * IBM Cloudant adapter using the Cloudant HTTP document API.
 * Mutable notifications use If-Match + _rev optimistic locking; audit docs are
 * create-only (PUT without an existing _rev; conflicts are reported). Event
 * idempotency markers are stored as processed_event documents in the
 * notifications database. Live IBM Cloudant verification evidence is stored
 * under docs/evidence/cloudant-*.json; HTTP behaviour is also covered by
 * MockRestServiceServer tests.
 */
public class CloudantDocumentRepository implements DocumentStore {
    private static final Map<String, List<String>> REQUIRED_INDEXES = new LinkedHashMap<>();

    static {
        REQUIRED_INDEXES.put("notifications-by-type-created-at", List.of("type", "createdAt"));
        REQUIRED_INDEXES.put("notifications-by-type-member-created-at", List.of("type", "memberId", "createdAt"));
    }

    private final RestClient restClient;
    private final ObjectMapper objectMapper;
    private final String notificationsDb;
    private final String auditDb;

    public CloudantDocumentRepository(RestClient restClient, ObjectMapper objectMapper,
                                      String notificationsDb, String auditDb) {
        this.restClient = restClient;
        this.objectMapper = objectMapper;
        this.notificationsDb = notificationsDb;
        this.auditDb = auditDb;
    }

    /**
     * Ensures the Cloudant Query indexes used by notification listing exist.
     * Existing indexes are detected by name, so startup is idempotent.
     */
    public void ensureIndexes() {
        @SuppressWarnings("unchecked")
        Map<String, Object> indexInfo = restClient.get().uri("/{db}/_index", notificationsDb)
                .retrieve().body(Map.class);
        Set<String> existing = new LinkedHashSet<>();
        if (indexInfo != null && indexInfo.get("indexes") instanceof List<?> indexes) {
            for (Object item : indexes) {
                if (item instanceof Map<?, ?> index && index.get("name") instanceof String name) {
                    existing.add(name);
                }
            }
        }
        for (Map.Entry<String, List<String>> entry : REQUIRED_INDEXES.entrySet()) {
            if (existing.contains(entry.getKey())) {
                continue;
            }
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("index", Map.of("fields", entry.getValue()));
            body.put("name", entry.getKey());
            body.put("type", "json");
            restClient.post().uri("/{db}/_index", notificationsDb)
                    .contentType(MediaType.APPLICATION_JSON).body(body)
                    .retrieve().toBodilessEntity();
        }
    }

    @Override
    public void putNotification(NotificationDocument doc) {
        Map<String, Object> body = notificationMap(doc, false);
        try {
            restClient.put().uri("/{db}/{id}", notificationsDb, doc.id())
                    .contentType(MediaType.APPLICATION_JSON).body(body)
                    .retrieve().toBodilessEntity();
        } catch (HttpClientErrorException.Conflict ignored) {
            // Idempotent create: already stored for this event id.
        }
    }

    @Override
    public Optional<NotificationDocument> findNotification(String id) {
        try {
            @SuppressWarnings("unchecked")
            Map<String, Object> body = restClient.get().uri("/{db}/{id}", notificationsDb, id)
                    .retrieve().body(Map.class);
            return Optional.ofNullable(body).map(m -> objectMapper.convertValue(m, NotificationDocument.class));
        } catch (HttpClientErrorException.NotFound e) {
            return Optional.empty();
        }
    }

    @Override
    public NotificationDocument updateNotificationRead(String id, boolean read, String expectedRevision) {
        NotificationDocument existing = findNotification(id)
                .orElseThrow(() -> new DocumentConflictException("Notification not found: " + id));
        Map<String, Object> body = notificationMap(new NotificationDocument(
                existing.id(), expectedRevision, existing.type(), existing.memberId(), existing.loanId(),
                existing.eventType(), existing.title(), existing.message(), existing.createdAt(), read), true);
        try {
            @SuppressWarnings("unchecked")
            Map<String, Object> result = restClient.put().uri("/{db}/{id}", notificationsDb, id)
                    .header("If-Match", expectedRevision)
                    .contentType(MediaType.APPLICATION_JSON).body(body)
                    .retrieve().body(Map.class);
            String newRev = result != null && result.get("rev") != null ? String.valueOf(result.get("rev")) : expectedRevision;
            return new NotificationDocument(existing.id(), newRev, existing.type(), existing.memberId(),
                    existing.loanId(), existing.eventType(), existing.title(), existing.message(),
                    existing.createdAt(), read);
        } catch (HttpClientErrorException.Conflict e) {
            throw new DocumentConflictException("Revision conflict for notification " + id);
        }
    }

    @Override
    public PagedDocuments listNotifications(Integer memberId, int page, int size) {
        Map<String, Object> selector = new LinkedHashMap<>();
        selector.put("type", "notification");
        if (memberId != null) {
            selector.put("memberId", memberId);
        }
        Map<String, Object> query = new LinkedHashMap<>();
        query.put("selector", selector);
        query.put("sort", List.of(Map.of("createdAt", "desc")));
        query.put("limit", size);
        query.put("skip", page * size);
        @SuppressWarnings("unchecked")
        Map<String, Object> result = restClient.post().uri("/{db}/_find", notificationsDb)
                .contentType(MediaType.APPLICATION_JSON).body(query).retrieve().body(Map.class);
        List<NotificationDocument> items = new ArrayList<>();
        if (result != null && result.get("docs") instanceof List<?> docs) {
            for (Object item : docs) {
                items.add(objectMapper.convertValue(item, NotificationDocument.class));
            }
        }
        long total = countNotifications(selector);
        return new PagedDocuments(items, total);
    }

    private long countNotifications(Map<String, Object> selector) {
        Map<String, Object> query = new LinkedHashMap<>();
        query.put("selector", selector);
        query.put("fields", List.of("_id"));
        query.put("limit", 10000);
        @SuppressWarnings("unchecked")
        Map<String, Object> result = restClient.post().uri("/{db}/_find", notificationsDb)
                .contentType(MediaType.APPLICATION_JSON).body(query).retrieve().body(Map.class);
        if (result != null && result.get("docs") instanceof List<?> docs) {
            return docs.size();
        }
        return 0;
    }

    @Override
    public void appendAudit(AuditDocument doc) {
        Map<String, Object> body = auditMap(doc);
        body.remove("_rev");
        try {
            restClient.put().uri("/{db}/{id}", auditDb, doc.id())
                    .contentType(MediaType.APPLICATION_JSON).body(body)
                    .retrieve().toBodilessEntity();
        } catch (HttpClientErrorException.Conflict e) {
            throw new DocumentConflictException("Audit document already exists: " + doc.id());
        }
    }

    @Override
    public boolean isEventProcessed(String eventId, String consumerGroup) {
        String id = processedKey(eventId, consumerGroup);
        try {
            restClient.get().uri("/{db}/{id}", notificationsDb, id).retrieve().toBodilessEntity();
            return true;
        } catch (HttpClientErrorException.NotFound e) {
            return false;
        }
    }

    @Override
    public boolean markEventProcessedIfNew(String eventId, String consumerGroup) {
        String id = processedKey(eventId, consumerGroup);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("_id", id);
        body.put("type", "processed_event");
        body.put("eventId", eventId);
        body.put("consumerGroup", consumerGroup);
        try {
            restClient.put().uri("/{db}/{id}", notificationsDb, id)
                    .contentType(MediaType.APPLICATION_JSON).body(body)
                    .retrieve().toBodilessEntity();
            return true;
        } catch (HttpClientErrorException.Conflict e) {
            return false;
        }
    }

    @Override
    public long countAudit() {
        @SuppressWarnings("unchecked")
        Map<String, Object> info = restClient.get().uri("/{db}", auditDb).retrieve().body(Map.class);
        if (info != null && info.get("doc_count") instanceof Number n) {
            return n.longValue();
        }
        return 0;
    }

    private static String processedKey(String eventId, String consumerGroup) {
        return "processed-" + consumerGroup + "-" + eventId;
    }

    private static Map<String, Object> notificationMap(NotificationDocument doc, boolean includeRevision) {
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("_id", doc.id());
        if (includeRevision && doc.rev() != null) {
            map.put("_rev", doc.rev());
        }
        map.put("type", doc.type());
        map.put("memberId", doc.memberId());
        map.put("loanId", doc.loanId());
        map.put("eventType", doc.eventType());
        map.put("title", doc.title());
        map.put("message", doc.message());
        map.put("createdAt", doc.createdAt());
        map.put("read", doc.read() != null && doc.read());
        return map;
    }

    private static Map<String, Object> auditMap(AuditDocument doc) {
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("_id", doc.id());
        if (doc.rev() != null) {
            map.put("_rev", doc.rev());
        }
        map.put("type", doc.type());
        map.put("eventId", doc.eventId());
        map.put("eventType", doc.eventType());
        map.put("memberId", doc.memberId());
        map.put("entityId", doc.entityId());
        map.put("message", doc.message());
        map.put("createdAt", doc.createdAt());
        map.put("correlationId", doc.correlationId());
        return map;
    }
}
