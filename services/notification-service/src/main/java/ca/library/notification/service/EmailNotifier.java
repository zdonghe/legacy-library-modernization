package ca.library.notification.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.mail.MailException;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.stereotype.Component;

/**
 * Optional SMTP delivery (MailHog in local Compose). Disabled by default so
 * notification persistence and event flow never depend on an SMTP server.
 */
@Component
public class EmailNotifier {
    private static final Logger log = LoggerFactory.getLogger(EmailNotifier.class);
    private final ObjectProvider<JavaMailSender> mailSenderProvider;
    private final boolean enabled;
    private final String to;
    private final String from;

    public EmailNotifier(ObjectProvider<JavaMailSender> mailSenderProvider,
                         @Value("${notification.email.enabled:false}") boolean enabled,
                         @Value("${notification.email.to:library-notifications@example.test}") String to,
                         @Value("${spring.mail.username:library-notifications@example.test}") String from) {
        this.mailSenderProvider = mailSenderProvider;
        this.enabled = enabled;
        this.to = to;
        this.from = from;
    }

    public boolean send(String subject, String body) {
        if (!enabled) {
            return false;
        }
        JavaMailSender sender = mailSenderProvider.getIfAvailable();
        if (sender == null) {
            log.warn("Email enabled but no JavaMailSender is configured; skipping SMTP delivery");
            return false;
        }
        try {
            SimpleMailMessage message = new SimpleMailMessage();
            message.setFrom(from);
            message.setTo(to);
            message.setSubject(subject);
            message.setText(body);
            sender.send(message);
            return true;
        } catch (MailException ex) {
            // SMTP delivery is best-effort; notification persistence already succeeded.
            log.warn("SMTP delivery failed: {}", ex.getMessage());
            return false;
        }
    }
}
