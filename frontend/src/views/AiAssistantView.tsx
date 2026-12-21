import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { ApiError, api, errorMessage } from '../api';
import { formatDateTime } from '../format';
import type { AiCapability, AiHealth, Artifact, EvalReport } from '../types';

interface AiAssistantViewProps {
  token: string;
}

const CAPABILITIES: Array<{ value: AiCapability; label: string; hint: string }> = [
  { value: 'assessment', label: 'Assessment draft (6R)', hint: 'Recommendation, rationale, risks, dependencies and migration notes with source citations.' },
  { value: 'openapi', label: 'OpenAPI draft', hint: 'Draft OpenAPI 3.1 spec from legacy endpoints/forms, schema-validated and compared to target contract.' },
  { value: 'java-scaffold', label: 'Java service scaffold', hint: 'Controller/service/DTO/tests drafted into an isolated temp directory, compiled and tested.' },
  { value: 'cobol-fines', label: 'COBOL-to-Java fines parity', hint: 'Explains COBOL rules and drafts Java fines implementation/tests verified against golden outputs.' },
];

const COMPONENTS = ['catalog', 'circulation', 'fines', 'cobol-fines', 'notifications'];

function DraftSummary({ artifact }: { artifact: Artifact }) {
  const draft = artifact.draft || {};
  const recommendation = draft.recommendation;
  const rationale = draft.rationale;
  const risks = Array.isArray(draft.risks) ? draft.risks : null;
  const dependencies = Array.isArray(draft.dependencies) ? draft.dependencies : null;
  const migrationNotes = Array.isArray(draft.migrationNotes) ? draft.migrationNotes : null;
  const explanation = draft.explanation;
  const files = Array.isArray(draft.files) ? (draft.files as Array<Record<string, unknown>>) : null;
  const summary = draft.summary;
  return (
    <div className="draft-summary">
      {typeof recommendation === 'string' && (
        <p>
          <strong>Recommendation:</strong> <span className="badge badge-info">{recommendation}</span>
        </p>
      )}
      {typeof rationale === 'string' && (
        <p>
          <strong>Rationale:</strong> {rationale}
        </p>
      )}
      {typeof explanation === 'string' && (
        <p>
          <strong>Explanation:</strong> {explanation}
        </p>
      )}
      {typeof summary === 'string' && (
        <p>
          <strong>Summary:</strong> {summary}
        </p>
      )}
      {risks && risks.length > 0 && (
        <div>
          <strong>Risks</strong>
          <ul>
            {risks.map((risk, index) => (
              <li key={index}>{typeof risk === 'string' ? risk : JSON.stringify(risk)}</li>
            ))}
          </ul>
        </div>
      )}
      {dependencies && dependencies.length > 0 && (
        <div>
          <strong>Dependencies</strong>
          <ul>
            {dependencies.map((dep, index) => (
              <li key={index}>{typeof dep === 'string' ? dep : JSON.stringify(dep)}</li>
            ))}
          </ul>
        </div>
      )}
      {migrationNotes && migrationNotes.length > 0 && (
        <div>
          <strong>Migration notes</strong>
          <ul>
            {migrationNotes.map((note, index) => (
              <li key={index}>{typeof note === 'string' ? note : JSON.stringify(note)}</li>
            ))}
          </ul>
        </div>
      )}
      {files && files.length > 0 && (
        <div>
          <strong>Generated files ({files.length})</strong>
          <ul>
            {files.map((file, index) => (
              <li key={index}>
                <code>{String(file.path ?? `file-${index}`)}</code>
              </li>
            ))}
          </ul>
        </div>
      )}
      <details>
        <summary>View full draft JSON</summary>
        <pre>{JSON.stringify(draft, null, 2)}</pre>
      </details>
    </div>
  );
}

export function AiAssistantView({ token }: AiAssistantViewProps) {
  const [capability, setCapability] = useState<AiCapability>('assessment');
  const [component, setComponent] = useState('catalog');
  const [instructions, setInstructions] = useState('');
  const [artifact, setArtifact] = useState<Artifact | null>(null);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [health, setHealth] = useState<AiHealth | null>(null);
  const [aiOnline, setAiOnline] = useState<boolean | null>(null);
  const [evalReport, setEvalReport] = useState<EvalReport | null>(null);
  const [evalNote, setEvalNote] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [reviewerNote, setReviewerNote] = useState('');
  const [decisionBusy, setDecisionBusy] = useState(false);

  const refreshArtifacts = useCallback(async () => {
    try {
      const result = await api.listArtifacts(token, 0, 20);
      setArtifacts(result.items);
    } catch {
      // Artifact listing failure is shown via the main health/error banner.
    }
  }, [token]);

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([api.aiHealth(token), api.listArtifacts(token, 0, 20), api.getLatestEval(token)]).then(
      ([healthResult, artifactsResult, evalResult]) => {
        if (cancelled) {
          return;
        }
        if (healthResult.status === 'fulfilled') {
          setHealth(healthResult.value);
          setAiOnline(true);
        } else {
          setAiOnline(false);
          if (!(healthResult.reason instanceof ApiError) || healthResult.reason.status >= 500) {
            setEvalNote('AI service is not reachable yet. Start ai-modernization-service on port 8085.');
          }
        }
        if (artifactsResult.status === 'fulfilled') {
          setArtifacts(artifactsResult.value.items);
        }
        if (evalResult.status === 'fulfilled') {
          setEvalReport(evalResult.value);
          setEvalNote(null);
        } else {
          setEvalNote('No evaluation report has been published yet.');
        }
      },
    );
    return () => {
      cancelled = true;
    };
  }, [token]);

  async function handleGenerate(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setStatus(null);
    setReviewerNote('');
    try {
      const result = await api.generateArtifact(token, capability, component, instructions);
      setArtifact(result);
      setStatus(`Draft generated by ${result.provider} (${result.model}). Human review is required before acceptance.`);
      await refreshArtifacts();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleSelectArtifact(id: string) {
    setError(null);
    setStatus(null);
    setReviewerNote('');
    try {
      const result = await api.getArtifact(token, id);
      setArtifact(result);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function handleDecision(decision: 'APPROVED' | 'REJECTED') {
    if (!artifact) {
      return;
    }
    if (!reviewerNote.trim()) {
      setError('A reviewer note is required before approving or rejecting a draft.');
      return;
    }
    setDecisionBusy(true);
    setError(null);
    setStatus(null);
    try {
      const updated = await api.decideArtifact(token, artifact.id, decision, reviewerNote.trim());
      setArtifact(updated);
      setReviewerNote('');
      setStatus(`Artifact ${decision === 'APPROVED' ? 'approved' : 'rejected'} by human reviewer. No auto-merge occurred.`);
      await refreshArtifacts();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDecisionBusy(false);
    }
  }

  const selectedCapability = CAPABILITIES.find((entry) => entry.value === capability);

  return (
    <section aria-labelledby="ai-heading" className="view">
      <div className="view-header">
        <div>
          <p className="eyebrow">Python FastAPI · RAG over legacy Java, COBOL, SQL, ADRs and OpenAPI</p>
          <h2 id="ai-heading">AI modernization assistant</h2>
          <p className="view-lede">
            Generate cited modernization drafts. Every artifact starts as a DRAFT and requires a human approve or reject
            decision with a reviewer note. Generated code is never written into the repository or merged automatically.
          </p>
        </div>
        {health && (
          <div className="provider-pill" aria-label="AI provider status">
            <span className="badge badge-success">AI online</span>
            <span className="small">
              {health.provider} · {health.model} · {health.indexedChunks} indexed chunks
            </span>
          </div>
        )}
      </div>

      {aiOnline === false && (
        <p className="alert alert-warning" role="status">
          AI service is not reachable. Start <code>ai-modernization-service</code> on port 8085 (local Ollama Granite
          fallback) to generate drafts.
        </p>
      )}
      {status && (
        <p className="alert alert-success" role="status">
          {status}
        </p>
      )}
      {error && (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      )}

      <div className="ai-layout">
        <div className="ai-main">
          <form className="card form-stack" onSubmit={handleGenerate} aria-labelledby="generate-heading">
            <h3 id="generate-heading">Generate a cited draft</h3>
            <div className="field-row">
              <div className="field">
                <label htmlFor="ai-capability">Capability</label>
                <select
                  id="ai-capability"
                  value={capability}
                  onChange={(event) => {
                    const next = event.target.value as AiCapability;
                    setCapability(next);
                    if (next === 'cobol-fines') {
                      setComponent('cobol-fines');
                    }
                  }}
                >
                  {CAPABILITIES.map((entry) => (
                    <option key={entry.value} value={entry.value}>
                      {entry.label}
                    </option>
                  ))}
                </select>
                <span className="hint">{selectedCapability?.hint}</span>
              </div>
              <div className="field">
                <label htmlFor="ai-component">Legacy component</label>
                <select id="ai-component" value={component} onChange={(event) => setComponent(event.target.value)}>
                  {COMPONENTS.map((entry) => (
                    <option key={entry} value={entry}>
                      {entry}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="field">
              <label htmlFor="ai-instructions">Additional instructions (optional)</label>
              <textarea
                id="ai-instructions"
                rows={2}
                placeholder="e.g. Emphasize rollback and reconciliation risks"
                value={instructions}
                onChange={(event) => setInstructions(event.target.value)}
              />
            </div>
            <div>
              <button type="submit" className="button button-primary" disabled={loading}>
                {loading ? 'Generating and validating…' : 'Generate draft'}
              </button>
            </div>
          </form>

          {artifact && (
            <article className="card artifact-card" aria-labelledby="artifact-title">
              <div className="artifact-head">
                <div>
                  <p className="eyebrow">
                    {artifact.capability} · component {artifact.component}
                  </p>
                  <h3 id="artifact-title">{artifact.title}</h3>
                  <p className="muted small">
                    {artifact.provider} · {artifact.model} · {formatDateTime(artifact.createdAt)}
                  </p>
                </div>
                <span
                  className={
                    artifact.status === 'APPROVED'
                      ? 'badge badge-success'
                      : artifact.status === 'REJECTED'
                        ? 'badge badge-danger'
                        : 'badge badge-warning'
                  }
                >
                  {artifact.status}
                </span>
              </div>

              <div className="validation-row" aria-label="Validation result">
                <span className={artifact.validation.valid ? 'badge badge-success' : 'badge badge-danger'}>
                  Validation {artifact.validation.valid ? 'passed' : 'flagged issues'}
                </span>
                <span className="muted small">Artifact id {artifact.id}</span>
              </div>
              {artifact.validation.checks.length > 0 && (
                <ul className="check-list" aria-label="Validation checks">
                  {artifact.validation.checks.map((check, index) => (
                    <li key={index}>{check}</li>
                  ))}
                </ul>
              )}

              <DraftSummary artifact={artifact} />

              <div className="citation-block">
                <h4>Source citations ({artifact.citations.length})</h4>
                {artifact.citations.length === 0 ? (
                  <p className="muted small">No citations returned.</p>
                ) : (
                  <ul className="citation-list">
                    {artifact.citations.map((citation, index) => (
                      <li key={`${citation.path}-${citation.startLine}-${index}`}>
                        <code>
                          {citation.path}:{citation.startLine}-{citation.endLine}
                        </code>{' '}
                        <span className="muted small">({citation.component})</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {artifact.status === 'DRAFT' ? (
                <div className="review-box form-stack">
                  <h4>Human review</h4>
                  <div className="field">
                    <label htmlFor="reviewer-note">Reviewer note (required to approve or reject)</label>
                    <textarea
                      id="reviewer-note"
                      rows={3}
                      value={reviewerNote}
                      placeholder="Explain what you verified, changed or rejected."
                      onChange={(event) => setReviewerNote(event.target.value)}
                    />
                  </div>
                  <div className="button-row">
                    <button
                      type="button"
                      className="button button-primary"
                      disabled={decisionBusy || reviewerNote.trim() === ''}
                      onClick={() => void handleDecision('APPROVED')}
                    >
                      Approve draft
                    </button>
                    <button
                      type="button"
                      className="button button-danger"
                      disabled={decisionBusy || reviewerNote.trim() === ''}
                      onClick={() => void handleDecision('REJECTED')}
                    >
                      Reject draft
                    </button>
                  </div>
                  <p className="hint">
                    Approving records your reviewer identity and note in the audit trail. It does not modify repository
                    files or deploy anything.
                  </p>
                </div>
              ) : (
                <div className="review-history">
                  <h4>Decision history</h4>
                  <ul>
                    {artifact.decisions.map((decision, index) => (
                      <li key={index}>
                        <span className={decision.decision === 'APPROVED' ? 'badge badge-success' : 'badge badge-danger'}>
                          {decision.decision}
                        </span>{' '}
                        by <strong>{decision.reviewer}</strong> at {formatDateTime(decision.decidedAt)}: {decision.reviewerNote}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </article>
          )}
        </div>

        <aside className="ai-side" aria-label="Artifacts and evaluation">
          <div className="card">
            <h3>Recent artifacts</h3>
            {artifacts.length === 0 ? (
              <p className="empty-state">No drafts stored yet.</p>
            ) : (
              <ul className="artifact-list">
                {artifacts.map((entry) => (
                  <li key={entry.id}>
                    <button
                      type="button"
                      className={artifact?.id === entry.id ? 'artifact-button artifact-button-active' : 'artifact-button'}
                      onClick={() => void handleSelectArtifact(entry.id)}
                    >
                      <span className="artifact-button-title">{entry.title}</span>
                      <span className="small muted">
                        {entry.capability} · {entry.status}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="card">
            <h3>Latest evaluation</h3>
            {evalNote && <p className="muted small">{evalNote}</p>}
            {evalReport && (
              <>
                <p className="small">
                  Provider <strong>{evalReport.provider}</strong> · model <strong>{evalReport.model}</strong> ·{' '}
                  {evalReport.tasks} tasks · {formatDateTime(evalReport.runAt)}
                </p>
                <pre className="eval-metrics">{JSON.stringify(evalReport.metrics, null, 2)}</pre>
              </>
            )}
          </div>
        </aside>
      </div>
    </section>
  );
}
