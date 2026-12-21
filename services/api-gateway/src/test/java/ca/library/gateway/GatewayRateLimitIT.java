package ca.library.gateway;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webtestclient.autoconfigure.AutoConfigureWebTestClient;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.reactive.server.WebTestClient;

import java.io.IOException;
import java.io.UncheckedIOException;

import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest(classes = ApiGatewayApplication.class, webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@AutoConfigureWebTestClient(timeout = "10000")
@Import(TestJwtConfig.class)
class GatewayRateLimitIT {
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
        registry.add("LEGACY_BASE_URL", () -> STUB.url());
        registry.add("library.gateway.routes.catalog.mode", () -> "modern");
        registry.add("library.gateway.rate-limit.requests-per-minute", () -> "1");
        registry.add("library.gateway.rate-limit.burst-capacity", () -> "2");
        registry.add("management.tracing.sampling.probability", () -> "0.0");
    }

    @Autowired
    WebTestClient client;

    @BeforeEach
    void reset() {
        STUB.reset();
    }

    @Test
    void burstThenRateLimitReturns429ProblemDetails() {
        WebTestClient memberClient = client.mutate().defaultHeader("Authorization", "Bearer member-token").build();
        for (int i = 0; i < 2; i++) {
            memberClient.get().uri("/api/v1/catalog/books")
                    .exchange().expectStatus().isOk()
                    .expectHeader().exists("X-RateLimit-Remaining");
        }
        memberClient.get().uri("/api/v1/catalog/books")
                .exchange()
                .expectStatus().isEqualTo(429)
                .expectHeader().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON)
                .expectHeader().valueEquals("Retry-After", "1")
                .expectBody()
                .jsonPath("$.code").isEqualTo("RATE_LIMITED")
                .jsonPath("$.status").isEqualTo(429);
        assertThat(STUB.requests).hasSize(2);
    }
}
