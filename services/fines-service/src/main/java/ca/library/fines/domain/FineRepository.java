package ca.library.fines.domain;

import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;

public interface FineRepository extends JpaRepository<FineEntity, Integer> {
    Optional<FineEntity> findByLoanIdAndAsOfDate(Integer loanId, LocalDate asOfDate);

    Page<FineEntity> findByMemberId(Integer memberId, Pageable pageable);

    List<FineEntity> findByAsOfDateOrderByLoanIdAsc(LocalDate asOfDate);
}
