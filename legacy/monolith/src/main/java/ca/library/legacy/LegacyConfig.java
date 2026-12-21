package ca.library.legacy;

/**
 * Legacy configuration singleton.
 *
 * Deliberate tech debt (documented in docs/assessment/tech-debt.md):
 * hardcoded fallback paths, mixed environment/system-property sources, and
 * no validation or typed configuration binding.
 */
public final class LegacyConfig {
    // TODO: externalize paths into validated typed configuration.
    public static final LegacyConfig INSTANCE = new LegacyConfig();

    public final String jdbcUrl;
    public final String dbUser;
    public final String dbPassword;
    public final int port;
    public final String finesFile;
    public final String notificationLogFile;

    private LegacyConfig() {
        this.jdbcUrl = env("LEGACY_DB_URL", "jdbc:postgresql://localhost:5432/legacy_db");
        this.dbUser = env("POSTGRES_USER", "postgres");
        this.dbPassword = env("POSTGRES_PASSWORD", "");
        this.port = Integer.parseInt(env("LEGACY_MONOLITH_PORT", "8088"));
        // Hardcoded relative path assumption: process must be started from legacy/monolith or repo root.
        this.finesFile = env("LEGACY_FINES_FILE", System.getProperty("user.dir") + "/legacy/cobol-fines/work/fines.dat");
        this.notificationLogFile = env("LEGACY_NOTIFICATION_LOG", System.getProperty("java.io.tmpdir") + "/library-legacy-notifications.log");
    }

    private static String env(String key, String fallback) {
        String system = System.getProperty(key);
        if (system != null && !system.trim().isEmpty()) {
            return system.trim();
        }
        String value = System.getenv(key);
        return (value == null || value.trim().isEmpty()) ? fallback : value.trim();
    }
}
