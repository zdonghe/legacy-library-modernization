package ca.library.circulation;

import ca.library.circulation.domain.OutboxEventRepository;
import ca.library.circulation.service.CatalogClient;
import ca.library.circulation.service.CatalogClient.CatalogBook;
import ca.library.circulation.web.DomainException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.context.jdbc.Sql;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.RequestPostProcessor;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.hasSize;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(classes = CirculationServiceApplication.class)
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Import(TestJwtConfig.class)
@Sql(scripts = "/sql/circulation-test-data.sql", executionPhase = Sql.ExecutionPhase.BEFORE_TEST_METHOD)
class CirculationApiIT {
    @Autowired
    MockMvc mvc;
    @Autowired
    OutboxEventRepository outboxRepository;
    @MockitoBean
    CatalogClient catalogClient;

    @BeforeEach
    void mockCatalog() {
        when(catalogClient.getBook(anyInt())).thenAnswer(invocation -> {
            Integer id = invocation.getArgument(0);
            if (id == 999) {
                throw new DomainException(404, "BOOK_NOT_FOUND", "Book 999 does not exist");
            }
            if (id == 8) {
                return new CatalogBook(8, "Reference Desk Reimagined", 2, 0);
            }
            if (id == 6) {
                return new CatalogBook(6, "Legacy Systems Field Guide", 3, 2);
            }
            return new CatalogBook(id, "Book " + id, 2, 2);
        });
        when(catalogClient.reserve(anyInt())).thenAnswer(invocation -> {
            Integer id = invocation.getArgument(0);
            return new CatalogBook(id, "Book " + id, 2, 1);
        });
        when(catalogClient.release(anyInt())).thenAnswer(invocation -> {
            Integer id = invocation.getArgument(0);
            return new CatalogBook(id, "Book " + id, 2, 2);
        });
    }

    private static RequestPostProcessor librarian() {
        return jwt().authorities(new SimpleGrantedAuthority("ROLE_LIBRARIAN"))
                .jwt(j -> j.claim("preferred_username", "librarian-001"));
    }

    private static RequestPostProcessor member(int memberId) {
        return jwt().authorities(new SimpleGrantedAuthority("ROLE_MEMBER"))
                .jwt(j -> j.claim("memberId", String.valueOf(memberId))
                        .claim("preferred_username", "member-%03d".formatted(memberId)));
    }

    @Test
    void memberLookupReturnsActiveCountAndLimit() throws Exception {
        mvc.perform(get("/api/v1/circulation/members/3").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(3))
                .andExpect(jsonPath("$.name").value("Sofia Martinez"))
                .andExpect(jsonPath("$.activeLoanCount").value(5))
                .andExpect(jsonPath("$.activeLoanLimit").value(5))
                .andExpect(jsonPath("$.canBorrow").value(false));
    }

    @Test
    void memberLoansPaginationReturnsActiveLoansSorted() throws Exception {
        mvc.perform(get("/api/v1/circulation/members/4/loans").param("page", "0").param("size", "1").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(1)))
                .andExpect(jsonPath("$.items[0].id").value(1001))
                .andExpect(jsonPath("$.totalItems").value(2))
                .andExpect(jsonPath("$.totalPages").value(2));
    }

    @Test
    void checkoutSuccessCreatesLoanOutboxAndReservesCopy() throws Exception {
        String body = "{\"memberId\":1,\"bookId\":1,\"asOf\":\"2020-03-15\"}";
        String first = mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "checkout-key-1")
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.id").value(1122))
                .andExpect(jsonPath("$.memberId").value(1))
                .andExpect(jsonPath("$.bookId").value(1))
                .andExpect(jsonPath("$.bookTitle").value("Book 1"))
                .andExpect(jsonPath("$.checkedOutAt").value("2020-03-15"))
                .andExpect(jsonPath("$.dueAt").value("2020-03-29"))
                .andExpect(jsonPath("$.renewalCount").value(0))
                .andExpect(jsonPath("$.status").value("ACTIVE"))
                .andReturn().getResponse().getContentAsString();
        assertThat(outboxRepository.findAll()).hasSize(1);
        assertThat(outboxRepository.findAll().get(0).getPayload()).contains("LoanCheckedOut", "\"loan\"");
        verify(catalogClient, times(1)).reserve(1);

        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "checkout-key-1")
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isCreated())
                .andExpect(content().json(first, true));
        verify(catalogClient, times(1)).reserve(1);
        assertThat(outboxRepository.findAll()).hasSize(1);
    }

    @Test
    void idempotencyKeyConflictReturns409() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "same-key")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":1,\"bookId\":1,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isCreated());
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "same-key")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":1,\"bookId\":2,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("IDEMPOTENCY_KEY_CONFLICT"));
        verify(catalogClient, times(1)).reserve(1);
        verify(catalogClient, never()).reserve(2);
    }

    @Test
    void checkoutRequiresIdempotencyHeader() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/checkout").with(librarian())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":1,\"bookId\":1,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void checkoutLimitReachedDoesNotReserve() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "limit-key")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":3,\"bookId\":1,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("LOAN_LIMIT_REACHED"));
        verify(catalogClient, never()).reserve(anyInt());
    }

    @Test
    void checkoutDuplicateActiveBookRejected() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "dup-key")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":4,\"bookId\":6,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("ALREADY_ACTIVE_LOAN"));
        verify(catalogClient, never()).reserve(anyInt());
    }

    @Test
    void checkoutUnavailableBookRejected() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "unavail-key")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":1,\"bookId\":8,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("BOOK_UNAVAILABLE"));
        verify(catalogClient, never()).reserve(anyInt());
    }

    @Test
    void checkoutMissingBookAndMemberReturn404() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "missing-book")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":1,\"bookId\":999,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("BOOK_NOT_FOUND"));
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "missing-member")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":999,\"bookId\":1,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("MEMBER_NOT_FOUND"));
    }

    @Test
    void checkoutValidationErrorsReturnProblemDetails() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "bad-json")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":\"abc\",\"bookId\":1,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(librarian()).header("Idempotency-Key", "missing-member")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"bookId\":1,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void roleAndAuthenticationEnforced() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/checkout")
                        .with(member(1)).header("Idempotency-Key", "member-forbidden")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"memberId\":1,\"bookId\":1,\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mvc.perform(get("/api/v1/circulation/members/1"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
        mvc.perform(get("/api/v1/circulation/loans/overdue").param("asOf", "2020-03-15").with(member(1)))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void memberSelfLoansUsesJwtMemberId() throws Exception {
        mvc.perform(get("/api/v1/circulation/me/loans").with(member(4)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(2)))
                .andExpect(jsonPath("$.items[0].memberId").value(4));
        mvc.perform(get("/api/v1/circulation/me/loans").with(librarian()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void returnRestoresLoanAndReleasesCopy() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/1001/return")
                        .with(librarian()).header("Idempotency-Key", "return-1001")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"asOf\":\"2020-03-16\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("RETURNED"))
                .andExpect(jsonPath("$.returnedAt").value("2020-03-16"));
        verify(catalogClient, times(1)).release(6);
        assertThat(outboxRepository.findAll()).anySatisfy(e -> assertThat(e.getEventType()).isEqualTo("LoanReturned"));
        mvc.perform(post("/api/v1/circulation/loans/1001/return")
                        .with(librarian()).header("Idempotency-Key", "return-1001-again")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"asOf\":\"2020-03-16\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("LOAN_NOT_ACTIVE"));
    }

    @Test
    void returnMissingLoanReturns404() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/99999/return")
                        .with(librarian()).header("Idempotency-Key", "return-missing")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"asOf\":\"2020-03-16\"}"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("LOAN_NOT_FOUND"));
        mvc.perform(post("/api/v1/circulation/loans/abc/return")
                        .with(librarian()).header("Idempotency-Key", "return-bad-id")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"asOf\":\"2020-03-16\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void renewOnceThenLimitReachedAndOutboxEvent() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/1005/renew")
                        .with(librarian()).header("Idempotency-Key", "renew-1005-a")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.dueAt").value("2020-04-08"))
                .andExpect(jsonPath("$.renewalCount").value(1));
        mvc.perform(post("/api/v1/circulation/loans/1005/renew")
                        .with(librarian()).header("Idempotency-Key", "renew-1005-b")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("RENEWAL_LIMIT_REACHED"));
        assertThat(outboxRepository.findAll()).anySatisfy(e -> assertThat(e.getEventType()).isEqualTo("LoanRenewed"));
    }

    @Test
    void renewBoundariesOverdueReturnedAndDueToday() throws Exception {
        mvc.perform(post("/api/v1/circulation/loans/1003/renew")
                        .with(librarian()).header("Idempotency-Key", "renew-overdue")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("LOAN_OVERDUE"));
        mvc.perform(post("/api/v1/circulation/loans/1062/renew")
                        .with(librarian()).header("Idempotency-Key", "renew-returned")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("LOAN_NOT_ACTIVE"));
        mvc.perform(post("/api/v1/circulation/loans/1009/renew")
                        .with(librarian()).header("Idempotency-Key", "renew-due-today")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"asOf\":\"2020-03-15\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.dueAt").value("2020-03-29"))
                .andExpect(jsonPath("$.renewalCount").value(1));
    }

    @Test
    void overdueListingSortedWithCappedFines() throws Exception {
        String response = mvc.perform(get("/api/v1/circulation/loans/overdue").param("asOf", "2020-03-15").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.asOf").value("2020-03-15"))
                .andExpect(jsonPath("$.items", hasSize(5)))
                .andReturn().getResponse().getContentAsString();
        List<String> dueDates = com.jayway.jsonpath.JsonPath.read(response, "$.items[*].dueAt");
        assertThat(dueDates).containsExactly("2020-02-03", "2020-03-01", "2020-03-05", "2020-03-10", "2020-03-14");
        List<Integer> cents = com.jayway.jsonpath.JsonPath.read(response, "$.items[*].fineCents");
        assertThat(cents).containsExactly(2000, 700, 500, 250, 50);
    }

    @Test
    void overdueMissingOrInvalidAsOfReturns400() throws Exception {
        mvc.perform(get("/api/v1/circulation/loans/overdue").with(librarian()))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        mvc.perform(get("/api/v1/circulation/loans/overdue").param("asOf", "15-03-2020").with(librarian()))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void loanLookupAndMissingReturnsExpectedShapes() throws Exception {
        mvc.perform(get("/api/v1/circulation/loans/1001").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.bookTitle").value("Legacy Systems Field Guide"));
        mvc.perform(get("/api/v1/circulation/loans/99999").with(librarian()))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("LOAN_NOT_FOUND"));
        mvc.perform(get("/api/v1/circulation/loans/abc").with(librarian()))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        mvc.perform(get("/api/v1/circulation/members/999").with(librarian()))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("MEMBER_NOT_FOUND"));
    }
}
