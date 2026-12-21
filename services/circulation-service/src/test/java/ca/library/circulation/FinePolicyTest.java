package ca.library.circulation;

import ca.library.circulation.service.FinePolicy;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThat;

class FinePolicyTest {
    private static final LocalDate DUE = LocalDate.of(2020, 3, 15);

    @Test
    void notOverdueOnDueDateYieldsZero() {
        assertThat(FinePolicy.daysOverdue(DUE, DUE, "ACTIVE")).isZero();
        assertThat(FinePolicy.fineCents(DUE, DUE, "ACTIVE")).isZero();
    }

    @Test
    void oneDayOverdueIsFiftyCents() {
        assertThat(FinePolicy.fineCents(DUE, DUE.plusDays(1), "ACTIVE")).isEqualTo(50);
    }

    @Test
    void fortyDaysIsExactlyCap() {
        assertThat(FinePolicy.fineCents(DUE, DUE.plusDays(40), "ACTIVE")).isEqualTo(2000);
    }

    @Test
    void fortyOneDaysIsCappedAndReportsActualDays() {
        assertThat(FinePolicy.daysOverdue(DUE, DUE.plusDays(41), "ACTIVE")).isEqualTo(41);
        assertThat(FinePolicy.fineCents(DUE, DUE.plusDays(41), "ACTIVE")).isEqualTo(2000);
    }

    @Test
    void fourHundredDaysIsCapped() {
        assertThat(FinePolicy.daysOverdue(DUE, DUE.plusDays(400), "ACTIVE")).isEqualTo(400);
        assertThat(FinePolicy.fineCents(DUE, DUE.plusDays(400), "ACTIVE")).isEqualTo(2000);
    }

    @Test
    void returnedLoanNeverAccruesFine() {
        assertThat(FinePolicy.daysOverdue(DUE, DUE.plusDays(100), "RETURNED")).isZero();
        assertThat(FinePolicy.fineCents(DUE, DUE.plusDays(100), "RETURNED")).isZero();
    }
}
