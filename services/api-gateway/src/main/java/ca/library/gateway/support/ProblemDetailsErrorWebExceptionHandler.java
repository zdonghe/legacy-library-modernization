package ca.library.gateway.support;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.webflux.error.ErrorWebExceptionHandler;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import java.net.ConnectException;
import java.util.concurrent.TimeoutException;

@Component
@Order(-2)
public class ProblemDetailsErrorWebExceptionHandler implements ErrorWebExceptionHandler {
    private static final Logger log = LoggerFactory.getLogger(ProblemDetailsErrorWebExceptionHandler.class);
    private final ProblemResponseWriter writer;

    public ProblemDetailsErrorWebExceptionHandler(ProblemResponseWriter writer) {
        this.writer = writer;
    }

    @Override
    public Mono<Void> handle(ServerWebExchange exchange, Throwable ex) {
        if (exchange.getResponse().isCommitted()) {
            return Mono.error(ex);
        }
        int status = 500;
        String code = "INTERNAL_ERROR";
        String detail = "An unexpected gateway error occurred";
        if (ex instanceof ResponseStatusException rse) {
            status = rse.getStatusCode().value();
            detail = rse.getReason() != null ? rse.getReason() : rse.getStatusCode().toString();
            code = switch (status) {
                case 400 -> "VALIDATION_ERROR";
                case 401 -> "UNAUTHORIZED";
                case 403 -> "FORBIDDEN";
                case 404 -> "NOT_FOUND";
                case 405 -> "METHOD_NOT_ALLOWED";
                case 429 -> "RATE_LIMITED";
                case 503 -> "UPSTREAM_UNAVAILABLE";
                case 504 -> "GATEWAY_TIMEOUT";
                default -> "HTTP_" + status;
            };
        } else if (ex instanceof TimeoutException || hasCause(ex, TimeoutException.class)) {
            status = 504;
            code = "GATEWAY_TIMEOUT";
            detail = "Upstream service timed out";
        } else if (hasCause(ex, ConnectException.class) || String.valueOf(ex.getMessage()).contains("Connection refused")) {
            status = 503;
            code = "UPSTREAM_UNAVAILABLE";
            detail = "Upstream service is unavailable";
        } else {
            log.error("Unhandled gateway error on {} {}", exchange.getRequest().getMethod(), exchange.getRequest().getPath(), ex);
        }
        return writer.write(exchange, status, code, detail);
    }

    private static boolean hasCause(Throwable ex, Class<? extends Throwable> type) {
        Throwable current = ex;
        while (current != null) {
            if (type.isInstance(current)) {
                return true;
            }
            current = current.getCause();
        }
        return false;
    }
}
