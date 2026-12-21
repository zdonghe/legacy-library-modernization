package ca.library.notification.config;

import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpRequest;
import org.springframework.http.client.ClientHttpRequestExecution;
import org.springframework.http.client.ClientHttpRequestInterceptor;
import org.springframework.http.client.ClientHttpResponse;

import java.io.IOException;

/** Applies a fresh Cloudant Authorization header to every request. */
final class CloudantAuthInterceptor implements ClientHttpRequestInterceptor {
    private final CloudantAuthorization authorization;

    CloudantAuthInterceptor(CloudantAuthorization authorization) {
        this.authorization = authorization;
    }

    @Override
    public ClientHttpResponse intercept(HttpRequest request, byte[] body,
                                        ClientHttpRequestExecution execution) throws IOException {
        request.getHeaders().set(HttpHeaders.AUTHORIZATION, authorization.headerValue());
        return execution.execute(request, body);
    }
}
