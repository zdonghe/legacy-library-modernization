package ca.library.fines;

import ca.library.fines.service.FineRules;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThat;

class FineRulesTest {
    private static final LocalDate DUE = LocalDate.of(2020, 3, 15);

    @Test
    void notOverdueIsZero() {
        assertThat(FineRules.daysOverdue(DUE, DUE, "ACTIVE")).isZero();
        assertThat(FineRules.fineCents(DUE, DUE.minusDays(1), "ACTIVE")).isZero();
    }

    @Test
    void oneDayIsFiftyCents() {
        assertThat(FineRules.daysOverdue(DUE, DUE.plusDays(1), "ACTIVE")).isEqualTo(1);
        assertThat(FineRules.fineCents(DUE, DUE.plusDays(1), "ACTIVE")).isEqualTo(50);
    }

    @Test
    void fourteenDaysIsSevenHundredCents() {
        assertThat(FineRules.fineCents(DUE, DUE.plusDays(14), "ACTIVE")).isEqualTo(700);
    }

    @Test
    void fortyDaysIsCapBoundary() {
        assertThat(FineRules.fineCents(DUE, DUE.plusDays(40), "ACTIVE")).isEqualTo(2000);
    }

    @Test
    void fortyOneDaysCapsFineButReportsActualDays() {
        assertThat(FineRules.daysOverdue(DUE, DUE.plusDays(41), "ACTIVE")).isEqualTo(41);
        assertThat(FineRules.fineCents(DUE, DUE.plusDays(41), "ACTIVE")).isEqualTo(2000);
    }

    @Test
    void returnedStatusNeverAccrues() {
        assertThat(FineRules.daysOverdue(DUE, DUE.plusDays(100), "RETURNED")).isZero();
        assertThat(FineRules.fineCents(DUE, DUE.plusDays(100), "R")).isZero();
    }

    @Test
    void fixedActiveMarkerAccepted() {
        assertThat(FineRules.isActive("A")).isTrue();
        assertThat(FineRules.isActive("ACTIVE")).isTrue();
        assertThat(FineRules.isActive("R")).isFalse();
    }
}
