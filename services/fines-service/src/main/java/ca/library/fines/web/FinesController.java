package ca.library.fines.web;

import ca.library.fines.api.FinesDtos.BatchPreviewRequest;
import ca.library.fines.api.FinesDtos.BatchPreviewResponse;
import ca.library.fines.api.FinesDtos.CalculateFinesRequest;
import ca.library.fines.api.FinesDtos.CalculateFinesResponse;
import ca.library.fines.api.FinesDtos.ImportFinesRequest;
import ca.library.fines.api.FinesDtos.ImportFinesResponse;
import ca.library.fines.api.FinesDtos.PagedFinesResponse;
import ca.library.fines.api.FinesDtos.ReconciliationResponse;
import ca.library.fines.service.FinesService;
import ca.library.fines.service.IdempotencyService;
import ca.library.fines.service.IdempotencyService.IdempotentResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDate;

@RestController
@RequestMapping("/api/v1/fines")
@Validated
public class FinesController {
    private final FinesService finesService;
    private final IdempotencyService idempotencyService;

    public FinesController(FinesService finesService, IdempotencyService idempotencyService) {
        this.finesService = finesService;
        this.idempotencyService = idempotencyService;
    }

    @GetMapping
    public PagedFinesResponse listFines(
            @RequestParam(required = false) Integer memberId,
            @RequestParam(defaultValue = "0") @Min(0) int page,
            @RequestParam(defaultValue = "10") @Min(1) @Max(50) int size) {
        return finesService.listFines(memberId, page, size);
    }

    @GetMapping("/me")
    public PagedFinesResponse myFines(Authentication authentication,
                                      @RequestParam(defaultValue = "0") @Min(0) int page,
                                      @RequestParam(defaultValue = "10") @Min(1) @Max(50) int size) {
        int memberId = MemberIdentity.requireMemberId(authentication);
        return finesService.listFines(memberId, page, size);
    }

    @GetMapping("/reconciliation")
    public ReconciliationResponse reconciliation(
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate asOf) {
        return finesService.reconciliation(asOf);
    }

    @PostMapping("/batch-preview")
    public BatchPreviewResponse batchPreview(@Valid @RequestBody BatchPreviewRequest request) {
        return finesService.batchPreview(request.loansData());
    }

    @PostMapping("/calculate")
    public ResponseEntity<CalculateFinesResponse> calculate(
            @RequestBody(required = false) CalculateFinesRequest request,
            @RequestHeader("Idempotency-Key") String idempotencyKey) {
        CalculateFinesRequest payload = request == null ? new CalculateFinesRequest(null) : request;
        IdempotentResponse<CalculateFinesResponse> result = idempotencyService.execute(
                idempotencyKey, "FINES_CALCULATE", payload, CalculateFinesResponse.class, 200,
                () -> finesService.calculate(payload.asOf()));
        return ResponseEntity.status(result.status()).body(result.body());
    }

    @PostMapping("/import")
    public ResponseEntity<ImportFinesResponse> importFines(@Valid @RequestBody ImportFinesRequest request,
                                                           @RequestHeader("Idempotency-Key") String idempotencyKey) {
        IdempotentResponse<ImportFinesResponse> result = idempotencyService.execute(
                idempotencyKey, "FINES_IMPORT", request, ImportFinesResponse.class, 200,
                () -> finesService.importFines(request.finesData()));
        return ResponseEntity.status(result.status()).body(result.body());
    }
}
