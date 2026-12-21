package ca.library.gateway;

import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtException;
import org.springframework.security.oauth2.jwt.ReactiveJwtDecoder;
import reactor.core.publisher.Mono;

import java.time.Instant;
import java.util.List;
import java.util.Map;

@TestConfiguration
public class TestJwtConfig {
    @Bean
    ReactiveJwtDecoder reactiveJwtDecoder() {
        return token -> {
            if ("librarian-token".equals(token)) {
                return Mono.just(jwt(token, "librarian-001", List.of("LIBRARIAN", "MEMBER")));
            }
            if ("member-token".equals(token)) {
                return Mono.just(jwt(token, "member-001", List.of("MEMBER")));
            }
            return Mono.error(new JwtException("Unknown test token"));
        };
    }

    private static Jwt jwt(String token, String username, List<String> roles) {
        Instant now = Instant.now();
        return Jwt.withTokenValue(token)
                .header("alg", "none")
                .subject(username)
                .claim("preferred_username", username)
                .claim("realm_access", Map.of("roles", roles))
                .issuedAt(now)
                .expiresAt(now.plusSeconds(3600))
                .build();
    }
}
