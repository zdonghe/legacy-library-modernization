package ca.library.gateway.parallel;

import ca.library.gateway.config.LibraryGatewayProperties;
import ca.library.gateway.config.LibraryGatewayProperties.RouteConfig;
import ca.library.gateway.filter.CachedBodyWebFilter;
import ca.library.gateway.filter.CorrelationIdFilter;
import ca.library.gateway.support.DomainPaths;
import tools.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.core.Ordered;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.ExchangeStrategies;
import org.springframework.web.reactive.function.client.WebClient;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import java.net.URI;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Parallel-run mode for catalog/circulation/fines: calls modern and legacy
 * targets with the same request, records a normalized comparison diff, and
 * returns the modern response to the caller. Requests to notifications/ai are
 * never parallel-run (no legacy equivalent).
 */
@Component
public class ParallelRunFilter implements GlobalFilter, Ordered {
    private static final Logger log = LoggerFactory.getLogger(ParallelRunFilter.class);
    private static final List<String> FORWARD_HEADERS = List.of(
            HttpHeaders.AUTHORIZATION, HttpHeaders.CONTENT_TYPE, HttpHeaders.ACCEPT,
            "Idempotency-Key", CorrelationIdFilter.HEADER, "X-Canary-Key", "traceparent", "tracestate");

    private final LibraryGatewayProperties properties;
    private final ParallelRunRecorder recorder;
    private final ResponseComparator comparator;
    private final ObjectMapper objectMapper;
    private final WebClient webClient;

    public ParallelRunFilter(LibraryGatewayProperties properties, ParallelRunRecorder recorder,
                             ResponseComparator comparator, ObjectMapper objectMapper, WebClient.Builder builder) {
        this.properties = properties;
        this.recorder = recorder;
        this.comparator = comparator;
        this.objectMapper = objectMapper;
        this.webClient = builder
                .exchangeStrategies(ExchangeStrategies.builder().codecs(c -> c.defaultCodecs().maxInMemorySize(4 * 1024 * 1024)).build())
                .build();
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, GatewayFilterChain chain) {
        String path = exchange.getRequest().getPath().value();
        String domain = DomainPaths.domainFor(path);
        if (domain == null || !DomainPaths.supportsLegacy(domain)) {
            return chain.filter(exchange);
        }
        RouteConfig route = properties.route(domain);
        if (route.getMode() != LibraryGatewayProperties.Mode.PARALLEL) {
            return chain.filter(exchange);
        }
        String query = exchange.getRequest().getURI().getRawQuery();
        String suffix = query == null || query.isEmpty() ? "" : "?" + query;
        String modernUrl = properties.serviceUrl(domain) + path + suffix;
        String legacyUrl = properties.legacyUrl() + DomainPaths.toLegacyPath(path) + suffix;
        HttpMethod method = exchange.getRequest().getMethod();
        HttpHeaders headers = new HttpHeaders();
        FORWARD_HEADERS.forEach(name -> {
            List<String> values = exchange.getRequest().getHeaders().get(name);
            if (values != null && !values.isEmpty()) {
                headers.put(name, values);
            }
        });
        byte[] body = exchange.getAttribute(CachedBodyWebFilter.CACHED_BODY_ATTR);
        Mono<TargetResponse> modern = call(method, modernUrl, headers, body);
        Mono<TargetResponse> legacy = call(method, legacyUrl, headers, body);
        String correlationId = exchange.getAttribute(CorrelationIdFilter.ATTR);
        return Mono.zip(modern, legacy).flatMap(tuple -> {
            TargetResponse m = tuple.getT1();
            TargetResponse l = tuple.getT2();
            ResponseComparator.Result result = comparator.compare(m.status(), m.body(), l.status(), l.body());
            if (!result.matched()) {
                log.warn("Parallel-run diff on {} {} (correlationId={}): {}", method, path, correlationId, result.mismatch());
            }
            recorder.record(new ParallelDiff(UUID.randomUUID().toString(), Instant.now().toString(),
                    method.name(), path, query, correlationId, m.status(), l.status(), result.matched(), result.mismatch()));
            exchange.getResponse().getHeaders().set("X-Parallel-Run", "true");
            if (m.networkError()) {
                return writeSyntheticProblem(exchange, correlationId);
            }
            exchange.getResponse().setStatusCode(HttpStatus.valueOf(m.status()));
            if (m.contentType() != null) {
                exchange.getResponse().getHeaders().setContentType(MediaType.parseMediaType(m.contentType()));
            }
            return exchange.getResponse().writeWith(Mono.just(exchange.getResponse().bufferFactory().wrap(m.body())));
        });
    }

    private Mono<TargetResponse> call(HttpMethod method, String url, HttpHeaders headers, byte[] body) {
        WebClient.RequestBodySpec spec = webClient.method(method).uri(URI.create(url))
                .headers(h -> headers.forEach((name, values) -> {
                    if (!HttpHeaders.HOST.equalsIgnoreCase(name) && !HttpHeaders.CONTENT_LENGTH.equalsIgnoreCase(name)) {
                        h.addAll(name, values);
                    }
                }));
        WebClient.RequestHeadersSpec<?> request = body != null && body.length > 0 ? spec.bodyValue(body) : spec;
        return request.exchangeToMono(response -> response.bodyToMono(byte[].class)
                        .defaultIfEmpty(new byte[0])
                        .map(bytes -> new TargetResponse(response.statusCode().value(),
                                response.headers().contentType().map(MediaType::toString).orElse(null), bytes, false)))
                .onErrorResume(ex -> {
                    log.warn("Parallel-run target call failed for {}: {}", url, ex.getMessage());
                    return Mono.just(new TargetResponse(503, MediaType.APPLICATION_PROBLEM_JSON_VALUE, new byte[0], true));
                });
    }

    private Mono<Void> writeSyntheticProblem(ServerWebExchange exchange, String correlationId) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("type", "https://library.example/problems/upstream-unavailable");
        body.put("title", "Service Unavailable");
        body.put("status", 503);
        body.put("detail", "Modern upstream service is unavailable");
        body.put("instance", exchange.getRequest().getPath().value());
        body.put("code", "UPSTREAM_UNAVAILABLE");
        byte[] bytes;
        try {
            bytes = objectMapper.writeValueAsBytes(body);
        } catch (Exception e) {
            bytes = "{\"status\":503,\"code\":\"UPSTREAM_UNAVAILABLE\"}".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        }
        exchange.getResponse().setStatusCode(HttpStatus.SERVICE_UNAVAILABLE);
        exchange.getResponse().getHeaders().setContentType(MediaType.APPLICATION_PROBLEM_JSON);
        return exchange.getResponse().writeWith(Mono.just(exchange.getResponse().bufferFactory().wrap(bytes)));
    }

    @Override
    public int getOrder() {
        return -100;
    }

    private record TargetResponse(int status, String contentType, byte[] body, boolean networkError) {
    }
}
