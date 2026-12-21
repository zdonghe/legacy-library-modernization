package ca.library.gateway.parallel;

import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/gateway/parallel-run")
public class ParallelRunController {
    private final ParallelRunRecorder recorder;

    public ParallelRunController(ParallelRunRecorder recorder) {
        this.recorder = recorder;
    }

    @GetMapping("/diffs")
    public ParallelRunSummary diffs() {
        return recorder.snapshot();
    }

    @DeleteMapping("/diffs")
    public ParallelRunSummary clear() {
        recorder.clear();
        return recorder.snapshot();
    }
}
