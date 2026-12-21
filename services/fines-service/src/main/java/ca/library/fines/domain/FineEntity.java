package ca.library.fines.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.time.Instant;
import java.time.LocalDate;

@Entity
@Table(name = "fines")
public class FineEntity {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "fine_id")
    private Integer fineId;

    @Column(name = "loan_id", nullable = false)
    private Integer loanId;

    @Column(name = "member_id", nullable = false)
    private Integer memberId;

    @Column(name = "book_id", nullable = false)
    private Integer bookId;

    @Column(name = "days_overdue", nullable = false)
    private Integer daysOverdue;

    @Column(name = "fine_cents", nullable = false)
    private Integer fineCents;

    @Column(name = "as_of_date", nullable = false)
    private LocalDate asOfDate;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt;

    protected FineEntity() {
    }

    public FineEntity(Integer loanId, Integer memberId, Integer bookId, Integer daysOverdue,
                      Integer fineCents, LocalDate asOfDate, Instant createdAt) {
        this.loanId = loanId;
        this.memberId = memberId;
        this.bookId = bookId;
        this.daysOverdue = daysOverdue;
        this.fineCents = fineCents;
        this.asOfDate = asOfDate;
        this.createdAt = createdAt;
    }

    public Integer getFineId() { return fineId; }
    public Integer getLoanId() { return loanId; }
    public Integer getMemberId() { return memberId; }
    public Integer getBookId() { return bookId; }
    public Integer getDaysOverdue() { return daysOverdue; }
    public Integer getFineCents() { return fineCents; }
    public LocalDate getAsOfDate() { return asOfDate; }
    public Instant getCreatedAt() { return createdAt; }
}
