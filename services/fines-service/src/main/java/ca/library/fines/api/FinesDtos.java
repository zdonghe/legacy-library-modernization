package ca.library.fines.api;

import ca.library.fines.domain.FineEntity;
import jakarta.validation.constraints.NotBlank;

import java.time.LocalDate;
import java.util.List;

public final class FinesDtos {
    private FinesDtos() {
    }

    public record ImportFinesRequest(@NotBlank(message = "finesData is required") String finesData) {
    }

    public record CalculateFinesRequest(LocalDate asOf) {
    }

    public record BatchPreviewRequest(@NotBlank(message = "loansData is required") String loansData) {
    }

    public record FineResponse(
            Integer loanId,
            Integer memberId,
            Integer bookId,
            Integer daysOverdue,
            Integer fineCents,
            String asOf) {

        public static FineResponse from(FineEntity entity) {
            return new FineResponse(entity.getLoanId(), entity.getMemberId(), entity.getBookId(),
                    entity.getDaysOverdue(), entity.getFineCents(), entity.getAsOfDate().toString());
        }
    }

    public record PagedFinesResponse(
            List<FineResponse> items,
            int page,
            int size,
            long totalItems,
            int totalPages) {
    }

    public record ImportFinesResponse(int imported, int skipped, List<FineResponse> items) {
    }

    public record BatchSummary(int totalRecords, int overdueRecords, int totalFineCents) {
    }

    public record BatchPreviewResponse(String asOf, List<FineResponse> fines, BatchSummary summary) {
    }

    public record CalculateFinesResponse(String asOf, List<FineResponse> items, int calculated, int persisted) {
    }

    public record Mismatch(FineResponse computed, FineResponse persisted) {
    }

    public record ReconciliationResponse(
            String asOf,
            int computedCount,
            int persistedCount,
            boolean matched,
            List<FineResponse> missing,
            List<FineResponse> extra,
            List<Mismatch> mismatched,
            int totalComputedCents,
            int totalPersistedCents) {
    }
}
