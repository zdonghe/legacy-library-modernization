package ca.library.notification.store;

import ca.library.notification.model.AuditDocument;
import ca.library.notification.model.NotificationDocument;

import java.util.Optional;

/**
 * Document-store abstraction with two adapters:
 *  - MongoDocumentRepository (local fallback, default when DOCUMENT_STORE_MODE=mongo)
 *  - CloudantDocumentRepository (IBM Cloudant HTTP API when DOCUMENT_STORE_MODE=cloudant)
 *
 * Audit documents are append-only. Mutable notification documents use _rev
 * optimistic locking; conflicting revisions raise DocumentConflictException.
 */
public interface DocumentStore {
    void putNotification(NotificationDocument document);

    Optional<NotificationDocument> findNotification(String id);

    NotificationDocument updateNotificationRead(String id, boolean read, String expectedRevision);

    PagedDocuments listNotifications(Integer memberId, int page, int size);

    void appendAudit(AuditDocument document);

    boolean isEventProcessed(String eventId, String consumerGroup);

    boolean markEventProcessedIfNew(String eventId, String consumerGroup);

    long countAudit();
}
