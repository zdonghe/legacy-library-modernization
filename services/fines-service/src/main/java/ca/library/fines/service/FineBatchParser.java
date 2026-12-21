package ca.library.fines.service;

import ca.library.fines.api.FinesDtos.BatchPreviewResponse;
import ca.library.fines.api.FinesDtos.BatchSummary;
import ca.library.fines.api.FinesDtos.FineResponse;
import ca.library.fines.web.DomainException;

import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.List;

/**
 * Parses and renders the COBOL fixed-width loans.dat/fines.dat layouts.
 * See legacy/cobol-fines/README.md for byte offsets.
 */
public final class FineBatchParser {
    public static final int LOAN_HEADER_LEN = 9;
    public static final int LOAN_DETAIL_LEN = 25;
    public static final int FINE_RECORD_LEN = 32;
    private static final DateTimeFormatter BASIC_DATE = DateTimeFormatter.BASIC_ISO_DATE;

    private FineBatchParser() {
    }

    public record LoanRecord(int loanId, int memberId, int bookId, LocalDate dueDate, String status) {
    }

    public record ParsedLoans(LocalDate asOf, List<LoanRecord> records) {
    }

    public record ParsedFine(int loanId, int memberId, int bookId, int daysOverdue, int fineCents, LocalDate asOfDate) {
    }

    public static ParsedLoans parseLoansData(String loansData) {
        if (loansData == null || loansData.isBlank()) {
            throw validation("loansData must not be empty");
        }
        String trimmed = loansData.replaceAll("(\\r?\\n)+$", "");
        String[] lines = trimmed.split("\\r?\\n", -1);
        String header = lines[0];
        if (header.length() != LOAN_HEADER_LEN || header.charAt(0) != 'H' || !header.substring(1).chars().allMatch(Character::isDigit)) {
            throw validation("First loans.dat line must be H<YYYYMMDD>");
        }
        LocalDate asOf = parseCompactDate(header.substring(1), "loans.dat header");
        List<LoanRecord> records = new ArrayList<>();
        for (int i = 1; i < lines.length; i++) {
            String line = lines[i];
            if (line.length() != LOAN_DETAIL_LEN || line.charAt(0) != 'D' || !line.substring(1, 24).chars().allMatch(Character::isDigit)) {
                throw validation("Invalid loan detail record at line " + (i + 1));
            }
            try {
                records.add(new LoanRecord(
                        Integer.parseInt(line.substring(1, 6)),
                        Integer.parseInt(line.substring(6, 11)),
                        Integer.parseInt(line.substring(11, 16)),
                        parseCompactDate(line.substring(16, 24), "due date"),
                        line.substring(24, 25)));
            } catch (NumberFormatException e) {
                throw validation("Invalid numeric loan detail record at line " + (i + 1));
            }
        }
        return new ParsedLoans(asOf, records);
    }

    public static List<ParsedFine> parseFinesData(String finesData) {
        if (finesData == null || finesData.isBlank()) {
            throw validation("finesData must contain at least one fixed-width record");
        }
        String trimmed = finesData.replaceAll("(\\r?\\n)+$", "");
        String[] lines = trimmed.split("\\r?\\n", -1);
        List<ParsedFine> result = new ArrayList<>();
        for (int i = 0; i < lines.length; i++) {
            String line = lines[i];
            if (line.length() != FINE_RECORD_LEN || line.charAt(0) != 'F' || !line.substring(1).chars().allMatch(Character::isDigit)) {
                throw validation("Invalid fine record at line " + (i + 1) + " (expected 32 chars starting with F)");
            }
            int days = Integer.parseInt(line.substring(16, 19));
            int cents = Integer.parseInt(line.substring(19, 24));
            if (days < 0 || cents < 0 || cents > FineRules.CAP_CENTS) {
                throw validation("Invalid fine values at line " + (i + 1));
            }
            LocalDate asOf = parseCompactDate(line.substring(24, 32), "fine as-of date");
            result.add(new ParsedFine(
                    Integer.parseInt(line.substring(1, 6)),
                    Integer.parseInt(line.substring(6, 11)),
                    Integer.parseInt(line.substring(11, 16)),
                    days, cents, asOf));
        }
        return result;
    }

    public static BatchPreviewResponse preview(ParsedLoans parsed) {
        List<FineResponse> fines = new ArrayList<>();
        int overdueRecords = 0;
        int totalCents = 0;
        String asOfText = parsed.asOf().toString();
        for (LoanRecord record : parsed.records()) {
            int days = FineRules.daysOverdue(record.dueDate(), parsed.asOf(), record.status());
            int cents = FineRules.fineCents(record.dueDate(), parsed.asOf(), record.status());
            fines.add(new FineResponse(record.loanId(), record.memberId(), record.bookId(), days, cents, asOfText));
            if (days > 0) {
                overdueRecords++;
                totalCents += cents;
            }
        }
        return new BatchPreviewResponse(asOfText, fines, new BatchSummary(parsed.records().size(), overdueRecords, totalCents));
    }

    public static String renderLoansDat(LocalDate asOf, List<LoanRecord> records) {
        StringBuilder sb = new StringBuilder();
        sb.append('H').append(asOf.format(BASIC_DATE)).append('\n');
        for (LoanRecord r : records) {
            sb.append('D')
                    .append(String.format("%05d", r.loanId()))
                    .append(String.format("%05d", r.memberId()))
                    .append(String.format("%05d", r.bookId()))
                    .append(r.dueDate().format(BASIC_DATE))
                    .append(r.status())
                    .append('\n');
        }
        return sb.toString();
    }

    private static LocalDate parseCompactDate(String raw, String field) {
        try {
            return LocalDate.parse(raw, BASIC_DATE);
        } catch (DateTimeParseException e) {
            throw validation("Invalid " + field + " date: " + raw);
        }
    }

    private static DomainException validation(String message) {
        return new DomainException(400, "VALIDATION_ERROR", message);
    }
}
