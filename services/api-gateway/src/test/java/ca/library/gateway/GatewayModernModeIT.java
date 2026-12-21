package ca.library.gateway;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.reactive.server.WebTestClient;
import org.springframework.boot.webtestclient.autoconfigure.AutoConfigureWebTestClient;

import java.io.IOException;
import java.io.UncheckedIOException;

import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest(classes = ApiGatewayApplication.class, webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@AutoConfigureWebTestClient(timeout = "10000")
@Import(TestJwtConfig.class)
class GatewayModernModeIT {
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
        registry.add("NOTIFICATION_SERVICE_URL", () -> STUB.url());
        registry.add("AI_SERVICE_URL", () -> STUB.url());
        registry.add("LEGACY_BASE_URL", () -> STUB.url());
        registry.add("library.gateway.routes.catalog.mode", () -> "modern");
        registry.add("library.gateway.routes.circulation.mode", () -> "modern");
        registry.add("library.gateway.routes.fines.mode", () -> "modern");
        registry.add("library.gateway.rate-limit.requests-per-minute", () -> "6000");
        registry.add("library.gateway.rate-limit.burst-capacity", () -> "600");
        registry.add("management.tracing.sampling.probability", () -> "0.0");
    }

    @Autowired
    WebTestClient client;

    @BeforeEach
    void reset() {
        STUB.reset();
    }

    @Test
    void modernCatalogRouteForwardsPathQueryCorrelationAndHeaders() {
        client.mutate().defaultHeader("Authorization", "Bearer member-token").build()
                .get().uri("/api/v1/catalog/books?q=Modernization&page=0&size=10")
                .header("X-Correlation-Id", "test-corr-1")
                .exchange()
                .expectStatus().isOk()
                .expectHeader().valueEquals("X-Correlation-Id", "test-corr-1")
                .expectHeader().exists("X-RateLimit-Limit")
                .expectBody().json(StubDownstream.CATALOG_BODY);
        assertThat(STUB.requests).hasSize(1);
        var recorded = STUB.requests.get(0);
        assertThat(recorded.path()).isEqualTo("/api/v1/catalog/books");
        assertThat(recorded.query()).isEqualTo("q=Modernization&page=0&size=10");
        assertThat(recorded.correlationId()).isEqualTo("test-corr-1");
    }

    @Test
    void librarianCheckoutForwardsMethodBodyIdempotencyAndAuthorization() {
        String body = "{\"memberId\":1,\"bookId\":1,\"asOf\":\"2020-03-15\"}";
        client.mutate().defaultHeader("Authorization", "Bearer librarian-token").build()
                .post().uri("/api/v1/circulation/loans/checkout")
                .header("Idempotency-Key", "it-key-1")
                .contentType(MediaType.APPLICATION_JSON).bodyValue(body)
                .exchange()
                .expectStatus().isCreated()
                .expectBody().json(StubDownstream.CHECKOUT_BODY);
        assertThat(STUB.requests).hasSize(1);
        assertThat(STUB.requests.get(0).method()).isEqualTo("POST");
        assertThat(STUB.requests.get(0).path()).isEqualTo("/api/v1/circulation/loans/checkout");
        assertThat(STUB.requests.get(0).body()).isEqualTo(body);
    }

    @Test
    void memberCannotCheckoutButCanAccessOwnEndpoints() {
        client.mutate().defaultHeader("Authorization", "Bearer member-token").build()
                .post().uri("/api/v1/circulation/loans/checkout")
                .header("Idempotency-Key", "forbidden-key")
                .contentType(MediaType.APPLICATION_JSON).bodyValue("{\"memberId\":1,\"bookId\":1}")
                .exchange()
                .expectStatus().isForbidden()
                .expectHeader().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON)
                .expectBody().jsonPath("$.code").isEqualTo("FORBIDDEN");
        assertThat(STUB.requests).isEmpty();

        client.mutate().defaultHeader("Authorization", "Bearer member-token").build()
                .get().uri("/api/v1/circulation/me/loans")
                .exchange().expectStatus().isOk();
        client.mutate().defaultHeader("Authorization", "Bearer member-token").build()
                .get().uri("/api/v1/fines/me")
                .exchange().expectStatus().isOk();
        assertThat(STUB.requests).extracting(StubDownstream.Recorded::path)
                .containsExactly("/api/v1/circulation/me/loans", "/api/v1/fines/me");
    }

    @Test
    void aiRoutesRequireLibrarian() {
        client.mutate().defaultHeader("Authorization", "Bearer member-token").build()
                .post().uri("/api/v1/ai/generate/assessment")
                .contentType(MediaType.APPLICATION_JSON).bodyValue("{}")
                .exchange().expectStatus().isForbidden()
                .expectBody().jsonPath("$.code").isEqualTo("FORBIDDEN");
        client.mutate().defaultHeader("Authorization", "Bearer librarian-token").build()
                .get().uri("/api/v1/ai/health")
                .exchange().expectStatus().isOk()
                .expectBody().jsonPath("$.status").isEqualTo("ok");
    }

    @Test
    void unauthenticatedReturnsProblemDetails401() {
        client.get().uri("/api/v1/catalog/books")
                .exchange()
                .expectStatus().isUnauthorized()
                .expectHeader().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON)
                .expectBody()
                .jsonPath("$.status").isEqualTo(401)
                .jsonPath("$.code").isEqualTo("UNAUTHORIZED")
                .jsonPath("$.type").isEqualTo("https://library.example/problems/unauthorized");
        assertThat(STUB.requests).isEmpty();
    }

    @Test
    void unknownRouteReturnsProblemDetails404() {
        client.mutate().defaultHeader("Authorization", "Bearer librarian-token").build()
                .get().uri("/api/v1/unknown/resource")
                .exchange()
                .expectStatus().isNotFound()
                .expectHeader().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON)
                .expectBody()
                .jsonPath("$.status").isEqualTo(404)
                .jsonPath("$.code").isEqualTo("NOT_FOUND");
    }
}
