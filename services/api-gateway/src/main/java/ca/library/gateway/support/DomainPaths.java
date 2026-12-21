package ca.library.gateway.support;

import java.util.Set;

public final class DomainPaths {
    public static final Set<String> STRANGLER_DOMAINS = Set.of("catalog", "circulation", "fines");
    public static final Set<String> ALL_DOMAINS = Set.of("catalog", "circulation", "fines", "notifications", "ai");

    private DomainPaths() {
    }

    /** Returns the domain from /api/v1/{domain}/... or null. */
    public static String domainFor(String path) {
        if (path == null || !path.startsWith("/api/v1/")) {
            return null;
        }
        String rest = path.substring("/api/v1/".length());
        int slash = rest.indexOf('/');
        String candidate = slash >= 0 ? rest.substring(0, slash) : rest;
        return ALL_DOMAINS.contains(candidate) ? candidate : null;
    }

    public static boolean supportsLegacy(String domain) {
        return STRANGLER_DOMAINS.contains(domain);
    }

    /** /api/v1/catalog/books -> /legacy/api/catalog/books */
    public static String toLegacyPath(String path) {
        if (!path.startsWith("/api/v1/")) {
            throw new IllegalArgumentException("Not an /api/v1 path: " + path);
        }
        return "/legacy/api/" + path.substring("/api/v1/".length());
    }

    public static boolean canarySelectsModern(String domain, String path, String canaryKey, int modernPercent) {
        if (modernPercent <= 0) {
            return false;
        }
        if (modernPercent >= 100) {
            return true;
        }
        String key = domain + "|" + (canaryKey == null || canaryKey.isBlank() ? path : canaryKey);
        int bucket = Math.floorMod(key.hashCode(), 100);
        return bucket < modernPercent;
    }
}
