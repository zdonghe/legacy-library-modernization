package ca.library.circulation.domain;

import jakarta.persistence.LockModeType;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;

public interface LoanRepository extends JpaRepository<LoanEntity, Integer> {
    long countByMemberIdAndStatus(Integer memberId, String status);

    boolean existsByMemberIdAndBookIdAndStatus(Integer memberId, Integer bookId, String status);

    Page<LoanEntity> findByMemberIdAndStatus(Integer memberId, String status, Pageable pageable);

    List<LoanEntity> findByStatusAndDueAtBeforeOrderByDueAtAscIdAsc(String status, LocalDate asOf);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select l from LoanEntity l where l.id = :id")
    Optional<LoanEntity> findByIdForUpdate(@Param("id") Integer id);
}
