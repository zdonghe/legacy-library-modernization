package ca.library.notification;

import ca.library.notification.store.DocumentStore;
import com.mongodb.client.MongoClient;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.RequestPostProcessor;

import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.hasItems;
import static org.hamcrest.Matchers.hasSize;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(classes = NotificationServiceApplication.class)
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Import(TestJwtConfig.class)
class NotificationApiIT {
    @Autowired
    MockMvc mvc;
    @Autowired
    DocumentStore store;
    @Autowired
    MongoClient mongoClient;
    @MockitoBean
    KafkaTemplate<String, String> kafkaTemplate;

    @BeforeEach
    void resetMongo() {
        mongoClient.getDatabase("library_notifications_test").drop();
        mongoClient.getDatabase("library_audit_test").drop();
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

    private String loanEvent(String eventId, String type, int loanId, int memberId, String title,
                             String dueAt, String returnedAt, String status) {
        return """
                {"eventId":"%s","eventType":"%s","schemaVersion":1,"occurredAt":"2020-03-15T12:00:00Z",
                 "aggregateId":"%d","correlationId":"corr-%d",
                 "data":{"loan":{"id":%d,"memberId":%d,"bookId":10,"bookTitle":"%s",
                 "checkedOutAt":"2020-03-11","dueAt":"%s","returnedAt":%s,"renewalCount":0,"status":"%s"}}}
                """.formatted(eventId, type, loanId, loanId, loanId, memberId, title, dueAt,
                returnedAt == null ? "null" : "\"" + returnedAt + "\"", status);
    }

    private String fineEvent(String eventId, int loanId, int memberId, int cents, String asOf) {
        return """
                {"eventId":"%s","eventType":"FineRecorded","schemaVersion":1,"occurredAt":"2020-03-15T12:00:00Z",
                 "aggregateId":"%d-%s","correlationId":"corr-fine",
                 "data":{"fine":{"loanId":%d,"memberId":%d,"bookId":10,"daysOverdue":1,"fineCents":%d,"asOf":"%s"}}}
                """.formatted(eventId, loanId, asOf, loanId, memberId, cents, asOf);
    }

    @Test
    void loanEventCreatesNotificationAndAuditAndIsIdempotent() throws Exception {
        String event = loanEvent("11111111-1111-1111-1111-111111111111", "LoanCheckedOut", 1005, 7,
                "Metadata for Shared Collections", "2020-03-29", null, "ACTIVE");
        var service = new ca.library.notification.service.NotificationService(store,
                new tools.jackson.databind.ObjectMapper(), kafkaTemplate,
                new ca.library.notification.service.EmailNotifier(
                        new org.springframework.beans.factory.support.DefaultListableBeanFactory().getBeanProvider(org.springframework.mail.javamail.JavaMailSender.class),
                        false, "to@example.test", "from@example.test"), "notification-events");
        assertThat(service.handleEvent(event)).isTrue();
        assertThat(store.countAudit()).isEqualTo(1);
        verify(kafkaTemplate, times(1)).send(org.mockito.ArgumentMatchers.eq("notification-events"), anyString(), anyString());

        mvc.perform(get("/api/v1/notifications").param("memberId", "7").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(1)))
                .andExpect(jsonPath("$.items[0].title").value("Book checked out"))
                .andExpect(jsonPath("$.items[0].message").value(containsString("2020-03-29")))
                .andExpect(jsonPath("$.items[0].read").value(false))
                .andExpect(jsonPath("$.totalItems").value(1));
        mvc.perform(get("/api/v1/notifications/me").with(member(7)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(1)));
        mvc.perform(get("/api/v1/notifications/me").with(member(8)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(0)));

        assertThat(service.handleEvent(event)).isFalse();
        assertThat(store.listNotifications(null, 0, 50).totalItems()).isEqualTo(1);
        assertThat(store.countAudit()).isEqualTo(1);
        verify(kafkaTemplate, times(1)).send(anyString(), anyString(), anyString());
    }

    @Test
    void eventTypesFormatMessagesAndPaginateNewestFirst() throws Exception {
        var json = new tools.jackson.databind.ObjectMapper();
        var service = new ca.library.notification.service.NotificationService(store, json, kafkaTemplate,
                new ca.library.notification.service.EmailNotifier(
                        new org.springframework.beans.factory.support.DefaultListableBeanFactory().getBeanProvider(org.springframework.mail.javamail.JavaMailSender.class),
                        false, "to@example.test", "from@example.test"), "notification-events");
        service.handleEvent(loanEvent("aaaaaaaa-1111-1111-1111-111111111111", "LoanCheckedOut", 2001, 12, "Book One", "2020-03-29", null, "ACTIVE"));
        service.handleEvent(loanEvent("bbbbbbbb-1111-1111-1111-111111111111", "LoanReturned", 2001, 12, "Book One", "2020-03-29", "2020-03-20", "RETURNED"));
        service.handleEvent(loanEvent("cccccccc-1111-1111-1111-111111111111", "LoanRenewed", 2001, 12, "Book One", "2020-04-12", null, "ACTIVE"));
        service.handleEvent(fineEvent("dddddddd-1111-1111-1111-111111111111", 2001, 12, 2000, "2020-03-15"));

        mvc.perform(get("/api/v1/notifications").param("memberId", "12").param("page", "0").param("size", "2").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(2)))
                .andExpect(jsonPath("$.totalItems").value(4))
                .andExpect(jsonPath("$.totalPages").value(2));
        mvc.perform(get("/api/v1/notifications").param("memberId", "12").param("page", "1").param("size", "2").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(2)));
        mvc.perform(get("/api/v1/notifications").param("memberId", "12").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items[*].title", hasItems("Book checked out", "Book returned", "Loan renewed", "Fine recorded")));
        assertThat(store.countAudit()).isEqualTo(4);
    }

    @Test
    void markReadEnforcesOptimisticRevisionAndOwnership() throws Exception {
        var service = new ca.library.notification.service.NotificationService(store,
                new tools.jackson.databind.ObjectMapper(), kafkaTemplate,
                new ca.library.notification.service.EmailNotifier(
                        new org.springframework.beans.factory.support.DefaultListableBeanFactory().getBeanProvider(org.springframework.mail.javamail.JavaMailSender.class),
                        false, "to@example.test", "from@example.test"), "notification-events");
        service.handleEvent(loanEvent("eeeeeeee-1111-1111-1111-111111111111", "LoanCheckedOut", 2002, 9, "Book Two", "2020-03-29", null, "ACTIVE"));
        String id = store.listNotifications(9, 0, 10).items().get(0).id();

        mvc.perform(patch("/api/v1/notifications/" + id + "/read").with(member(8))
                        .contentType(MediaType.APPLICATION_JSON).content("{\"read\":true,\"revision\":\"1-cloudant\"}"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mvc.perform(patch("/api/v1/notifications/" + id + "/read").with(member(9))
                        .contentType(MediaType.APPLICATION_JSON).content("{\"read\":true,\"revision\":\"1-cloudant\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.read").value(true));
        mvc.perform(patch("/api/v1/notifications/" + id + "/read").with(member(9))
                        .contentType(MediaType.APPLICATION_JSON).content("{\"read\":false,\"revision\":\"1-cloudant\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("REVISION_CONFLICT"));
        mvc.perform(patch("/api/v1/notifications/missing/read").with(librarian())
                        .contentType(MediaType.APPLICATION_JSON).content("{\"read\":true,\"revision\":\"1-cloudant\"}"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("NOTIFICATION_NOT_FOUND"));
        mvc.perform(patch("/api/v1/notifications/" + id + "/read").with(librarian())
                        .contentType(MediaType.APPLICATION_JSON).content("{\"read\":true}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void roleRulesAndValidation() throws Exception {
        mvc.perform(get("/api/v1/notifications")).andExpect(status().isUnauthorized())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
        mvc.perform(get("/api/v1/notifications").with(member(7)))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mvc.perform(get("/api/v1/notifications/me").with(librarian()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mvc.perform(get("/api/v1/notifications").param("page", "-1").with(librarian()))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
        mvc.perform(get("/api/v1/notifications/me").with(member(7)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(0)));
    }

    @Test
    void auditAppendOnlyContractInStore() {
        var doc = new ca.library.notification.model.AuditDocument("audit-x", "1-cloudant", "audit",
                UUID.randomUUID().toString(), "Test", 1, "1", "message", "2020-03-15T00:00:00Z", null);
        store.appendAudit(doc);
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> store.appendAudit(doc))
                .isInstanceOf(ca.library.notification.store.DocumentConflictException.class);
        assertThat(store.countAudit()).isEqualTo(1);
    }
}
