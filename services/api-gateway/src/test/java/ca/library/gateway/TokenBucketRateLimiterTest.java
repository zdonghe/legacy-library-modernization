package ca.library.gateway;

import ca.library.gateway.filter.TokenBucketRateLimiter;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class TokenBucketRateLimiterTest {

    @Test
    void allowsBurstThenRejects() {
        TokenBucketRateLimiter limiter = new TokenBucketRateLimiter(60, 2);
        assertThat(limiter.tryAcquire("user")).isEqualTo(new TokenBucketRateLimiter.Decision(true, 1));
        assertThat(limiter.tryAcquire("user")).isEqualTo(new TokenBucketRateLimiter.Decision(true, 0));
        assertThat(limiter.tryAcquire("user")).isEqualTo(new TokenBucketRateLimiter.Decision(false, 0));
    }

    @Test
    void separateKeysHaveSeparateBuckets() {
        TokenBucketRateLimiter limiter = new TokenBucketRateLimiter(60, 1);
        assertThat(limiter.tryAcquire("a").allowed()).isTrue();
        assertThat(limiter.tryAcquire("a").allowed()).isFalse();
        assertThat(limiter.tryAcquire("b").allowed()).isTrue();
    }

    @Test
    void refillsOverTime() throws InterruptedException {
        TokenBucketRateLimiter limiter = new TokenBucketRateLimiter(60000, 1);
        assertThat(limiter.tryAcquire("user").allowed()).isTrue();
        assertThat(limiter.tryAcquire("user").allowed()).isFalse();
        Thread.sleep(10);
        assertThat(limiter.tryAcquire("user").allowed()).isTrue();
    }
}
