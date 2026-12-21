package ca.library.notification.config;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

import java.time.Duration;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

class CloudantRetryInterceptorTest {
    @Test
    void retriesRateLimitedRequests() {
        RestClient.Builder builder = RestClient.builder()
                .baseUrl("https://cloudant.example.test")
                .requestInterceptor(new CloudantRetryInterceptor(Duration.ZERO));
        MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
        server.expect(requestTo("https://cloudant.example.test/library_notifications/doc-1"))
                .andExpect(method(org.springframework.http.HttpMethod.GET))
                .andRespond(withStatus(HttpStatus.TOO_MANY_REQUESTS).header("Retry-After", "0"));
        server.expect(requestTo("https://cloudant.example.test/library_notifications/doc-1"))
                .andExpect(method(org.springframework.http.HttpMethod.GET))
                .andRespond(withSuccess("{\"ok\":true}", MediaType.APPLICATION_JSON));

        Map<?, ?> body = builder.build().get().uri("/library_notifications/doc-1")
                .retrieve().body(Map.class);

        assertThat(body == null ? null : body.get("ok")).isEqualTo(true);
        server.verify();
    }
}
