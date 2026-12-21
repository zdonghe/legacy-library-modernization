package ca.library.gateway.config;

import ca.library.gateway.support.ProblemResponseWriter;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.web.server.ServerAuthenticationEntryPoint;
import org.springframework.security.web.server.authorization.ServerAccessDeniedHandler;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

@Component
public class ProblemAuthHandlers implements ServerAuthenticationEntryPoint, ServerAccessDeniedHandler {
    private final ProblemResponseWriter writer;

    public ProblemAuthHandlers(ProblemResponseWriter writer) {
        this.writer = writer;
    }

    @Override
    public Mono<Void> commence(ServerWebExchange exchange, AuthenticationException ex) {
        return writer.write(exchange, 401, "UNAUTHORIZED", "Authentication is required");
    }

    @Override
    public Mono<Void> handle(ServerWebExchange exchange, AccessDeniedException ex) {
        return writer.write(exchange, 403, "FORBIDDEN", "Access is denied");
    }
}
