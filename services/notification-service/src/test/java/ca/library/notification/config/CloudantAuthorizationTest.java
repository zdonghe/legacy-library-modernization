package ca.library.notification.config;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.hamcrest.Matchers.containsString;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.header;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

class CloudantAuthorizationTest {
    private static final String IAM_URL = "https://iam.cloud.ibm.com/identity/token";

    @Test
    void apiKeyExchangeCachesTokenAndRefreshesBeforeExpiry() {
        RestClient.Builder iamBuilder = RestClient.builder();
        MockRestServiceServer iamServer = MockRestServiceServer.bindTo(iamBuilder).build();
        MutableClock clock = new MutableClock(Instant.parse("2026-01-01T00:00:00Z"));
        IamTokenProvider provider = new IamTokenProvider(
                iamBuilder.build(), IAM_URL, "test-api-key", Duration.ofSeconds(60), clock);

        expectingToken(iamServer, "token-1");
        expectingToken(iamServer, "token-2");
        assertThat(provider.bearerToken()).isEqualTo("token-1");
        assertThat(provider.bearerToken()).isEqualTo("token-1");

        clock.advance(Duration.ofSeconds(3600 - 60));
        assertThat(provider.bearerToken()).isEqualTo("token-2");
        iamServer.verify();
    }

    @Test
    void apiKeyAuthorizationUsesIamExchange() {
        RestClient.Builder iamBuilder = RestClient.builder();
        MockRestServiceServer iamServer = MockRestServiceServer.bindTo(iamBuilder).build();
        expectingToken(iamServer, "token-1");

        CloudantAuthorization authorization = CloudantAuthorization.from(
                iamBuilder, IAM_URL, "", "test-api-key", "ignored-bearer-token");

        assertThat(authorization.headerValue()).isEqualTo("Bearer token-1");
        iamServer.verify();
    }

    @Test
    void explicitAuthHeaderTakesPrecedence() {
        CloudantAuthorization authorization = CloudantAuthorization.from(
                RestClient.builder(), IAM_URL, "Basic abc123", "test-api-key", "fallback-token");

        assertThat(authorization.headerValue()).isEqualTo("Basic abc123");
    }

    @Test
    void staticBearerTokenRemainsSupportedFallback() {
        CloudantAuthorization authorization = CloudantAuthorization.from(
                RestClient.builder(), IAM_URL, "", "", "fallback-token");

        assertThat(authorization.headerValue()).isEqualTo("Bearer fallback-token");
    }

    @Test
    void missingAuthConfigurationFailsClearly() {
        assertThatThrownBy(() -> CloudantAuthorization.from(RestClient.builder(), IAM_URL, "", "", ""))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("CLOUDANT_APIKEY");
    }

    @Test
    void interceptorAddsAuthorizationHeaderToCloudantRequest() {
        CloudantAuthorization authorization = CloudantAuthorization.from(
                RestClient.builder(), IAM_URL, "", "", "static-token");
        RestClient.Builder cloudantBuilder = RestClient.builder()
                .baseUrl("https://cloudant.example.test")
                .requestInterceptor(new CloudantAuthInterceptor(authorization));
        MockRestServiceServer cloudantServer = MockRestServiceServer.bindTo(cloudantBuilder).build();
        cloudantServer.expect(requestTo("https://cloudant.example.test/library_notifications/notif-1"))
                .andExpect(method(HttpMethod.GET))
                .andExpect(header("Authorization", "Bearer static-token"))
                .andRespond(withStatus(HttpStatus.NOT_FOUND).contentType(MediaType.APPLICATION_JSON)
                        .body("{\"error\":\"not_found\"}"));

        RestClient cloudantClient = cloudantBuilder.build();
        assertThatThrownBy(() -> cloudantClient.get().uri("/library_notifications/notif-1")
                .retrieve().toBodilessEntity()).isInstanceOf(HttpClientErrorException.NotFound.class);
        cloudantServer.verify();
    }

    private static void expectingToken(MockRestServiceServer server, String token) {
        server.expect(requestTo(IAM_URL))
                .andExpect(method(HttpMethod.POST))
                .andExpect(header("Content-Type", containsString("application/x-www-form-urlencoded")))
                .andExpect(content().string(containsString("grant_type=urn%3Aibm%3Aparams%3Aoauth%3Agrant-type%3Aapikey")))
                .andExpect(content().string(containsString("apikey=test-api-key")))
                .andRespond(withSuccess(
                        "{\"access_token\":\"" + token + "\",\"expires_in\":3600,\"token_type\":\"Bearer\"}",
                        MediaType.APPLICATION_JSON));
    }

    private static final class MutableClock extends Clock {
        private Instant instant;
        private final ZoneId zone;

        private MutableClock(Instant instant) {
            this(instant, ZoneOffset.UTC);
        }

        private MutableClock(Instant instant, ZoneId zone) {
            this.instant = instant;
            this.zone = zone;
        }

        void advance(Duration duration) {
            instant = instant.plus(duration);
        }

        @Override
        public ZoneId getZone() {
            return zone;
        }

        @Override
        public Clock withZone(ZoneId newZone) {
            return new MutableClock(instant, newZone);
        }

        @Override
        public Instant instant() {
            return instant;
        }
    }
}
