package ca.library.notification.api;

import ca.library.notification.model.NotificationDocument;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

import java.util.List;

public final class NotificationDtos {
    private NotificationDtos() {
    }

    public record NotificationResponse(
            String id,
            String revision,
            Integer memberId,
            Integer loanId,
            String eventType,
            String title,
            String message,
            String createdAt,
            boolean read) {

        public static NotificationResponse from(NotificationDocument doc) {
            return new NotificationResponse(doc.id(), doc.rev(), doc.memberId(), doc.loanId(), doc.eventType(),
                    doc.title(), doc.message(), doc.createdAt(), doc.read() != null && doc.read());
        }
    }

    public record PagedNotificationsResponse(
            List<NotificationResponse> items,
            int page,
            int size,
            long totalItems,
            int totalPages) {
    }

    public record MarkReadRequest(@NotNull Boolean read, @NotBlank String revision) {
    }
}
