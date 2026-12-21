package ca.library.gateway;

import ca.library.gateway.parallel.ResponseComparator;
import tools.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;

import static org.assertj.core.api.Assertions.assertThat;

class ResponseComparatorTest {
    private final ResponseComparator comparator = new ResponseComparator(new ObjectMapper());

    private static byte[] bytes(String s) {
        return s.getBytes(StandardCharsets.UTF_8);
    }

    @Test
    void equalJsonDifferentWhitespaceMatches() {
        var result = comparator.compare(200, bytes("{\"a\":1,\"b\":[2,3]}"), 200, bytes("{ \"b\" : [2, 3], \"a\" : 1 }"));
        assertThat(result.matched()).isTrue();
    }

    @Test
    void bodyDifferenceDoesNotMatch() {
        var result = comparator.compare(200, bytes("{\"a\":1}"), 200, bytes("{\"a\":2}"));
        assertThat(result.matched()).isFalse();
        assertThat(result.mismatch()).contains("body mismatch");
    }

    @Test
    void statusMismatchDoesNotMatch() {
        var result = comparator.compare(200, bytes("{}"), 409, bytes("{\"error\":\"BOOK_UNAVAILABLE\"}"));
        assertThat(result.matched()).isFalse();
        assertThat(result.mismatch()).contains("status mismatch");
    }

    @Test
    void errorEnvelopesNormalizeStatusCode() {
        var matched = comparator.compare(409,
                bytes("{\"type\":\"t\",\"title\":\"Conflict\",\"status\":409,\"detail\":\"x\",\"code\":\"BOOK_UNAVAILABLE\"}"),
                409, bytes("{\"error\":\"BOOK_UNAVAILABLE\",\"message\":\"No copy\"}"));
        assertThat(matched.matched()).isTrue();
        var differentCode = comparator.compare(409, bytes("{\"code\":\"LOAN_LIMIT_REACHED\"}"),
                409, bytes("{\"error\":\"BOOK_UNAVAILABLE\"}"));
        assertThat(differentCode.matched()).isFalse();
        assertThat(differentCode.mismatch()).contains("error code mismatch");
    }

    @Test
    void identicalNonJsonMatchesAndDifferentDoesNot() {
        assertThat(comparator.compare(200, bytes("plain"), 200, bytes("plain")).matched()).isTrue();
        assertThat(comparator.compare(200, bytes("plain"), 200, bytes("other")).matched()).isFalse();
    }
}
