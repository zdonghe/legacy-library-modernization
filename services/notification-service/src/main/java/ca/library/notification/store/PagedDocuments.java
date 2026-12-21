package ca.library.notification.store;

import ca.library.notification.model.NotificationDocument;

import java.util.List;

public record PagedDocuments(List<NotificationDocument> items, long totalItems) {
}
