package ca.library.fines.service;

import java.time.LocalDate;
import java.time.temporal.ChronoUnit;

/**
 * Canonical fine rule matching the GnuCOBOL FINESCALC batch and legacy Java:
 * 50 cents per overdue day, capped at 2000 cents (CAD 20.00), zero if not
 * overdue or not active.
 */
public final class FineRules {
    public static final int CENTS_PER_DAY = 50;
    public static final int CAP_CENTS = 2000;

    private FineRules() {
    }

    public static int daysOverdue(LocalDate dueAt, LocalDate asOf, String status) {
        if (!isActive(status) || dueAt == null || asOf == null || !dueAt.isBefore(asOf)) {
            return 0;
        }
        return (int) ChronoUnit.DAYS.between(dueAt, asOf);
    }

    public static int fineCents(LocalDate dueAt, LocalDate asOf, String status) {
        int days = daysOverdue(dueAt, asOf, status);
        return days == 0 ? 0 : (int) Math.min((long) days * CENTS_PER_DAY, CAP_CENTS);
    }

    public static boolean isActive(String status) {
        return "ACTIVE".equals(status) || "A".equals(status);
    }
}
