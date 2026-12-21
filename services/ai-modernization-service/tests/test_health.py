from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
DB_PATH = ROOT / "runtime" / "ai" / "pytest-ai.sqlite"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
if DB_PATH.exists():
    DB_PATH.unlink()

os.environ["AI_AUTH_DISABLED"] = "true"
os.environ["AI_PROVIDER"] = "extractive-baseline"
os.environ["AI_DB_URL"] = f"sqlite:///{DB_PATH.as_posix()}"
os.environ.setdefault("VECTOR_STORE", "faiss-local")

import app.main as ai_main  # noqa: E402
from app.generation import ALLOWED_RECOMMENDATIONS  # noqa: E402

ai_main._service = None
client = TestClient(ai_main.app)


def test_health_reports_provider_and_indexed_chunks():
    response = client.get("/api/v1/ai/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "UP"
    assert body["provider"] == "extractive-baseline"
    assert body["model"] == "deterministic-extractive-1"
    assert body["indexedChunks"] > 50


def test_retrieve_returns_file_and_line_citations():
    response = client.post("/api/v1/ai/retrieve", json={"query": "COBOL FINESCALC fine cap", "topK": 4, "component": "cobol-fines"})
    assert response.status_code == 200
    results = response.json()["results"]
    assert len(results) == 4
    assert any("FINESCALC.cob" in r["path"] for r in results)
    for r in results:
        assert r["startLine"] >= 1 and r["endLine"] >= r["startLine"]
        assert r["chunkId"] and r["component"]


def test_assessment_draft_citations_and_human_approval_workflow():
    generated = client.post("/api/v1/ai/generate/assessment", json={"component": "catalog", "instructions": "focus on rollback"})
    assert generated.status_code == 200
    artifact = generated.json()
    assert artifact["status"] == "DRAFT"
    assert artifact["provider"] == "extractive-baseline"
    assert artifact["validation"]["valid"] is True
    assert artifact["draft"]["recommendation"] in ALLOWED_RECOMMENDATIONS
    assert len(artifact["citations"]) >= 2
    assert any("LegacyApiServlet.java" in c["path"] or "legacy-rules.md" in c["path"] or "0002-service-decomposition.md" in c["path"] for c in artifact["citations"])
    assert artifact["decisions"] == []

    decided = client.post(f"/api/v1/ai/artifacts/{artifact['id']}/decision", json={"decision": "APPROVED", "reviewerNote": "Citations checked against source."})
    assert decided.status_code == 200
    body = decided.json()
    assert body["status"] == "APPROVED"
    assert body["decisions"][0]["decision"] == "APPROVED"
    assert body["decisions"][0]["reviewerNote"] == "Citations checked against source."
    assert body["decisions"][0]["reviewer"] == "ci-librarian"

    second = client.post(f"/api/v1/ai/artifacts/{artifact['id']}/decision", json={"decision": "REJECTED", "reviewerNote": "late"})
    assert second.status_code == 409
    assert second.json()["code"] == "ALREADY_DECIDED"

    fetched = client.get(f"/api/v1/ai/artifacts/{artifact['id']}")
    assert fetched.status_code == 200 and fetched.json()["status"] == "APPROVED"


def test_reject_flow_and_missing_artifact():
    generated = client.post("/api/v1/ai/generate/assessment", json={"component": "circulation"}).json()
    rejected = client.post(f"/api/v1/ai/artifacts/{generated['id']}/decision", json={"decision": "REJECTED", "reviewerNote": "Needs stronger rollback note."})
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    missing = client.get("/api/v1/ai/artifacts/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404
    assert missing.json()["code"] == "ARTIFACT_NOT_FOUND"
    listed = client.get("/api/v1/ai/artifacts", params={"status": "REJECTED"})
    assert listed.status_code == 200
    assert listed.json()["totalItems"] >= 1


def test_openapi_draft_is_valid_and_overlaps_committed_target():
    response = client.post("/api/v1/ai/generate/openapi", json={"component": "catalog"})
    assert response.status_code == 200
    artifact = response.json()
    assert artifact["validation"]["valid"] is True
    assert any("OpenAPI 3.1 schema valid" in c for c in artifact["validation"]["checks"])
    assert any("Target spec overlap: 2/2" in c for c in artifact["validation"]["checks"])
    assert artifact["draft"]["openapi"]["openapi"] == "3.1.0"


def test_java_scaffold_compiles_and_generated_tests_pass():
    response = client.post("/api/v1/ai/generate/java-scaffold", json={"component": "circulation"})
    assert response.status_code == 200
    artifact = response.json()
    assert artifact["validation"]["valid"] is True
    draft_validation = artifact["draft"]["validation"]
    assert draft_validation["compiled"] is True
    assert draft_validation["testsPassed"] is True
    assert draft_validation["testsRun"] == 2
    paths = [f["path"] for f in artifact["draft"]["files"]]
    assert any(p.endswith("Controller.java") for p in paths)
    assert any(p.endswith("Service.java") for p in paths)
    assert any(p.endswith("Dto.java") for p in paths)
    assert any(p.endswith("ServiceTest.java") for p in paths)


def test_cobol_fines_draft_matches_all_golden_fine_cases():
    response = client.post("/api/v1/ai/generate/cobol-fines", json={"component": "cobol-fines"})
    assert response.status_code == 200
    artifact = response.json()
    assert artifact["validation"]["valid"] is True
    draft_validation = artifact["draft"]["validation"]
    assert draft_validation["compiled"] is True
    assert draft_validation["testsPassed"] is True
    assert draft_validation["parityPassed"] is True
    assert draft_validation["parity"]["total"] == 28
    assert draft_validation["parity"]["passed"] == 28
    assert artifact["draft"]["perDayCents"] == 50 and artifact["draft"]["capCents"] == 2000
    assert any("FINESCALC.cob" in c["path"] or "loan-record.cpy" in c["path"] or "fine-record.cpy" in c["path"] or "legacy-rules.md" in c["path"] for c in artifact["citations"])


def test_auth_required_when_not_disabled(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AI_AUTH_DISABLED", "false")
    response = client.get("/api/v1/ai/artifacts")
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"
    monkeypatch.setenv("AI_AUTH_DISABLED", "true")


def test_validation_error_shape_and_metrics_endpoint(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    eval_results = tmp_path / "eval-results.json"
    eval_results.write_text(
        json.dumps({"metrics": {"generatedTestPassRate": 1.0, "schemaValidityRate": 1.0}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("AI_EVAL_RESULTS_PATH", str(eval_results))
    bad = client.post("/api/v1/ai/generate/assessment", json={"component": ""})
    assert bad.status_code == 400
    assert bad.json()["code"] == "VALIDATION_ERROR"
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "ai_indexed_chunks" in metrics.text
    assert "ai_eval_test_pass_ratio" in metrics.text
