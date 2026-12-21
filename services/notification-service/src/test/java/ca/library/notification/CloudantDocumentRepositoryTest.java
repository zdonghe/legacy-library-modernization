package ca.library.notification;

import ca.library.notification.model.AuditDocument;
import ca.library.notification.model.NotificationDocument;
import ca.library.notification.store.CloudantDocumentRepository;
import ca.library.notification.store.DocumentConflictException;
import tools.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.header;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.jsonPath;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

class CloudantDocumentRepositoryTest {
    private MockRestServiceServer server;
    private CloudantDocumentRepository repo;

    @BeforeEach
    void setUp() {
        RestClient.Builder builder = RestClient.builder().baseUrl("https://cloudant.example.test")
                .defaultHeader("Authorization", "Bearer test-token");
        server = MockRestServiceServer.bindTo(builder).build();
        repo = new CloudantDocumentRepository(builder.build(), new ObjectMapper(),
                "library_notifications", "library_audit");
    }

    @Test
    void putNotificationUsesPutAndTreatsConflictAsIdempotent() {
        server.expect(requestTo("https://cloudant.example.test/library_notifications/notif-1"))
                .andExpect(method(HttpMethod.PUT))
                .andExpect(header("Authorization", "Bearer test-token"))
                .andExpect(jsonPath("$._id").value("notif-1"))
                .andExpect(jsonPath("$.type").value("notification"))
                .andExpect(jsonPath("$._rev").doesNotExist())
                .andRespond(withStatus(org.springframework.http.HttpStatus.CONFLICT)
                        .contentType(MediaType.APPLICATION_JSON).body("{\"error\":\"conflict\"}"));
        repo.putNotification(new NotificationDocument("notif-1", "1-cloudant", "notification", 4, 1001,
                "LoanCheckedOut", "Book checked out", "msg", "2020-03-15T00:00:00Z", false));
        server.verify();
    }

    @Test
    void appendAuditConflictRaisesDocumentConflict() {
        server.expect(requestTo("https://cloudant.example.test/library_audit/audit-1"))
                .andExpect(method(HttpMethod.PUT))
                .andExpect(jsonPath("$.type").value("audit"))
                .andExpect(jsonPath("$._rev").doesNotExist())
                .andRespond(withStatus(org.springframework.http.HttpStatus.CONFLICT)
                        .contentType(MediaType.APPLICATION_JSON).body("{\"error\":\"conflict\"}"));
        AuditDocument audit = new AuditDocument("audit-1", "1-cloudant", "audit", "evt-1", "LoanCheckedOut",
                4, "1001", "msg", "2020-03-15T00:00:00Z", "corr-1");
        assertThatThrownBy(() -> repo.appendAudit(audit)).isInstanceOf(DocumentConflictException.class);
        server.verify();
    }

    @Test
    void updateReadUsesIfMatchAndRevOptimisticLocking() {
        String docJson = """
                {"_id":"notif-1","_rev":"1-abc","type":"notification","memberId":4,"loanId":1001,
                 "eventType":"LoanCheckedOut","title":"Book checked out","message":"msg","createdAt":"2020-03-15T00:00:00Z","read":false}
                """;
        server.expect(requestTo("https://cloudant.example.test/library_notifications/notif-1"))
                .andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess(docJson, MediaType.APPLICATION_JSON));
        server.expect(requestTo("https://cloudant.example.test/library_notifications/notif-1"))
                .andExpect(method(HttpMethod.PUT))
                .andExpect(header("If-Match", "1-abc"))
                .andExpect(jsonPath("$._rev").value("1-abc"))
                .andExpect(jsonPath("$.read").value(true))
                .andRespond(withSuccess("{\"ok\":true,\"id\":\"notif-1\",\"rev\":\"2-def\"}", MediaType.APPLICATION_JSON));
        NotificationDocument updated = repo.updateNotificationRead("notif-1", true, "1-abc");
        assertThat(updated.rev()).isEqualTo("2-def");
        assertThat(updated.read()).isTrue();
        server.verify();
    }

    @Test
    void updateReadConflictRaisesDocumentConflict() {
        String docJson = """
                {"_id":"notif-1","_rev":"2-current","type":"notification","memberId":4,"loanId":1001,
                 "eventType":"LoanCheckedOut","title":"Book checked out","message":"msg","createdAt":"2020-03-15T00:00:00Z","read":false}
                """;
        server.expect(requestTo("https://cloudant.example.test/library_notifications/notif-1"))
                .andExpect(method(HttpMethod.GET)).andRespond(withSuccess(docJson, MediaType.APPLICATION_JSON));
        server.expect(requestTo("https://cloudant.example.test/library_notifications/notif-1"))
                .andExpect(method(HttpMethod.PUT))
                .andRespond(withStatus(org.springframework.http.HttpStatus.CONFLICT)
                        .contentType(MediaType.APPLICATION_JSON).body("{\"error\":\"conflict\"}"));
        assertThatThrownBy(() -> repo.updateNotificationRead("notif-1", true, "1-old"))
                .isInstanceOf(DocumentConflictException.class);
        server.verify();
    }

    @Test
    void ensureIndexesSkipsExistingAndCreatesMissing() {
        server.expect(requestTo("https://cloudant.example.test/library_notifications/_index"))
                .andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess("""
                        {"indexes":[{"name":"notifications-by-type-created-at"}]}
                        """, MediaType.APPLICATION_JSON));
        server.expect(requestTo("https://cloudant.example.test/library_notifications/_index"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(jsonPath("$.name").value("notifications-by-type-member-created-at"))
                .andExpect(jsonPath("$.type").value("json"))
                .andExpect(jsonPath("$.index.fields[0]").value("type"))
                .andExpect(jsonPath("$.index.fields[1]").value("memberId"))
                .andExpect(jsonPath("$.index.fields[2]").value("createdAt"))
                .andRespond(withSuccess("{\"result\":\"created\"}", MediaType.APPLICATION_JSON));
        repo.ensureIndexes();
        server.verify();
    }

    @Test
    void findMissingReturnsEmpty() {
        server.expect(requestTo("https://cloudant.example.test/library_notifications/missing"))
                .andExpect(method(HttpMethod.GET))
                .andRespond(withStatus(org.springframework.http.HttpStatus.NOT_FOUND)
                        .contentType(MediaType.APPLICATION_JSON).body("{\"error\":\"not_found\"}"));
        assertThat(repo.findNotification("missing")).isEmpty();
        server.verify();
    }

    @Test
    void processedMarkersUseCreateOnlySemantics() {
        String key = "processed-notification-service-11111111-1111-1111-1111-111111111111";
        server.expect(requestTo("https://cloudant.example.test/library_notifications/" + key))
                .andExpect(method(HttpMethod.GET))
                .andRespond(withStatus(org.springframework.http.HttpStatus.NOT_FOUND));
        server.expect(requestTo("https://cloudant.example.test/library_notifications/" + key))
                .andExpect(method(HttpMethod.PUT))
                .andExpect(jsonPath("$.type").value("processed_event"))
                .andRespond(withSuccess("{\"ok\":true,\"rev\":\"1-a\"}", MediaType.APPLICATION_JSON));
        server.expect(requestTo("https://cloudant.example.test/library_notifications/" + key))
                .andExpect(method(HttpMethod.PUT))
                .andRespond(withStatus(org.springframework.http.HttpStatus.CONFLICT)
                        .contentType(MediaType.APPLICATION_JSON).body("{\"error\":\"conflict\"}"));
        assertThat(repo.isEventProcessed("11111111-1111-1111-1111-111111111111", "notification-service")).isFalse();
        assertThat(repo.markEventProcessedIfNew("11111111-1111-1111-1111-111111111111", "notification-service")).isTrue();
        assertThat(repo.markEventProcessedIfNew("11111111-1111-1111-1111-111111111111", "notification-service")).isFalse();
        server.verify();
    }

    @Test
    void listNotificationsUsesFindAndCountsAuditViaDocCount() {
        server.expect(requestTo("https://cloudant.example.test/library_notifications/_find"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(jsonPath("$.selector.memberId").value(4))
                .andExpect(jsonPath("$.limit").value(10))
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andRespond(withSuccess("""
                        {"docs":[{"_id":"notif-1","_rev":"1-a","type":"notification","memberId":4,"loanId":1001,
                        "eventType":"LoanCheckedOut","title":"T","message":"M","createdAt":"2020-03-15T00:00:00Z","read":false}]}
                        """, MediaType.APPLICATION_JSON));
        server.expect(requestTo("https://cloudant.example.test/library_notifications/_find"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(jsonPath("$.fields[0]").value("_id"))
                .andRespond(withSuccess("{\"docs\":[{\"_id\":\"notif-1\"}]}", MediaType.APPLICATION_JSON));
        server.expect(requestTo("https://cloudant.example.test/library_audit"))
                .andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess("{\"doc_count\":7}", MediaType.APPLICATION_JSON));
        var page = repo.listNotifications(4, 0, 10);
        assertThat(page.items()).hasSize(1);
        assertThat(page.totalItems()).isEqualTo(1);
        assertThat(repo.countAudit()).isEqualTo(7);
        server.verify();
    }
}
