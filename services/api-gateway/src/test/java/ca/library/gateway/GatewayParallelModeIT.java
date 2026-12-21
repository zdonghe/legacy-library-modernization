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
class GatewayParallelModeIT {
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
        registry.add("library.gateway.routes.catalog.mode", () -> "parallel");
        registry.add("library.gateway.routes.circulation.mode", () -> "parallel");
        registry.add("library.gateway.routes.fines.mode", () -> "modern");
        registry.add("library.gateway.rate-limit.requests-per-minute", () -> "6000");
        registry.add("library.gateway.rate-limit.burst-capacity", () -> "600");
        registry.add("management.tracing.sampling.probability", () -> "0.0");
    }

    @Autowired
    WebTestClient client;
    @Autowired
    ca.library.gateway.parallel.ParallelRunRecorder recorder;

    @BeforeEach
    void reset() {
        STUB.reset();
        recorder.clear();
    }

    @Test
    void parallelGetMirrorsBothTargetsAndRecordsMatchingDiff() {
        client.mutate().defaultHeader("Authorization", "Bearer member-token").build()
                .get().uri("/api/v1/catalog/books?q=Library")
                .exchange()
                .expectStatus().isOk()
                .expectHeader().valueEquals("X-Parallel-Run", "true")
                .expectBody().json(StubDownstream.CATALOG_BODY);
        assertThat(STUB.requests).extracting(StubDownstream.Recorded::path)
                .containsExactlyInAnyOrder("/api/v1/catalog/books", "/legacy/api/catalog/books");
        assertThat(STUB.requests).allSatisfy(r -> assertThat(r.query()).isEqualTo("q=Library"));

        client.mutate().defaultHeader("Authorization", "Bearer librarian-token").build()
                .get().uri("/api/v1/gateway/parallel-run/diffs")
                .exchange().expectStatus().isOk()
                .expectBody()
                .jsonPath("$.totalComparisons").isEqualTo(1)
                .jsonPath("$.mismatchCount").isEqualTo(0)
                .jsonPath("$.diffs[0].matched").isEqualTo(true)
                .jsonPath("$.diffs[0].path").isEqualTo("/api/v1/catalog/books")
                .jsonPath("$.diffs[0].modernStatus").isEqualTo(200)
                .jsonPath("$.diffs[0].legacyStatus").isEqualTo(200);
    }

    @Test
    void parallelRecordsBodyMismatchAndClearResetsReport() {
        STUB.legacyCatalogBody.set("{\"items\":[{\"id\":99}],\"page\":0,\"size\":10,\"totalItems\":1,\"totalPages\":1}");
        client.mutate().defaultHeader("Authorization", "Bearer member-token").build()
                .get().uri("/api/v1/catalog/books")
                .exchange().expectStatus().isOk()
                .expectBody().json(StubDownstream.CATALOG_BODY);

        client.mutate().defaultHeader("Authorization", "Bearer librarian-token").build()
                .get().uri("/api/v1/gateway/parallel-run/diffs")
                .exchange().expectStatus().isOk()
                .expectBody()
                .jsonPath("$.totalComparisons").isEqualTo(1)
                .jsonPath("$.mismatchCount").isEqualTo(1)
                .jsonPath("$.diffs[0].matched").isEqualTo(false)
                .jsonPath("$.diffs[0].mismatch").value(org.hamcrest.Matchers.containsString("body mismatch"));

        client.mutate().defaultHeader("Authorization", "Bearer librarian-token").build()
                .delete().uri("/api/v1/gateway/parallel-run/diffs")
                .exchange().expectStatus().isOk()
                .expectBody().jsonPath("$.totalComparisons").isEqualTo(0);
    }

    @Test
    void parallelPostForwardsSameBodyAndIdempotencyHeadersToBothTargets() {
        String body = "{\"memberId\":1,\"bookId\":1,\"asOf\":\"2020-03-15\"}";
        client.mutate().defaultHeader("Authorization", "Bearer librarian-token").build()
                .post().uri("/api/v1/circulation/loans/checkout")
                .header("Idempotency-Key", "parallel-key-1")
                .contentType(MediaType.APPLICATION_JSON).bodyValue(body)
                .exchange()
                .expectStatus().isCreated()
                .expectHeader().valueEquals("X-Parallel-Run", "true")
                .expectBody().json(StubDownstream.CHECKOUT_BODY);
        assertThat(STUB.requests).hasSize(2);
        assertThat(STUB.requests).extracting(StubDownstream.Recorded::path)
                .containsExactlyInAnyOrder("/api/v1/circulation/loans/checkout", "/legacy/api/circulation/loans/checkout");
        assertThat(STUB.requests).allSatisfy(r -> assertThat(r.body()).isEqualTo(body));
    }
}
