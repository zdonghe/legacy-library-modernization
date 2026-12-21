package ca.library.gateway;

import ca.library.gateway.support.DomainPaths;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class DomainPathsTest {

    @Test
    void extractsDomainFromApiPath() {
        assertThat(DomainPaths.domainFor("/api/v1/catalog/books/1")).isEqualTo("catalog");
        assertThat(DomainPaths.domainFor("/api/v1/circulation/loans/overdue")).isEqualTo("circulation");
        assertThat(DomainPaths.domainFor("/api/v1/fines/me")).isEqualTo("fines");
        assertThat(DomainPaths.domainFor("/api/v1/notifications/me")).isEqualTo("notifications");
        assertThat(DomainPaths.domainFor("/api/v1/ai/health")).isEqualTo("ai");
        assertThat(DomainPaths.domainFor("/api/v1/unknown/x")).isNull();
        assertThat(DomainPaths.domainFor("/actuator/health")).isNull();
    }

    @Test
    void rewritesLegacyPath() {
        assertThat(DomainPaths.toLegacyPath("/api/v1/catalog/books")).isEqualTo("/legacy/api/catalog/books");
        assertThat(DomainPaths.toLegacyPath("/api/v1/fines/import")).isEqualTo("/legacy/api/fines/import");
    }

    @Test
    void legacySupportedOnlyForExistingDomains() {
        assertThat(DomainPaths.supportsLegacy("catalog")).isTrue();
        assertThat(DomainPaths.supportsLegacy("circulation")).isTrue();
        assertThat(DomainPaths.supportsLegacy("fines")).isTrue();
        assertThat(DomainPaths.supportsLegacy("notifications")).isFalse();
        assertThat(DomainPaths.supportsLegacy("ai")).isFalse();
    }

    @Test
    void canarySelectionIsDeterministicAndBounded() {
        assertThat(DomainPaths.canarySelectsModern("catalog", "/api/v1/catalog/books", "k", 0)).isFalse();
        assertThat(DomainPaths.canarySelectsModern("catalog", "/api/v1/catalog/books", "k", 100)).isTrue();
        boolean first = DomainPaths.canarySelectsModern("catalog", "/api/v1/catalog/books", "k", 50);
        for (int i = 0; i < 5; i++) {
            assertThat(DomainPaths.canarySelectsModern("catalog", "/api/v1/catalog/books", "k", 50)).isEqualTo(first);
        }
    }
}
