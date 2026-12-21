package ca.library.notification.web;

import org.springframework.security.core.Authentication;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class MemberIdentity {
    private static final Pattern USERNAME_PATTERN = Pattern.compile("^member-(\\d+)$");

    private MemberIdentity() {
    }

    public static int requireMemberId(Authentication authentication) {
        if (authentication instanceof JwtAuthenticationToken jwtAuth) {
            Jwt jwt = jwtAuth.getToken();
            Object claim = jwt.getClaim("memberId");
            Integer parsed = parse(claim);
            if (parsed != null) {
                return parsed;
            }
            Object username = jwt.getClaim("preferred_username");
            if (username != null) {
                Matcher matcher = USERNAME_PATTERN.matcher(String.valueOf(username));
                if (matcher.matches()) {
                    return Integer.parseInt(matcher.group(1));
                }
            }
        }
        throw new DomainException(403, "FORBIDDEN", "Member identity is required for this endpoint");
    }

    private static Integer parse(Object claim) {
        if (claim instanceof Number number) {
            return number.intValue();
        }
        if (claim instanceof String text && !text.isBlank()) {
            try {
                return Integer.parseInt(text.trim());
            } catch (NumberFormatException ignored) {
                return null;
            }
        }
        return null;
    }
}
