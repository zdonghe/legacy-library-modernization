package ca.library.legacy;

import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintWriter;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import java.sql.Types;
import java.time.Instant;

/**
 * Synchronous "notification" dispatcher.
 *
 * Deliberate tech debt: callers block on JDBC audit insert and direct file I/O;
 * a notification failure can surface as a business-operation failure. There is
 * no event bus, no retry, no outbox, and no consumer idempotency.
 */
public final class NotificationDispatcher {
    // TODO: make notification delivery asynchronous and retryable.
    public static final NotificationDispatcher INSTANCE = new NotificationDispatcher();

    private NotificationDispatcher() {
    }

    public void send(String eventType, String entityId, Integer memberId, String message) {
        insertAudit(eventType, entityId, memberId, message);
        appendNotificationFile(eventType, entityId, memberId, message);
    }

    private void insertAudit(String eventType, String entityId, Integer memberId, String message) {
        String sql = "INSERT INTO legacy_audit (event_type, entity_id, member_id, message) VALUES (?, ?, ?, ?)";
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection();
             PreparedStatement statement = connection.prepareStatement(sql)) {
            statement.setString(1, eventType);
            statement.setString(2, entityId);
            if (memberId == null) {
                statement.setNull(3, Types.INTEGER);
            } else {
                statement.setInt(3, memberId);
            }
            statement.setString(4, message);
            statement.executeUpdate();
        } catch (SQLException e) {
            throw new IllegalStateException("Legacy synchronous audit notification failed", e);
        }
    }

    private void appendNotificationFile(String eventType, String entityId, Integer memberId, String message) {
        String path = LegacyConfig.INSTANCE.notificationLogFile;
        try (PrintWriter out = new PrintWriter(new FileWriter(path, true))) {
            out.println(Instant.now() + " | " + eventType + " | " + entityId + " | member=" + memberId + " | " + message);
        } catch (IOException e) {
            // Inconsistent legacy error handling: swallowed here, thrown in the audit insert above.
            System.err.println("Legacy notification file write failed: " + e.getMessage());
        }
    }
}
