package ca.library.fines.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

@Component
public class LoanEventListener {
    private static final Logger log = LoggerFactory.getLogger(LoanEventListener.class);
    private final LoanEventConsumerService consumerService;

    public LoanEventListener(LoanEventConsumerService consumerService) {
        this.consumerService = consumerService;
    }

    @KafkaListener(topics = "${kafka.topics.loan-events:loan-events}", groupId = "${kafka.consumer.group-id:fines-service}")
    public void onLoanEvent(String payload) {
        boolean applied = consumerService.consume(payload);
        if (!applied) {
            log.debug("Ignoring duplicate loan event");
        }
    }
}
