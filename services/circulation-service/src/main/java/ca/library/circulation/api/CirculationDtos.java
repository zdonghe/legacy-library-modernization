package ca.library.circulation.api;

import ca.library.circulation.domain.LoanEntity;
import ca.library.circulation.domain.MemberEntity;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;

import java.time.LocalDate;
import java.util.List;

public final class CirculationDtos {
    private CirculationDtos() {
    }

    public record CheckoutRequest(
            @NotNull @Positive(message = "memberId must be positive") Integer memberId,
            @NotNull @Positive(message = "bookId must be positive") Integer bookId,
            LocalDate asOf) {
    }

    public record LoanActionRequest(LocalDate asOf) {
    }

    public record MemberResponse(
            Integer id,
            String name,
            String email,
            String status,
            long activeLoanCount,
            int activeLoanLimit,
            boolean canBorrow) {

        public static MemberResponse from(MemberEntity member, long activeLoanCount) {
            return new MemberResponse(member.getId(), member.getFullName(), member.getEmail(), member.getStatus(),
                    activeLoanCount, 5, activeLoanCount < 5);
        }
    }

    public record LoanResponse(
            Integer id,
            Integer memberId,
            Integer bookId,
            String bookTitle,
            String checkedOutAt,
            String dueAt,
            String returnedAt,
            Integer renewalCount,
            String status) {

        public static LoanResponse from(LoanEntity loan) {
            return new LoanResponse(
                    loan.getId(),
                    loan.getMemberId(),
                    loan.getBookId(),
                    loan.getBookTitle(),
                    loan.getCheckedOutAt().toString(),
                    loan.getDueAt().toString(),
                    loan.getReturnedAt() == null ? null : loan.getReturnedAt().toString(),
                    loan.getRenewalCount(),
                    loan.getStatus());
        }
    }

    public record PagedLoansResponse(
            List<LoanResponse> items,
            int page,
            int size,
            long totalItems,
            int totalPages) {
    }

    public record OverdueItem(
            Integer loanId,
            Integer memberId,
            Integer bookId,
            String dueAt,
            int daysOverdue,
            int fineCents) {
    }

    public record OverdueResponse(String asOf, List<OverdueItem> items) {
    }
}
