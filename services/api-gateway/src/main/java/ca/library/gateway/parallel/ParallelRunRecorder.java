package ca.library.gateway.parallel;

import ca.library.gateway.config.LibraryGatewayProperties;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.atomic.LongAdder;

@Component
public class ParallelRunRecorder {
    private final ConcurrentLinkedQueue<ParallelDiff> diffs = new ConcurrentLinkedQueue<>();
    private final LongAdder comparisons = new LongAdder();
    private final LongAdder mismatches = new LongAdder();
    private final int maxRecords;

    public ParallelRunRecorder(LibraryGatewayProperties properties) {
        this.maxRecords = Math.max(1, properties.getParallel().getMaxRecords());
    }

    public void record(ParallelDiff diff) {
        comparisons.increment();
        if (!diff.matched()) {
            mismatches.increment();
        }
        diffs.add(diff);
        while (diffs.size() > maxRecords) {
            diffs.poll();
        }
    }

    public ParallelRunSummary snapshot() {
        return new ParallelRunSummary(comparisons.sum(), mismatches.sum(), diffs.size(), new ArrayList<>(diffs));
    }

    public void clear() {
        diffs.clear();
        comparisons.reset();
        mismatches.reset();
    }
}
