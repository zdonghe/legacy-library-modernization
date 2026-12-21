package ca.library.notification.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

@Component
public class NotificationEventListener {
    private static final Logger log = LoggerFactory.getLogger(NotificationEventListener.class);
    private final NotificationService notificationService;

    public NotificationEventListener(NotificationService notificationService) {
        this.notificationService = notificationService;
    }

    @KafkaListener(topics = {"${kafka.topics.loan-events:loan-events}", "${kafka.topics.fine-events:fine-events}"},
            groupId = "${kafka.consumer.group-id:notification-service}")
    public void onEvent(String payload) {
        boolean applied = notificationService.handleEvent(payload);
        if (!applied) {
            log.debug("Ignoring duplicate or already-processed event");
        }
    }
}
