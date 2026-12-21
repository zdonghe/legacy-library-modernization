package ca.library.gateway.filter;

import ca.library.gateway.config.LibraryGatewayProperties;
import ca.library.gateway.config.LibraryGatewayProperties.RouteConfig;
import ca.library.gateway.support.DomainPaths;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.cloud.gateway.support.ServerWebExchangeUtils;
import org.springframework.core.Ordered;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import java.net.URI;

/**
 * Overrides the target URI after route matching for catalog/circulation/fines
 * when routes are in legacy, modern or canary mode. Parallel mode is handled
 * (short-circuited) by ParallelRunFilter at order -100.
 */
@Component
public class StranglerRoutingFilter implements GlobalFilter, Ordered {
    private final LibraryGatewayProperties properties;

    public StranglerRoutingFilter(LibraryGatewayProperties properties) {
        this.properties = properties;
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, GatewayFilterChain chain) {
        String path = exchange.getRequest().getPath().value();
        String domain = DomainPaths.domainFor(path);
        if (domain == null || !DomainPaths.supportsLegacy(domain)) {
            return chain.filter(exchange);
        }
        RouteConfig config = properties.route(domain);
        if (config.getMode() == LibraryGatewayProperties.Mode.PARALLEL) {
            // ParallelRunFilter already short-circuited; defensive fallback to modern.
            exchange.getAttributes().put(ServerWebExchangeUtils.GATEWAY_REQUEST_URL_ATTR,
                    target(properties.serviceUrl(domain), path, exchange));
            return chain.filter(exchange);
        }
        boolean modern = switch (config.getMode()) {
            case LEGACY -> false;
            case MODERN -> true;
            case CANARY -> DomainPaths.canarySelectsModern(domain, path,
                    exchange.getRequest().getHeaders().getFirst("X-Canary-Key"), config.getModernPercent());
            case PARALLEL -> true;
        };
        URI uri = modern
                ? target(properties.serviceUrl(domain), path, exchange)
                : target(properties.legacyUrl(), DomainPaths.toLegacyPath(path), exchange);
        exchange.getAttributes().put(ServerWebExchangeUtils.GATEWAY_REQUEST_URL_ATTR, uri);
        return chain.filter(exchange);
    }

    private URI target(String baseUrl, String path, ServerWebExchange exchange) {
        String query = exchange.getRequest().getURI().getRawQuery();
        return URI.create(baseUrl + path + (query == null || query.isEmpty() ? "" : "?" + query));
    }

    @Override
    public int getOrder() {
        // Must run after RouteToRequestUrlFilter (order 10000) and before NettyRoutingFilter (LOWEST_PRECEDENCE).
        return 15000;
    }
}
