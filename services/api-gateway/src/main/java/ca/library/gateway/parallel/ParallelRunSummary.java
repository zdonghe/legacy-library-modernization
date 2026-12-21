package ca.library.gateway.parallel;

import java.util.List;

public record ParallelRunSummary(
        long totalComparisons,
        long mismatchCount,
        int retainedDiffs,
        List<ParallelDiff> diffs) {
}
