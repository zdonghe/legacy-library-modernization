package ca.library.notification.config;

import org.springframework.http.MediaType;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Map;

/**
 * Exchanges an IBM Cloud IAM API key for a bearer token and refreshes it
 * before expiry. The API key and access token are never logged.
 */
final class IamTokenProvider {
    private static final String APIKEY_GRANT = "urn:ibm:params:oauth:grant-type:apikey";
    private static final long DEFAULT_TTL_SECONDS = 3600L;
    private static final Duration DEFAULT_REFRESH_SKEW = Duration.ofMinutes(2);

    private final RestClient client;
    private final String tokenUrl;
    private final String apiKey;
    private final Duration refreshSkew;
    private final Clock clock;
    private String accessToken;
    private Instant refreshAt = Instant.EPOCH;

    IamTokenProvider(RestClient client, String tokenUrl, String apiKey) {
        this(client, tokenUrl, apiKey, DEFAULT_REFRESH_SKEW, Clock.systemUTC());
    }

    IamTokenProvider(RestClient client, String tokenUrl, String apiKey, Duration refreshSkew, Clock clock) {
        this.client = client;
        this.tokenUrl = tokenUrl;
        this.apiKey = apiKey;
        this.refreshSkew = refreshSkew;
        this.clock = clock;
    }

    synchronized String bearerToken() {
        Instant now = clock.instant();
        if (accessToken == null || !now.isBefore(refreshAt)) {
            refresh(now);
        }
        return accessToken;
    }

    private void refresh(Instant now) {
        String form = "grant_type=" + encode(APIKEY_GRANT) + "&apikey=" + encode(apiKey);
        Map<?, ?> response;
        try {
            response = client.post().uri(tokenUrl)
                    .contentType(MediaType.APPLICATION_FORM_URLENCODED)
                    .accept(MediaType.APPLICATION_JSON)
                    .body(form)
                    .retrieve()
                    .body(Map.class);
        } catch (RestClientException ex) {
            throw new IllegalStateException("IBM IAM token exchange failed for Cloudant", ex);
        }
        Object tokenValue = response == null ? null : response.get("access_token");
        if (!(tokenValue instanceof String token) || token.isBlank()) {
            throw new IllegalStateException("IBM IAM token response did not include an access_token");
        }
        long ttlSeconds = response.get("expires_in") instanceof Number n && n.longValue() > 0
                ? n.longValue() : DEFAULT_TTL_SECONDS;
        Duration ttl = Duration.ofSeconds(ttlSeconds);
        Duration effectiveSkew = refreshSkew.compareTo(ttl) < 0 ? refreshSkew : ttl.dividedBy(2);
        accessToken = token;
        refreshAt = now.plus(ttl).minus(effectiveSkew);
    }

    private static String encode(String value) {
        return URLEncoder.encode(value, StandardCharsets.UTF_8);
    }
}
