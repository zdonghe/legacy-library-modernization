package ca.library.notification.store;

import ca.library.notification.model.AuditDocument;
import ca.library.notification.model.NotificationDocument;
import com.mongodb.MongoWriteException;
import com.mongodb.client.MongoClient;
import com.mongodb.client.MongoCollection;
import com.mongodb.client.model.Filters;
import com.mongodb.client.model.Sorts;
import com.mongodb.client.model.Updates;
import com.mongodb.client.result.UpdateResult;
import org.bson.Document;
import org.bson.conversions.Bson;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * Local fallback adapter using MongoDB. Logical Cloudant databases map to
 * MongoDB databases: library_notifications (collection notifications) and
 * library_audit (collection audit). _rev is preserved as a string revision for
 * optimistic locking parity with Cloudant.
 */
public class MongoDocumentRepository implements DocumentStore {
    private final MongoClient client;
    private final String notificationsDb;
    private final String auditDb;

    public MongoDocumentRepository(MongoClient client, String notificationsDb, String auditDb) {
        this.client = client;
        this.notificationsDb = notificationsDb;
        this.auditDb = auditDb;
    }

    private MongoCollection<Document> notifications() {
        return client.getDatabase(notificationsDb).getCollection("notifications");
    }

    private MongoCollection<Document> processedEvents() {
        return client.getDatabase(notificationsDb).getCollection("processed_events");
    }

    private MongoCollection<Document> audit() {
        return client.getDatabase(auditDb).getCollection("audit");
    }

    @Override
    public void putNotification(NotificationDocument doc) {
        try {
            notifications().insertOne(toDocument(doc));
        } catch (MongoWriteException e) {
            if (e.getError().getCode() != 11000) {
                throw e;
            }
            // Idempotent insert: existing document for same event id is kept.
        }
    }

    @Override
    public Optional<NotificationDocument> findNotification(String id) {
        Document found = notifications().find(Filters.eq("_id", id)).first();
        return Optional.ofNullable(found).map(this::fromDocument);
    }

    @Override
    public NotificationDocument updateNotificationRead(String id, boolean read, String expectedRevision) {
        UpdateResult result = notifications().updateOne(
                Filters.and(Filters.eq("_id", id), Filters.eq("_rev", expectedRevision)),
                Updates.combine(Updates.set("read", read), Updates.set("_rev", nextRevision(expectedRevision))));
        if (result.getMatchedCount() == 0) {
            throw new DocumentConflictException("Revision conflict for notification " + id);
        }
        return findNotification(id).orElseThrow(() -> new DocumentConflictException("Notification disappeared: " + id));
    }

    @Override
    public PagedDocuments listNotifications(Integer memberId, int page, int size) {
        Bson filter = memberId == null ? new Document() : Filters.eq("memberId", memberId);
        long total = notifications().countDocuments(filter);
        List<NotificationDocument> items = new ArrayList<>();
        notifications().find(filter)
                .sort(Sorts.orderBy(Sorts.descending("createdAt"), Sorts.descending("_id")))
                .skip(page * size)
                .limit(size)
                .forEach(d -> items.add(fromDocument(d)));
        return new PagedDocuments(items, total);
    }

    @Override
    public void appendAudit(AuditDocument doc) {
        try {
            audit().insertOne(toDocument(doc));
        } catch (MongoWriteException e) {
            if (e.getError().getCode() == 11000) {
                throw new DocumentConflictException("Audit document already exists: " + doc.id());
            }
            throw e;
        }
    }

    @Override
    public boolean isEventProcessed(String eventId, String consumerGroup) {
        return processedEvents().find(Filters.eq("_id", processedKey(eventId, consumerGroup))).first() != null;
    }

    @Override
    public boolean markEventProcessedIfNew(String eventId, String consumerGroup) {
        Document doc = new Document("_id", processedKey(eventId, consumerGroup))
                .append("eventId", eventId)
                .append("consumerGroup", consumerGroup);
        try {
            processedEvents().insertOne(doc);
            return true;
        } catch (MongoWriteException e) {
            if (e.getError().getCode() == 11000) {
                return false;
            }
            throw e;
        }
    }

    @Override
    public long countAudit() {
        return audit().countDocuments();
    }

    private static String processedKey(String eventId, String consumerGroup) {
        return consumerGroup + ":" + eventId;
    }

    private static String nextRevision(String rev) {
        try {
            int prefix = Integer.parseInt(rev.split("-")[0]);
            return (prefix + 1) + "-local";
        } catch (Exception e) {
            return "2-local";
        }
    }

    private static Document toDocument(NotificationDocument doc) {
        return new Document("_id", doc.id())
                .append("_rev", doc.rev())
                .append("type", doc.type())
                .append("memberId", doc.memberId())
                .append("loanId", doc.loanId())
                .append("eventType", doc.eventType())
                .append("title", doc.title())
                .append("message", doc.message())
                .append("createdAt", doc.createdAt())
                .append("read", doc.read() != null && doc.read());
    }

    private NotificationDocument fromDocument(Document d) {
        return new NotificationDocument(
                d.getString("_id"), d.getString("_rev"), d.getString("type"),
                d.getInteger("memberId"), d.getInteger("loanId"), d.getString("eventType"),
                d.getString("title"), d.getString("message"), d.getString("createdAt"),
                d.getBoolean("read", false));
    }

    private static Document toDocument(AuditDocument doc) {
        return new Document("_id", doc.id())
                .append("_rev", doc.rev())
                .append("type", doc.type())
                .append("eventId", doc.eventId())
                .append("eventType", doc.eventType())
                .append("memberId", doc.memberId())
                .append("entityId", doc.entityId())
                .append("message", doc.message())
                .append("createdAt", doc.createdAt())
                .append("correlationId", doc.correlationId());
    }
}
