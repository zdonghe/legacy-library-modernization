package ca.library.legacy;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;

/**
 * Static database singleton with a new physical connection per call.
 * Deliberate tech debt: no connection pool, no transaction helper, no repository layer.
 */
public final class LegacyDatabase {
    // FIXME: replace singleton connection-per-request with a pooled DataSource.
    public static final LegacyDatabase INSTANCE = new LegacyDatabase();

    static {
        try {
            Class.forName("org.postgresql.Driver");
        } catch (ClassNotFoundException e) {
            throw new IllegalStateException("PostgreSQL JDBC driver missing", e);
        }
    }

    private LegacyDatabase() {
    }

    public Connection getConnection() throws SQLException {
        return DriverManager.getConnection(
                LegacyConfig.INSTANCE.jdbcUrl,
                LegacyConfig.INSTANCE.dbUser,
                LegacyConfig.INSTANCE.dbPassword);
    }
}
