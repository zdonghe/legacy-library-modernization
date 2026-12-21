package ca.library.notification.model;

import com.fasterxml.jackson.annotation.JsonProperty;

public record NotificationDocument(
        @JsonProperty("_id") String id,
        @JsonProperty("_rev") String rev,
        String type,
        Integer memberId,
        Integer loanId,
        String eventType,
        String title,
        String message,
        String createdAt,
        Boolean read) {
}
