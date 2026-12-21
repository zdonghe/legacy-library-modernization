package ca.library.notification;

import ca.library.notification.service.EmailNotifier;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.mail.MailSendException;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class EmailNotifierTest {

    @SuppressWarnings("unchecked")
    private static ObjectProvider<JavaMailSender> provider(JavaMailSender sender) {
        ObjectProvider<JavaMailSender> provider = mock(ObjectProvider.class);
        when(provider.getIfAvailable()).thenReturn(sender);
        return provider;
    }

    @Test
    void disabledDoesNotSend() {
        JavaMailSender sender = mock(JavaMailSender.class);
        EmailNotifier notifier = new EmailNotifier(provider(sender), false, "to@example.test", "from@example.test");
        assertThat(notifier.send("Subject", "Body")).isFalse();
        verify(sender, never()).send(any(SimpleMailMessage.class));
    }

    @Test
    void enabledSendsSimpleMessage() {
        JavaMailSender sender = mock(JavaMailSender.class);
        EmailNotifier notifier = new EmailNotifier(provider(sender), true, "to@example.test", "from@example.test");
        assertThat(notifier.send("Subject", "Body")).isTrue();
        verify(sender).send(any(SimpleMailMessage.class));
    }

    @Test
    void smtpFailureIsSwallowed() {
        JavaMailSender sender = mock(JavaMailSender.class);
        doThrow(new MailSendException("smtp down")).when(sender).send(any(SimpleMailMessage.class));
        EmailNotifier notifier = new EmailNotifier(provider(sender), true, "to@example.test", "from@example.test");
        assertThat(notifier.send("Subject", "Body")).isFalse();
    }

    @Test
    void missingSenderWhenEnabledReturnsFalse() {
        EmailNotifier notifier = new EmailNotifier(provider(null), true, "to@example.test", "from@example.test");
        assertThat(notifier.send("Subject", "Body")).isFalse();
    }
}
