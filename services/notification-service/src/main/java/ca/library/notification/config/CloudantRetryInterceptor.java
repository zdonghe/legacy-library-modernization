package ca.library.notification.config;

import org.springframework.http.HttpRequest;
import org.springframework.http.client.ClientHttpRequestExecution;
import org.springframework.http.client.ClientHttpRequestInterceptor;
import org.springframework.http.client.ClientHttpResponse;

import java.io.IOException;
import java.time.Duration;

/**
 * Retries Cloudant requests on rate limiting and transient server errors.
 * Cloudant Lite can return 429 during short bursts, so retries use bounded
 * exponential backoff and honor Retry-After when present.
 */
final class CloudantRetryInterceptor implements ClientHttpRequestInterceptor {
    private static final int MAX_ATTEMPTS = 5;
    private static final Duration DEFAULT_INITIAL_BACKOFF = Duration.ofMillis(500);
    private static final Duration MAX_BACKOFF = Duration.ofSeconds(5);

    private final Duration initialBackoff;

    CloudantRetryInterceptor() {
        this(DEFAULT_INITIAL_BACKOFF);
    }

    CloudantRetryInterceptor(Duration initialBackoff) {
        this.initialBackoff = initialBackoff;
    }

    @Override
    public ClientHttpResponse intercept(HttpRequest request, byte[] body,
                                        ClientHttpRequestExecution execution) throws IOException {
        ClientHttpResponse response = execution.execute(request, body);
        Duration backoff = initialBackoff;
        for (int attempt = 1; attempt < MAX_ATTEMPTS && isRetryable(response); attempt++) {
            Duration delay = retryAfter(response, backoff);
            response.close();
            sleep(delay);
            response = execution.execute(request, body);
            backoff = min(backoff.multipliedBy(2), MAX_BACKOFF);
        }
        return response;
    }

    private static boolean isRetryable(ClientHttpResponse response) throws IOException {
        int status = response.getStatusCode().value();
        return status == 429 || status == 500 || status == 502 || status == 503 || status == 504;
    }

    private static Duration retryAfter(ClientHttpResponse response, Duration fallback) {
        String header = response.getHeaders().getFirst("Retry-After");
        if (header != null) {
            try {
                long seconds = Long.parseLong(header.trim());
                if (seconds >= 0) {
                    return min(Duration.ofSeconds(seconds), MAX_BACKOFF);
                }
            } catch (NumberFormatException ignored) {
                // Fall back to exponential backoff when Retry-After is not numeric.
            }
        }
        return min(fallback, MAX_BACKOFF);
    }

    private static Duration min(Duration a, Duration b) {
        return a.compareTo(b) <= 0 ? a : b;
    }

    private static void sleep(Duration duration) {
        if (duration.isZero() || duration.isNegative()) {
            return;
        }
        try {
            Thread.sleep(duration.toMillis());
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
        }
    }
}
