package ca.library.gateway.parallel;

public record ParallelDiff(
        String id,
        String createdAt,
        String method,
        String path,
        String query,
        String correlationId,
        int modernStatus,
        int legacyStatus,
        boolean matched,
        String mismatch) {
}
