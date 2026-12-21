package ca.library.fines;

import ca.library.fines.domain.FineEntity;
import ca.library.fines.domain.FineRepository;
import ca.library.fines.domain.LoanProjectionRepository;
import ca.library.fines.domain.OutboxEventRepository;
import ca.library.fines.domain.ProcessedEventRepository;
import ca.library.fines.service.LoanEventConsumerService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.jdbc.Sql;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.RequestPostProcessor;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.hasSize;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(classes = FinesServiceApplication.class)
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Import(TestJwtConfig.class)
@Sql(scripts = "/sql/fines-test-data.sql", executionPhase = Sql.ExecutionPhase.BEFORE_TEST_METHOD)
class FinesApiIT {
    private static final String IMPORT_TWO = "F0101100010000160010005020200315\nF0101400011000190140070020200315\n";

    @Autowired
    MockMvc mvc;
    @Autowired
    FineRepository fineRepository;
    @Autowired
    LoanProjectionRepository projectionRepository;
    @Autowired
    ProcessedEventRepository processedEventRepository;
    @Autowired
    OutboxEventRepository outboxRepository;
    @Autowired
    LoanEventConsumerService consumerService;

    private static RequestPostProcessor librarian() {
        return jwt().authorities(new SimpleGrantedAuthority("ROLE_LIBRARIAN"))
                .jwt(j -> j.claim("preferred_username", "librarian-001"));
    }

    private static RequestPostProcessor member(int memberId) {
        return jwt().authorities(new SimpleGrantedAuthority("ROLE_MEMBER"))
                .jwt(j -> j.claim("memberId", String.valueOf(memberId))
                        .claim("preferred_username", "member-%03d".formatted(memberId)));
    }

    private static String jsonBody(String key, String value) {
        return "{\"" + key + "\":\"" + value.replace("\n", "\\n") + "\"}";
    }

    @Test
    void listFinesForMember11ReturnsSeededRowsSorted() throws Exception {
        mvc.perform(get("/api/v1/fines").param("memberId", "11").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(2)))
                .andExpect(jsonPath("$.items[0].loanId").value(1013))
                .andExpect(jsonPath("$.items[0].asOf").value("2020-03-10"))
                .andExpect(jsonPath("$.items[1].loanId").value(1014))
                .andExpect(jsonPath("$.totalItems").value(2));
    }

    @Test
    void listFinesPaginatesSortedByAsOfThenLoan() throws Exception {
        mvc.perform(get("/api/v1/fines").param("page", "1").param("size", "1").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(1)))
                .andExpect(jsonPath("$.items[0].loanId").value(1013))
                .andExpect(jsonPath("$.totalItems").value(3))
                .andExpect(jsonPath("$.totalPages").value(3));
    }

    @Test
    void memberSelfFinesUsesJwtIdentity() throws Exception {
        mvc.perform(get("/api/v1/fines/me").with(member(11)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(2)));
        mvc.perform(get("/api/v1/fines/me").with(member(1)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(0)));
        mvc.perform(get("/api/v1/fines/me").with(librarian()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void importFinesCreatesRecordsOutboxAndReplaysIdempotently() throws Exception {
        String body = jsonBody("finesData", IMPORT_TWO);
        String first = mvc.perform(post("/api/v1/fines/import").with(librarian())
                        .header("Idempotency-Key", "import-1")
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.imported").value(2))
                .andExpect(jsonPath("$.skipped").value(0))
                .andExpect(jsonPath("$.items", hasSize(2)))
                .andExpect(jsonPath("$.items[0].loanId").value(1011))
                .andReturn().getResponse().getContentAsString();
        assertThat(outboxRepository.findAll()).hasSize(2)
                .allSatisfy(e -> assertThat(e.getEventType()).isEqualTo("FineRecorded"));

        mvc.perform(post("/api/v1/fines/import").with(librarian())
                        .header("Idempotency-Key", "import-1")
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk())
                .andExpect(content().json(first, true));
        assertThat(outboxRepository.findAll()).hasSize(2);

        mvc.perform(post("/api/v1/fines/import").with(librarian())
                        .header("Idempotency-Key", "import-2")
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.imported").value(0))
                .andExpect(jsonPath("$.skipped").value(2))
                .andExpect(jsonPath("$.items", hasSize(0)));
        assertThat(outboxRepository.findAll()).hasSize(2);
    }

    @Test
    void importFinesSameKeyDifferentPayloadReturns409() throws Exception {
        mvc.perform(post("/api/v1/fines/import").with(librarian())
                        .header("Idempotency-Key", "conflict-key")
                        .contentType(MediaType.APPLICATION_JSON).content(jsonBody("finesData", IMPORT_TWO)))
                .andExpect(status().isOk());
        mvc.perform(post("/api/v1/fines/import").with(librarian())
                        .header("Idempotency-Key", "conflict-key")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(jsonBody("finesData", "F0100900009000140000000020200315\n")))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("IDEMPOTENCY_KEY_CONFLICT"));
    }

    @Test
    void importRejectsInvalidAndMismatchedRecords() throws Exception {
        mvc.perform(post("/api/v1/fines/import").with(librarian()).header("Idempotency-Key", "bad-len")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(jsonBody("finesData", "F010110001000016001005020200315\n")))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        mvc.perform(post("/api/v1/fines/import").with(librarian()).header("Idempotency-Key", "bad-prefix")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(jsonBody("finesData", "X0101100010000160010005020200315\n")))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        // Loan 1003 belongs to member 6/book 8; claim member 7 instead.
        mvc.perform(post("/api/v1/fines/import").with(librarian()).header("Idempotency-Key", "bad-ref")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(jsonBody("finesData", "F0100300007000080100050020200315\n")))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        assertThat(fineRepository.count()).isEqualTo(3);
        assertThat(outboxRepository.count()).isZero();
    }

    @Test
    void batchPreviewMatchesCobolFixture001() throws Exception {
        String loansDat = Files.readString(Path.of("../../legacy/golden/cobol/COBOL-001/loans.dat"));
        mvc.perform(post("/api/v1/fines/batch-preview").with(librarian())
                        .contentType(MediaType.APPLICATION_JSON).content(jsonBody("loansData", loansDat)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.asOf").value("2020-03-15"))
                .andExpect(jsonPath("$.fines", hasSize(8)))
                .andExpect(jsonPath("$.fines[0].loanId").value(1003))
                .andExpect(jsonPath("$.fines[0].daysOverdue").value(10))
                .andExpect(jsonPath("$.fines[0].fineCents").value(500))
                .andExpect(jsonPath("$.fines[1].daysOverdue").value(0))
                .andExpect(jsonPath("$.fines[3].daysOverdue").value(41))
                .andExpect(jsonPath("$.fines[3].fineCents").value(2000))
                .andExpect(jsonPath("$.fines[6].status").doesNotExist())
                .andExpect(jsonPath("$.fines[6].fineCents").value(0))
                .andExpect(jsonPath("$.summary.totalRecords").value(8))
                .andExpect(jsonPath("$.summary.overdueRecords").value(4))
                .andExpect(jsonPath("$.summary.totalFineCents").value(3250));
    }

    @Test
    void batchPreviewRejectsMalformedLoansData() throws Exception {
        mvc.perform(post("/api/v1/fines/batch-preview").with(librarian())
                        .contentType(MediaType.APPLICATION_JSON).content(jsonBody("loansData", "H20200315\nBAD")))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        mvc.perform(post("/api/v1/fines/batch-preview").with(librarian())
                        .contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void reconcileCalculateAndIdempotentReplay() throws Exception {
        mvc.perform(get("/api/v1/fines/reconciliation").param("asOf", "2020-03-10").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.matched").value(true))
                .andExpect(jsonPath("$.computedCount").value(3))
                .andExpect(jsonPath("$.persistedCount").value(3))
                .andExpect(jsonPath("$.totalComputedCents").value(2500))
                .andExpect(jsonPath("$.totalPersistedCents").value(2500));

        mvc.perform(get("/api/v1/fines/reconciliation").param("asOf", "2020-03-15").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.matched").value(false))
                .andExpect(jsonPath("$.missing", hasSize(5)));

        String calcBody = "{\"asOf\":\"2020-03-15\"}";
        String first = mvc.perform(post("/api/v1/fines/calculate").with(librarian())
                        .header("Idempotency-Key", "calc-1")
                        .contentType(MediaType.APPLICATION_JSON).content(calcBody))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.asOf").value("2020-03-15"))
                .andExpect(jsonPath("$.calculated").value(5))
                .andExpect(jsonPath("$.persisted").value(5))
                .andExpect(jsonPath("$.items", hasSize(5)))
                .andExpect(jsonPath("$.items[0].loanId").value(1013))
                .andExpect(jsonPath("$.items[0].fineCents").value(2000))
                .andReturn().getResponse().getContentAsString();
        assertThat(outboxRepository.count()).isEqualTo(5);

        mvc.perform(post("/api/v1/fines/calculate").with(librarian())
                        .header("Idempotency-Key", "calc-1")
                        .contentType(MediaType.APPLICATION_JSON).content(calcBody))
                .andExpect(status().isOk()).andExpect(content().json(first, true));
        assertThat(outboxRepository.count()).isEqualTo(5);

        mvc.perform(post("/api/v1/fines/calculate").with(librarian())
                        .header("Idempotency-Key", "calc-2")
                        .contentType(MediaType.APPLICATION_JSON).content(calcBody))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.calculated").value(5))
                .andExpect(jsonPath("$.persisted").value(0));
        assertThat(outboxRepository.count()).isEqualTo(5);

        mvc.perform(get("/api/v1/fines/reconciliation").param("asOf", "2020-03-15").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.matched").value(true))
                .andExpect(jsonPath("$.computedCount").value(5))
                .andExpect(jsonPath("$.persistedCount").value(5));
    }

    @Test
    void reconciliationDetectsExtraPersistedFine() throws Exception {
        fineRepository.saveAndFlush(new FineEntity(1015, 11, 20, 1, 50, LocalDate.of(2020, 3, 10), Instant.now()));
        mvc.perform(get("/api/v1/fines/reconciliation").param("asOf", "2020-03-10").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.matched").value(false))
                .andExpect(jsonPath("$.extra", hasSize(1)))
                .andExpect(jsonPath("$.extra[0].loanId").value(1015));
        mvc.perform(get("/api/v1/fines/reconciliation").with(librarian()))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        mvc.perform(get("/api/v1/fines/reconciliation").param("asOf", "15-03-2020").with(librarian()))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void loanEventConsumerUpsertsAndDeduplicates() {
        String event = """
                {"eventId":"11111111-1111-1111-1111-111111111111","eventType":"LoanCheckedOut","schemaVersion":1,
                 "occurredAt":"2020-03-15T12:00:00Z","aggregateId":"2000","correlationId":"corr-1",
                 "data":{"loan":{"id":2000,"memberId":2,"bookId":3,"bookTitle":"New Book","checkedOutAt":"2020-03-15",
                 "dueAt":"2020-03-29","returnedAt":null,"renewalCount":0,"status":"ACTIVE"}}}
                """;
        assertThat(consumerService.consume(event)).isTrue();
        assertThat(consumerService.consume(event)).isFalse();
        assertThat(projectionRepository.findById(2000)).isPresent()
                .get().satisfies(p -> {
                    assertThat(p.getBookTitle()).isEqualTo("New Book");
                    assertThat(p.getStatus()).isEqualTo("ACTIVE");
                });
        assertThat(processedEventRepository.count()).isEqualTo(1);

        String returned = event.replace("11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222")
                .replace("\"returnedAt\":null", "\"returnedAt\":\"2020-03-20\"")
                .replace("\"status\":\"ACTIVE\"", "\"status\":\"RETURNED\"");
        assertThat(consumerService.consume(returned)).isTrue();
        assertThat(projectionRepository.findById(2000).orElseThrow().getStatus()).isEqualTo("RETURNED");
        assertThat(processedEventRepository.count()).isEqualTo(2);
    }

    @Test
    void malformedEventThrowsForDeadLetterHandling() {
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> consumerService.consume("{\"eventId\":\"not-a-uuid\"}"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void securityRulesEnforced() throws Exception {
        mvc.perform(get("/api/v1/fines")).andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
        mvc.perform(post("/api/v1/fines/import").with(member(11)).header("Idempotency-Key", "member-import")
                        .contentType(MediaType.APPLICATION_JSON).content(jsonBody("finesData", IMPORT_TWO)))
                .andExpect(status().isForbidden()).andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mvc.perform(post("/api/v1/fines/batch-preview").with(member(11))
                        .contentType(MediaType.APPLICATION_JSON).content(jsonBody("loansData", "H20200315\n")))
                .andExpect(status().isForbidden()).andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mvc.perform(get("/api/v1/fines/reconciliation").param("asOf", "2020-03-10").with(member(11)))
                .andExpect(status().isForbidden());
        mvc.perform(post("/api/v1/fines/import").with(librarian())
                        .contentType(MediaType.APPLICATION_JSON).content(jsonBody("finesData", IMPORT_TWO)))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }
}
