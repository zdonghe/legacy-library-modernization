package ca.library.circulation.web;

import ca.library.circulation.api.CirculationDtos.CheckoutRequest;
import ca.library.circulation.api.CirculationDtos.LoanActionRequest;
import ca.library.circulation.api.CirculationDtos.LoanResponse;
import ca.library.circulation.api.CirculationDtos.MemberResponse;
import ca.library.circulation.api.CirculationDtos.OverdueResponse;
import ca.library.circulation.api.CirculationDtos.PagedLoansResponse;
import ca.library.circulation.service.CirculationService;
import ca.library.circulation.service.IdempotencyService;
import ca.library.circulation.service.IdempotencyService.IdempotentResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDate;

@RestController
@RequestMapping("/api/v1/circulation")
@Validated
public class CirculationController {
    private final CirculationService circulationService;
    private final IdempotencyService idempotencyService;

    public CirculationController(CirculationService circulationService, IdempotencyService idempotencyService) {
        this.circulationService = circulationService;
        this.idempotencyService = idempotencyService;
    }

    @GetMapping("/members/{memberId}")
    public MemberResponse getMember(@PathVariable Integer memberId) {
        return circulationService.getMember(memberId);
    }

    @GetMapping("/members/{memberId}/loans")
    public PagedLoansResponse getMemberLoans(
            @PathVariable Integer memberId,
            @RequestParam(defaultValue = "0") @Min(0) int page,
            @RequestParam(defaultValue = "10") @Min(1) @Max(50) int size) {
        return circulationService.getMemberLoans(memberId, page, size);
    }

    @GetMapping("/loans/overdue")
    public OverdueResponse getOverdue(
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate asOf) {
        return circulationService.getOverdue(asOf);
    }

    @GetMapping("/loans/{loanId}")
    public LoanResponse getLoan(@PathVariable Integer loanId) {
        return circulationService.getLoan(loanId);
    }

    @GetMapping("/me/loans")
    public PagedLoansResponse getMyLoans(
            Authentication authentication,
            @RequestParam(defaultValue = "0") @Min(0) int page,
            @RequestParam(defaultValue = "10") @Min(1) @Max(50) int size) {
        int memberId = MemberIdentity.requireMemberId(authentication);
        return circulationService.getMemberLoans(memberId, page, size);
    }

    @PostMapping("/loans/checkout")
    public ResponseEntity<LoanResponse> checkout(@Valid @RequestBody CheckoutRequest request,
                                                 @RequestHeader("Idempotency-Key") String idempotencyKey) {
        IdempotentResponse<LoanResponse> result = idempotencyService.execute(
                idempotencyKey, "LOAN_CHECKOUT", request, LoanResponse.class, 201,
                () -> circulationService.checkout(request));
        return ResponseEntity.status(result.status()).body(result.body());
    }

    @PostMapping("/loans/{loanId}/return")
    public ResponseEntity<LoanResponse> returnLoan(@PathVariable Integer loanId,
                                                   @RequestBody(required = false) LoanActionRequest request,
                                                   @RequestHeader("Idempotency-Key") String idempotencyKey) {
        LoanActionRequest payload = request == null ? new LoanActionRequest(null) : request;
        IdempotentResponse<LoanResponse> result = idempotencyService.execute(
                idempotencyKey, "LOAN_RETURN:" + loanId, payload, LoanResponse.class, 200,
                () -> circulationService.returnLoan(loanId, payload.asOf()));
        return ResponseEntity.status(result.status()).body(result.body());
    }

    @PostMapping("/loans/{loanId}/renew")
    public ResponseEntity<LoanResponse> renewLoan(@PathVariable Integer loanId,
                                                  @RequestBody(required = false) LoanActionRequest request,
                                                  @RequestHeader("Idempotency-Key") String idempotencyKey) {
        LoanActionRequest payload = request == null ? new LoanActionRequest(null) : request;
        IdempotentResponse<LoanResponse> result = idempotencyService.execute(
                idempotencyKey, "LOAN_RENEW:" + loanId, payload, LoanResponse.class, 200,
                () -> circulationService.renewLoan(loanId, payload.asOf()));
        return ResponseEntity.status(result.status()).body(result.body());
    }
}
