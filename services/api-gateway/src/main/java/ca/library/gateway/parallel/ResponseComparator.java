package ca.library.gateway.parallel;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Component;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;

/**
 * Normalizes modern vs legacy responses:
 *  - success (2xx): exact JSON equality of domain responses
 *  - error (>=400): compares status plus stable error code (modern "code",
 *    legacy "error") so RFC 7807 and legacy error envelopes can be compared.
 */
@Component
public class ResponseComparator {
    private final ObjectMapper objectMapper;

    public ResponseComparator(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    public Result compare(int modernStatus, byte[] modernBody, int legacyStatus, byte[] legacyBody) {
        if (modernStatus != legacyStatus) {
            return new Result(false, "status mismatch: modern=" + modernStatus + " legacy=" + legacyStatus
                    + " modernBody=" + abbreviate(modernBody) + " legacyBody=" + abbreviate(legacyBody));
        }
        if (modernStatus >= 400) {
            String modernCode = errorCode(modernBody);
            String legacyCode = errorCode(legacyBody);
            if (modernCode != null && modernCode.equals(legacyCode)) {
                return new Result(true, null);
            }
            return new Result(false, "error code mismatch: modern=" + modernCode + " legacy=" + legacyCode
                    + " modernBody=" + abbreviate(modernBody) + " legacyBody=" + abbreviate(legacyBody));
        }
        try {
            JsonNode modernJson = objectMapper.readTree(modernBody);
            JsonNode legacyJson = objectMapper.readTree(legacyBody);
            if (modernJson.equals(legacyJson)) {
                return new Result(true, null);
            }
            return new Result(false, "body mismatch: modern=" + abbreviate(modernBody)
                    + " legacy=" + abbreviate(legacyBody));
        } catch (Exception e) {
            if (Arrays.equals(modernBody, legacyBody)) {
                return new Result(true, null);
            }
            return new Result(false, "non-JSON body mismatch: modern=" + abbreviate(modernBody)
                    + " legacy=" + abbreviate(legacyBody));
        }
    }

    private String errorCode(byte[] body) {
        try {
            JsonNode node = objectMapper.readTree(body);
            if (node.hasNonNull("code")) {
                return node.get("code").asText();
            }
            if (node.hasNonNull("error")) {
                return node.get("error").asText();
            }
        } catch (Exception ignored) {
            // fall through
        }
        return null;
    }

    private static String abbreviate(byte[] body) {
        if (body == null || body.length == 0) {
            return "<empty>";
        }
        String text = new String(body, StandardCharsets.UTF_8).replaceAll("\\s+", " ");
        return text.length() <= 180 ? text : text.substring(0, 180) + "...";
    }

    public record Result(boolean matched, String mismatch) {
    }
}
