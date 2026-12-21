package ca.library.fines;

import ca.library.fines.service.FineBatchParser;
import ca.library.fines.web.DomainException;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class FineBatchParserTest {
    private static final String VALID_LOANS = "H20200315\n"
            + "D01003000060000820200305A\n"
            + "D01005000070001020200325A\n"
            + "D01013000110001820200203A\n";

    @Test
    void parsesValidLoansHeaderAndDetails() {
        var parsed = FineBatchParser.parseLoansData(VALID_LOANS);
        assertThat(parsed.asOf()).isEqualTo(LocalDate.of(2020, 3, 15));
        assertThat(parsed.records()).hasSize(3);
        assertThat(parsed.records().get(0).loanId()).isEqualTo(1003);
        assertThat(parsed.records().get(0).dueDate()).isEqualTo(LocalDate.of(2020, 3, 5));
        assertThat(parsed.records().get(2).status()).isEqualTo("A");
    }

    @Test
    void rejectsBadHeader() {
        assertThatThrownBy(() -> FineBatchParser.parseLoansData("X20200315\n")).isInstanceOf(DomainException.class);
        assertThatThrownBy(() -> FineBatchParser.parseLoansData("H20201340\n")).isInstanceOf(DomainException.class);
        assertThatThrownBy(() -> FineBatchParser.parseLoansData("")).isInstanceOf(DomainException.class);
    }

    @Test
    void rejectsBadDetailLengthPrefixAndDigits() {
        assertThatThrownBy(() -> FineBatchParser.parseLoansData("H20200315\nD01003000060000820200305\n"))
                .isInstanceOf(DomainException.class);
        assertThatThrownBy(() -> FineBatchParser.parseLoansData("H20200315\nX01003000060000820200305A\n"))
                .isInstanceOf(DomainException.class);
        assertThatThrownBy(() -> FineBatchParser.parseLoansData("H20200315\nD01A03000060000820200305A\n"))
                .isInstanceOf(DomainException.class);
    }

    @Test
    void previewComputesSummaryAndCaps() {
        var preview = FineBatchParser.preview(FineBatchParser.parseLoansData(VALID_LOANS));
        assertThat(preview.asOf()).isEqualTo("2020-03-15");
        assertThat(preview.fines()).hasSize(3);
        assertThat(preview.fines().get(0).daysOverdue()).isEqualTo(10);
        assertThat(preview.fines().get(0).fineCents()).isEqualTo(500);
        assertThat(preview.fines().get(1).daysOverdue()).isZero();
        assertThat(preview.fines().get(1).fineCents()).isZero();
        assertThat(preview.fines().get(2).daysOverdue()).isEqualTo(41);
        assertThat(preview.fines().get(2).fineCents()).isEqualTo(2000);
        assertThat(preview.summary().totalRecords()).isEqualTo(3);
        assertThat(preview.summary().overdueRecords()).isEqualTo(2);
        assertThat(preview.summary().totalFineCents()).isEqualTo(2500);
    }

    @Test
    void returnedStatusYieldsZeroInPreview() {
        var preview = FineBatchParser.preview(FineBatchParser.parseLoansData(
                "H20200315\nD01006000040000920200119R\n"));
        assertThat(preview.fines().get(0).daysOverdue()).isZero();
        assertThat(preview.fines().get(0).fineCents()).isZero();
        assertThat(preview.summary().overdueRecords()).isZero();
    }

    @Test
    void parsesValidFinesData() {
        var parsed = FineBatchParser.parseFinesData("F0101100010000160010005020200315\n");
        assertThat(parsed).hasSize(1);
        assertThat(parsed.get(0).loanId()).isEqualTo(1011);
        assertThat(parsed.get(0).memberId()).isEqualTo(10);
        assertThat(parsed.get(0).bookId()).isEqualTo(16);
        assertThat(parsed.get(0).daysOverdue()).isEqualTo(1);
        assertThat(parsed.get(0).fineCents()).isEqualTo(50);
        assertThat(parsed.get(0).asOfDate()).isEqualTo(LocalDate.of(2020, 3, 15));
    }

    @Test
    void rejectsInvalidFinesData() {
        assertThatThrownBy(() -> FineBatchParser.parseFinesData("F010110001000016001000502020031\n"))
                .isInstanceOf(DomainException.class);
        assertThatThrownBy(() -> FineBatchParser.parseFinesData("X0101100010000160010005020200315\n"))
                .isInstanceOf(DomainException.class);
        assertThatThrownBy(() -> FineBatchParser.parseFinesData("F0101100010000160010200120200315\n"))
                .isInstanceOf(DomainException.class);
        assertThatThrownBy(() -> FineBatchParser.parseFinesData(""))
                .isInstanceOf(DomainException.class);
    }

    @Test
    void renderLoansDatRoundTrips() {
        LocalDate asOf = LocalDate.of(2030, 1, 1);
        var records = java.util.List.of(new FineBatchParser.LoanRecord(2020, 20, 30, LocalDate.of(2029, 12, 27), "A"));
        String rendered = FineBatchParser.renderLoansDat(asOf, records);
        var parsed = FineBatchParser.parseLoansData(rendered);
        assertThat(parsed.asOf()).isEqualTo(asOf);
        assertThat(parsed.records()).containsExactlyElementsOf(records);
    }
}
