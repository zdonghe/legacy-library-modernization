package ca.library.notification.model;

import com.fasterxml.jackson.annotation.JsonProperty;

public record AuditDocument(
        @JsonProperty("_id") String id,
        @JsonProperty("_rev") String rev,
        String type,
        String eventId,
        String eventType,
        Integer memberId,
        String entityId,
        String message,
        String createdAt,
        String correlationId) {
}
