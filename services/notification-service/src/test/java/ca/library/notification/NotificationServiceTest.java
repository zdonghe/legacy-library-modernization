package ca.library.notification;

import ca.library.notification.model.AuditDocument;
import ca.library.notification.model.NotificationDocument;
import ca.library.notification.service.EmailNotifier;
import ca.library.notification.service.NotificationService;
import ca.library.notification.store.DocumentStore;
import tools.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.kafka.core.KafkaTemplate;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class NotificationServiceTest {
    private DocumentStore store;
    private KafkaTemplate<String, String> kafka;
    private EmailNotifier email;
    private NotificationService service;

    @BeforeEach
    @SuppressWarnings("unchecked")
    void setUp() {
        store = mock(DocumentStore.class);
        kafka = mock(KafkaTemplate.class);
        email = mock(EmailNotifier.class);
        service = new NotificationService(store, new ObjectMapper(), kafka, email, "notification-events");
        when(store.isEventProcessed(anyString(), eq(NotificationService.CONSUMER_GROUP))).thenReturn(false);
        when(store.markEventProcessedIfNew(anyString(), eq(NotificationService.CONSUMER_GROUP))).thenReturn(true);
    }

    private static String loanEvent(String eventId, String type, String returnedAt, String dueAt, String status) {
        return """
                {"eventId":"%s","eventType":"%s","schemaVersion":1,"occurredAt":"2020-03-15T12:00:00Z",
                 "aggregateId":"1005","correlationId":"corr-1",
                 "data":{"loan":{"id":1005,"memberId":7,"bookId":10,"bookTitle":"Metadata for Shared Collections",
                 "checkedOutAt":"2020-03-11","dueAt":"%s","returnedAt":%s,"renewalCount":0,"status":"%s"}}}
                """.formatted(eventId, type, dueAt, returnedAt == null ? "null" : "\"" + returnedAt + "\"", status);
    }

    @Test
    void checkedOutEventStoresNotificationAuditAndPublishes() {
        String event = loanEvent("11111111-1111-1111-1111-111111111111", "LoanCheckedOut", null, "2020-03-29", "ACTIVE");
        assertThat(service.handleEvent(event)).isTrue();
        ArgumentCaptor<NotificationDocument> docCaptor = ArgumentCaptor.forClass(NotificationDocument.class);
        verify(store).putNotification(docCaptor.capture());
        NotificationDocument doc = docCaptor.getValue();
        assertThat(doc.id()).isEqualTo("notif-11111111-1111-1111-1111-111111111111");
        assertThat(doc.memberId()).isEqualTo(7);
        assertThat(doc.loanId()).isEqualTo(1005);
        assertThat(doc.title()).isEqualTo("Book checked out");
        assertThat(doc.message()).contains("Metadata for Shared Collections", "2020-03-29");
        ArgumentCaptor<AuditDocument> auditCaptor = ArgumentCaptor.forClass(AuditDocument.class);
        verify(store).appendAudit(auditCaptor.capture());
        assertThat(auditCaptor.getValue().type()).isEqualTo("audit");
        assertThat(auditCaptor.getValue().correlationId()).isEqualTo("corr-1");
        verify(kafka).send(eq("notification-events"), anyString(), anyString());
    }

    @Test
    void returnedAndRenewedContentFormatting() {
        service.handleEvent(loanEvent("22222222-2222-2222-2222-222222222222", "LoanReturned", "2020-03-20", "2020-03-29", "RETURNED"));
        ArgumentCaptor<NotificationDocument> returned = ArgumentCaptor.forClass(NotificationDocument.class);
        verify(store).putNotification(returned.capture());
        assertThat(returned.getValue().title()).isEqualTo("Book returned");
        assertThat(returned.getValue().message()).contains("returned on 2020-03-20");

        service.handleEvent(loanEvent("33333333-3333-3333-3333-333333333333", "LoanRenewed", null, "2020-04-12", "ACTIVE"));
        ArgumentCaptor<NotificationDocument> renewed = ArgumentCaptor.forClass(NotificationDocument.class);
        verify(store, org.mockito.Mockito.times(2)).putNotification(renewed.capture());
        assertThat(renewed.getAllValues().get(1).title()).isEqualTo("Loan renewed");
        assertThat(renewed.getAllValues().get(1).message()).contains("new due date 2020-04-12");
    }

    @Test
    void fineEventFormatsDollarAmount() {
        String event = """
                {"eventId":"44444444-4444-4444-4444-444444444444","eventType":"FineRecorded","schemaVersion":1,
                 "occurredAt":"2020-03-15T12:00:00Z","aggregateId":"1013-2020-03-15","correlationId":null,
                 "data":{"fine":{"loanId":1013,"memberId":11,"bookId":18,"daysOverdue":41,"fineCents":2000,"asOf":"2020-03-15"}}}
                """;
        assertThat(service.handleEvent(event)).isTrue();
        ArgumentCaptor<NotificationDocument> doc = ArgumentCaptor.forClass(NotificationDocument.class);
        verify(store).putNotification(doc.capture());
        assertThat(doc.getValue().title()).isEqualTo("Fine recorded");
        assertThat(doc.getValue().message()).isEqualTo("Fine of CAD $20.00 recorded for loan 1013 as of 2020-03-15.");
    }

    @Test
    void processedEventIsIgnored() {
        when(store.isEventProcessed(anyString(), eq(NotificationService.CONSUMER_GROUP))).thenReturn(true);
        String event = loanEvent("55555555-5555-5555-5555-555555555555", "LoanCheckedOut", null, "2020-03-29", "ACTIVE");
        assertThat(service.handleEvent(event)).isFalse();
        verify(store, never()).putNotification(any());
        verify(store, never()).appendAudit(any());
    }

    @Test
    void unsupportedOrMalformedEventThrows() {
        assertThatThrownBy(() -> service.handleEvent("{\"eventId\":\"66666666-6666-6666-6666-666666666666\",\"eventType\":\"Unknown\"}"))
                .isInstanceOf(IllegalArgumentException.class).hasMessageContaining("Unsupported event type");
        assertThatThrownBy(() -> service.handleEvent("not-json")).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> service.handleEvent("{\"eventId\":\"bad\"}")).isInstanceOf(IllegalArgumentException.class);
    }
}
