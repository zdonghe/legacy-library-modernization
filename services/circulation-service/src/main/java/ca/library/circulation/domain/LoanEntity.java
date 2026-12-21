package ca.library.circulation.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.SequenceGenerator;
import jakarta.persistence.Table;

import java.time.LocalDate;

@Entity
@Table(name = "loans")
public class LoanEntity {
    @Id
    @GeneratedValue(strategy = GenerationType.SEQUENCE, generator = "loan_seq")
    @SequenceGenerator(name = "loan_seq", sequenceName = "loan_id_seq", allocationSize = 1)
    @Column(name = "loan_id")
    private Integer id;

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

    protected LoanEntity() {
    }

    public LoanEntity(Integer memberId, Integer bookId, String bookTitle, LocalDate checkedOutAt,
                      LocalDate dueAt, LocalDate returnedAt, Integer renewalCount, String status) {
        this.memberId = memberId;
        this.bookId = bookId;
        this.bookTitle = bookTitle;
        this.checkedOutAt = checkedOutAt;
        this.dueAt = dueAt;
        this.returnedAt = returnedAt;
        this.renewalCount = renewalCount;
        this.status = status;
    }

    public Integer getId() { return id; }
    public Integer getMemberId() { return memberId; }
    public Integer getBookId() { return bookId; }
    public String getBookTitle() { return bookTitle; }
    public LocalDate getCheckedOutAt() { return checkedOutAt; }
    public LocalDate getDueAt() { return dueAt; }
    public LocalDate getReturnedAt() { return returnedAt; }
    public Integer getRenewalCount() { return renewalCount; }
    public String getStatus() { return status; }

    public void setDueAt(LocalDate dueAt) { this.dueAt = dueAt; }
    public void setReturnedAt(LocalDate returnedAt) { this.returnedAt = returnedAt; }
    public void setRenewalCount(Integer renewalCount) { this.renewalCount = renewalCount; }
    public void setStatus(String status) { this.status = status; }
}
