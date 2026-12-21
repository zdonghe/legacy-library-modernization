package ca.library.circulation.service;

import java.time.LocalDate;
import java.time.temporal.ChronoUnit;

/**
 * Canonical fines/overdue arithmetic matching the COBOL batch and legacy rules:
 * 50 cents per overdue day, capped at 2000 cents per loan.
 */
public final class FinePolicy {
    public static final int CENTS_PER_DAY = 50;
    public static final int CAP_CENTS = 2000;

    private FinePolicy() {
    }

    public static int daysOverdue(LocalDate dueAt, LocalDate asOf, String status) {
        if (!"ACTIVE".equals(status) || dueAt == null || asOf == null || !dueAt.isBefore(asOf)) {
            return 0;
        }
        long days = ChronoUnit.DAYS.between(dueAt, asOf);
        return (int) Math.min(days, 999_999_999L);
    }

    public static int fineCents(LocalDate dueAt, LocalDate asOf, String status) {
        int days = daysOverdue(dueAt, asOf, status);
        return days == 0 ? 0 : (int) Math.min((long) days * CENTS_PER_DAY, CAP_CENTS);
    }
}
