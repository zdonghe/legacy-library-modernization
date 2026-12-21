package ca.library.fines.domain;

import org.springframework.data.jpa.repository.JpaRepository;

import java.time.LocalDate;
import java.util.List;

public interface LoanProjectionRepository extends JpaRepository<LoanProjectionEntity, Integer> {
    List<LoanProjectionEntity> findByStatusAndDueAtBeforeOrderByDueAtAscLoanIdAsc(String status, LocalDate asOf);
}
