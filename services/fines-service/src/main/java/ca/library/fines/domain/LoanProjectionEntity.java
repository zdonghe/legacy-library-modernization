package ca.library.fines.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.time.Instant;
import java.time.LocalDate;

@Entity
@Table(name = "loan_projection")
public class LoanProjectionEntity {
    @Id
    @Column(name = "loan_id")
    private Integer loanId;

    @Column(name = "member_id", nullable = false)
    private Integer memberId;

    @Column(name = "book_id", nullable = false)
    private Integer bookId;

    @Column(name = "book_title", nullable = false, length = 200)
    private String bookTitle;

    @Column(name = "checked_out_at", nullable = false)
    private LocalDate checkedOutAt;

    @Column(name = "due_at", nullable = false)
    private LocalDate dueAt;

    @Column(name = "returned_at")
    private LocalDate returnedAt;

    @Column(name = "renewal_count", nullable = false)
    private Integer renewalCount;

    @Column(nullable = false, length = 16)
    private String status;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    protected LoanProjectionEntity() {
    }

    public LoanProjectionEntity(Integer loanId, Integer memberId, Integer bookId, String bookTitle,
                                LocalDate checkedOutAt, LocalDate dueAt, LocalDate returnedAt,
                                Integer renewalCount, String status, Instant updatedAt) {
        this.loanId = loanId;
        this.memberId = memberId;
        this.bookId = bookId;
        this.bookTitle = bookTitle;
        this.checkedOutAt = checkedOutAt;
        this.dueAt = dueAt;
        this.returnedAt = returnedAt;
        this.renewalCount = renewalCount;
        this.status = status;
        this.updatedAt = updatedAt;
    }

    public Integer getLoanId() { return loanId; }
    public Integer getMemberId() { return memberId; }
    public Integer getBookId() { return bookId; }
    public String getBookTitle() { return bookTitle; }
    public LocalDate getCheckedOutAt() { return checkedOutAt; }
    public LocalDate getDueAt() { return dueAt; }
    public LocalDate getReturnedAt() { return returnedAt; }
    public Integer getRenewalCount() { return renewalCount; }
    public String getStatus() { return status; }
    public Instant getUpdatedAt() { return updatedAt; }

    public void setMemberId(Integer memberId) { this.memberId = memberId; }
    public void setBookId(Integer bookId) { this.bookId = bookId; }
    public void setBookTitle(String bookTitle) { this.bookTitle = bookTitle; }
    public void setCheckedOutAt(LocalDate checkedOutAt) { this.checkedOutAt = checkedOutAt; }
    public void setDueAt(LocalDate dueAt) { this.dueAt = dueAt; }
    public void setReturnedAt(LocalDate returnedAt) { this.returnedAt = returnedAt; }
    public void setRenewalCount(Integer renewalCount) { this.renewalCount = renewalCount; }
    public void setStatus(String status) { this.status = status; }
    public void setUpdatedAt(Instant updatedAt) { this.updatedAt = updatedAt; }
}
