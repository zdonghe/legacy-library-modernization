"""AI modernization service: FastAPI + RAG (FAISS local fallback) + cited draft
generators + human review + latest evaluation endpoint + Prometheus metrics."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .auth import AuthError, require_librarian
from .generation import GenerationService, ProblemError
from .providers import ProviderError, ProviderInfo
from .rag import ROOT
from .tracing import configure_tracing

app = FastAPI(title="Library AI Modernization Service", version="1.0.0", description="Human-in-the-loop modernization assistant")
configure_tracing(app)
_service: GenerationService | None = None
_service_lock = threading.Lock()


def get_service() -> GenerationService:
    global _service
    with _service_lock:
        if _service is None:
            _service = GenerationService()
        return _service


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=1)
    topK: int = Field(default=5, ge=1, le=20)
    component: str | None = None


class GenerateRequest(BaseModel):
    component: str = Field(min_length=1)
    instructions: str | None = ""


class DecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    reviewerNote: str = Field(min_length=1, max_length=2000)


def problem_body(status: int, code: str, detail: str, instance: str = "") -> dict[str, Any]:
    titles = {400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 409: "Conflict", 503: "Service Unavailable"}
    return {
        "type": f"https://library.example/problems/{code.lower().replace('_', '-')}",
        "title": titles.get(status, "Error"), "status": status, "detail": detail, "instance": instance, "code": code,
    }


def _problem_response(status: int, code: str, detail: str, request: Request) -> JSONResponse:
    return JSONResponse(status_code=status, content=problem_body(status, code, detail, str(request.url.path)), media_type="application/problem+json")


@app.exception_handler(ProblemError)
async def handle_problem(request: Request, exc: ProblemError) -> JSONResponse:
    return _problem_response(exc.status, exc.code, exc.detail, request)


@app.exception_handler(AuthError)
async def handle_auth(request: Request, exc: AuthError) -> JSONResponse:
    return _problem_response(exc.status, exc.code, exc.detail, request)


@app.exception_handler(ProviderError)
async def handle_provider(request: Request, exc: ProviderError) -> JSONResponse:
    return _problem_response(503, "MODEL_UNAVAILABLE", str(exc), request)


@app.exception_handler(RequestValidationError)
async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
    return _problem_response(400, "VALIDATION_ERROR", "Request validation failed", request)


@app.exception_handler(StarletteHTTPException)
async def handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {400: "VALIDATION_ERROR", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND"}.get(exc.status_code, f"HTTP_{exc.status_code}")
    return _problem_response(exc.status_code, code, str(exc.detail), request)


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    return _problem_response(500, "INTERNAL_ERROR", "An unexpected error occurred", request)


def provider_info_from_env() -> ProviderInfo:
    provider = os.environ.get("AI_PROVIDER", "ollama").lower()
    if provider == "watsonx":
        return ProviderInfo("watsonx", os.environ.get("WATSONX_MODEL_ID", "ibm/granite-3-3-8b-instruct"))
    if provider == "extractive-baseline":
        return ProviderInfo("extractive-baseline", "deterministic-extractive-1")
    return ProviderInfo("ollama", os.environ.get("OLLAMA_MODEL", "granite3.2:2b"))


@app.get("/api/v1/ai/health")
def health() -> dict[str, Any]:
    service = get_service()
    info = service.provider.info
    return {"status": "UP", "provider": info.name, "model": info.model,
            "vectorStore": os.environ.get("VECTOR_STORE", "faiss-local"), "indexedChunks": service.index.count()}


@app.post("/api/v1/ai/retrieve")
def retrieve(body: RetrieveRequest, _claims: dict[str, Any] = Depends(require_librarian)) -> dict[str, Any]:
    results = get_service().retrieve(body.query, top_k=body.topK, component=body.component)
    return {"query": body.query, "results": results}


@app.post("/api/v1/ai/generate/assessment")
def generate_assessment(body: GenerateRequest, _claims: dict[str, Any] = Depends(require_librarian)) -> dict[str, Any]:
    return get_service().generate_assessment(body.component, body.instructions or "")


@app.post("/api/v1/ai/generate/openapi")
def generate_openapi(body: GenerateRequest, _claims: dict[str, Any] = Depends(require_librarian)) -> dict[str, Any]:
    return get_service().generate_openapi(body.component, body.instructions or "")


@app.post("/api/v1/ai/generate/java-scaffold")
def generate_java_scaffold(body: GenerateRequest, _claims: dict[str, Any] = Depends(require_librarian)) -> dict[str, Any]:
    return get_service().generate_java_scaffold(body.component, body.instructions or "")


@app.post("/api/v1/ai/generate/cobol-fines")
def generate_cobol_fines(body: GenerateRequest, _claims: dict[str, Any] = Depends(require_librarian)) -> dict[str, Any]:
    return get_service().generate_cobol_fines(body.component, body.instructions or "")


@app.get("/api/v1/ai/artifacts")
def list_artifacts(capability: str | None = None, status: str | None = None, page: int = 0, size: int = 10,
                   _claims: dict[str, Any] = Depends(require_librarian)) -> dict[str, Any]:
    if page < 0 or size < 1 or size > 50:
        raise ProblemError(400, "VALIDATION_ERROR", "Invalid pagination")
    return get_service().list_artifacts(capability, status, page, size)


@app.get("/api/v1/ai/artifacts/{artifact_id}")
def get_artifact(artifact_id: str, _claims: dict[str, Any] = Depends(require_librarian)) -> dict[str, Any]:
    return get_service().get_artifact(artifact_id)


@app.post("/api/v1/ai/artifacts/{artifact_id}/decision")
def decide_artifact(artifact_id: str, body: DecisionRequest, claims: dict[str, Any] = Depends(require_librarian)) -> dict[str, Any]:
    reviewer = str(claims.get("preferred_username") or claims.get("sub") or "librarian")
    return get_service().decide(artifact_id, body.decision, body.reviewerNote, reviewer)


@app.get("/api/v1/ai/eval/latest")
def eval_latest(_claims: dict[str, Any] = Depends(require_librarian)) -> dict[str, Any]:
    return get_service().latest_eval()


def _latest_eval_metrics() -> dict[str, Any] | None:
    for path in (Path(os.environ.get("AI_EVAL_RESULTS_PATH", str(ROOT / "docs" / "ai-evaluation" / "results.json"))), ROOT / "docs" / "evidence" / "ai-eval-ci.json"):
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8")).get("metrics", {})
            except Exception:
                return None
    return None


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    lines = ["# HELP ai_indexed_chunks Number of indexed RAG chunks", "# TYPE ai_indexed_chunks gauge"]
    try:
        service = get_service()
        lines.append(f"ai_indexed_chunks {service.index.count()}")
        lines.append(f'ai_provider_info{{provider="{service.provider.info.name}",model="{service.provider.info.model}"}} 1')
    except Exception:
        lines.append("ai_indexed_chunks 0")
    metrics_data = _latest_eval_metrics()
    if metrics_data:
        mapping = {
            "ai_eval_schema_validity_ratio": metrics_data.get("schemaValidityRate"),
            "ai_eval_compile_success_ratio": metrics_data.get("compileSuccessRate"),
            "ai_eval_test_pass_ratio": metrics_data.get("generatedTestPassRate"),
            "ai_eval_fines_parity_ratio": metrics_data.get("finesParityRate"),
        }
        for name, value in mapping.items():
            if value is not None:
                lines.append(f"# TYPE {name} gauge")
                lines.append(f"{name} {value}")
    return "\n".join(lines) + "\n"
