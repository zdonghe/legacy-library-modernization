package ca.library.gateway.filter;

import ca.library.gateway.config.LibraryGatewayProperties;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

import java.util.concurrent.ConcurrentHashMap;

/**
 * In-memory token bucket per principal (or remote address). Single-instance
 * scope is documented; a distributed deployment should swap in Redis or a
 * service-mesh rate limiter. Refill rate is requestsPerMinute / 60s, capacity
 * is burstCapacity.
 */
@Component
public class TokenBucketRateLimiter {
    private final int requestsPerMinute;
    private final int burstCapacity;
    private final double refillPerNano;
    private final ConcurrentHashMap<String, Bucket> buckets = new ConcurrentHashMap<>();

    @Autowired
    public TokenBucketRateLimiter(LibraryGatewayProperties properties) {
        this(properties.getRateLimit().getRequestsPerMinute(), properties.getRateLimit().getBurstCapacity());
    }

    public TokenBucketRateLimiter(int requestsPerMinute, int burstCapacity) {
        this.requestsPerMinute = Math.max(1, requestsPerMinute);
        this.burstCapacity = Math.max(1, burstCapacity);
        this.refillPerNano = this.requestsPerMinute / 60_000_000_000.0;
    }

    public int getRequestsPerMinute() {
        return requestsPerMinute;
    }

    public Decision tryAcquire(String key) {
        Bucket bucket = buckets.computeIfAbsent(key, k -> new Bucket(burstCapacity, System.nanoTime()));
        return bucket.tryConsume(System.nanoTime(), burstCapacity, refillPerNano);
    }

    private static final class Bucket {
        private double tokens;
        private long lastRefillNanos;

        private Bucket(int capacity, long now) {
            this.tokens = capacity;
            this.lastRefillNanos = now;
        }

        private synchronized Decision tryConsume(long now, int capacity, double refillPerNano) {
            long elapsed = Math.max(0L, now - lastRefillNanos);
            tokens = Math.min(capacity, tokens + elapsed * refillPerNano);
            lastRefillNanos = now;
            if (tokens >= 1.0) {
                tokens -= 1.0;
                return new Decision(true, (int) Math.floor(tokens));
            }
            return new Decision(false, 0);
        }
    }

    public record Decision(boolean allowed, int remaining) {
    }
}
