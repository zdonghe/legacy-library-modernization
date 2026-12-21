package ca.library.gateway.filter;

import ca.library.gateway.support.ProblemResponseWriter;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.core.Ordered;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import java.net.InetSocketAddress;
import java.security.Principal;

@Component
public class RateLimitingFilter implements GlobalFilter, Ordered {
    private final TokenBucketRateLimiter rateLimiter;
    private final ProblemResponseWriter problemWriter;

    public RateLimitingFilter(TokenBucketRateLimiter rateLimiter, ProblemResponseWriter problemWriter) {
        this.rateLimiter = rateLimiter;
        this.problemWriter = problemWriter;
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, GatewayFilterChain chain) {
        Mono<String> keyMono = exchange.getPrincipal().map(Principal::getName)
                .defaultIfEmpty(remoteKey(exchange));
        return keyMono.flatMap(key -> {
            TokenBucketRateLimiter.Decision decision = rateLimiter.tryAcquire(key);
            exchange.getResponse().getHeaders().set("X-RateLimit-Limit", String.valueOf(rateLimiter.getRequestsPerMinute()));
            exchange.getResponse().getHeaders().set("X-RateLimit-Remaining", String.valueOf(decision.remaining()));
            if (decision.allowed()) {
                return chain.filter(exchange);
            }
            exchange.getResponse().getHeaders().set("Retry-After", "1");
            return problemWriter.write(exchange, 429, "RATE_LIMITED", "Rate limit exceeded; retry later");
        });
    }

    private static String remoteKey(ServerWebExchange exchange) {
        InetSocketAddress remote = exchange.getRequest().getRemoteAddress();
        return "ip:" + (remote == null ? "unknown" : remote.getAddress().getHostAddress());
    }

    @Override
    public int getOrder() {
        return -200;
    }
}
