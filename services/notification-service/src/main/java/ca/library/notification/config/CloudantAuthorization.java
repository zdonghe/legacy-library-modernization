package ca.library.notification.config;

import org.springframework.util.StringUtils;
import org.springframework.web.client.RestClient;

import java.util.function.Supplier;

/**
 * Resolves the Cloudant Authorization header. Precedence:
 * explicit auth header, IAM API key exchange, static bearer token fallback.
 */
final class CloudantAuthorization {
    private final Supplier<String> headerSupplier;

    private CloudantAuthorization(Supplier<String> headerSupplier) {
        this.headerSupplier = headerSupplier;
    }

    static CloudantAuthorization from(RestClient.Builder iamClientBuilder, String iamTokenUrl,
                                      String authHeader, String apiKey, String bearerToken) {
        if (StringUtils.hasText(authHeader)) {
            return new CloudantAuthorization(() -> authHeader);
        }
        if (StringUtils.hasText(apiKey)) {
            IamTokenProvider provider = new IamTokenProvider(iamClientBuilder.build(), iamTokenUrl, apiKey);
            return new CloudantAuthorization(() -> "Bearer " + provider.bearerToken());
        }
        if (StringUtils.hasText(bearerToken)) {
            return new CloudantAuthorization(() -> "Bearer " + bearerToken);
        }
        throw new IllegalStateException(
                "Cloudant auth requires CLOUDANT_APIKEY, CLOUDANT_BEARER_TOKEN, or CLOUDANT_AUTH_HEADER "
                        + "when DOCUMENT_STORE_MODE=cloudant");
    }

    String headerValue() {
        return headerSupplier.get();
    }
}
