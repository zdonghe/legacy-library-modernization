package ca.library.gateway;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webtestclient.autoconfigure.AutoConfigureWebTestClient;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.reactive.server.WebTestClient;

import java.io.IOException;
import java.io.UncheckedIOException;

import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest(classes = ApiGatewayApplication.class, webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@AutoConfigureWebTestClient(timeout = "10000")
@Import(TestJwtConfig.class)
class GatewayLegacyModeIT {
    static final StubDownstream STUB = createStub();

    private static StubDownstream createStub() {
        try {
            return new StubDownstream();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry registry) {
        registry.add("CATALOG_SERVICE_URL", () -> STUB.url());
        registry.add("CIRCULATION_SERVICE_URL", () -> STUB.url());
        registry.add("FINES_SERVICE_URL", () -> STUB.url());
        registry.add("LEGACY_BASE_URL", () -> STUB.url());
        registry.add("library.gateway.routes.catalog.mode", () -> "legacy");
        registry.add("library.gateway.routes.circulation.mode", () -> "legacy");
        registry.add("library.gateway.routes.fines.mode", () -> "legacy");
        registry.add("management.tracing.sampling.probability", () -> "0.0");
    }

    @Autowired
    WebTestClient client;

    @BeforeEach
    void reset() {
        STUB.reset();
    }

    @Test
    void legacyModeRewritesApiV1CatalogPathToLegacyMonolith() {
        client.mutate().defaultHeader("Authorization", "Bearer member-token").build()
                .get().uri("/api/v1/catalog/books?q=Library&field=title")
                .header("X-Correlation-Id", "legacy-corr-1")
                .exchange()
                .expectStatus().isOk()
                .expectHeader().valueEquals("X-Correlation-Id", "legacy-corr-1")
                .expectBody().json(StubDownstream.CATALOG_BODY);
        assertThat(STUB.requests).hasSize(1);
        assertThat(STUB.requests.get(0).method()).isEqualTo("GET");
        assertThat(STUB.requests.get(0).path()).isEqualTo("/legacy/api/catalog/books");
        assertThat(STUB.requests.get(0).query()).isEqualTo("q=Library&field=title");
    }

    @Test
    void legacyModeCanaryPercentZeroBehavesAsLegacy() {
        client.mutate().defaultHeader("Authorization", "Bearer member-token").build()
                .get().uri("/api/v1/fines/me")
                .exchange().expectStatus().isOk();
        assertThat(STUB.requests.get(0).path()).isEqualTo("/legacy/api/fines/me");
    }
}
