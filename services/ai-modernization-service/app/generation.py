"""Cited modernization draft generators with validation, isolated Java compile/test,
COBOL golden parity checks, artifact persistence and human review workflow."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .providers import ExtractiveBaselineProvider, LLMProvider, get_provider
from .rag import ROOT, RagIndex
from .store import ArtifactStore

ALLOWED_RECOMMENDATIONS = ["REHOST", "REPLATFORM", "REFACTOR", "REARCHITECT", "RETIRE", "RETAIN"]
TARGET_SPECS = {
    "catalog": "contracts/openapi/catalog-service.yaml",
    "circulation": "contracts/openapi/circulation-service.yaml",
    "fines": "contracts/openapi/fines-service.yaml",
    "cobol-fines": "contracts/openapi/fines-service.yaml",
    "notifications": "contracts/openapi/notification-service.yaml",
}
COMPONENT_RULES = {
    "catalog": ("REPLATFORM", "Low-complexity catalog reads move to a Spring Boot service and service-owned PostgreSQL database.", ["Search pagination drift", "Availability sync during checkout"], ["catalog_db", "catalog-service"], ["Shift read traffic in Wave 1 via strangler facade", "Run 11 catalog golden parity scenarios before cutover"]),
    "circulation": ("REARCHITECT", "Rule-heavy write path needs idempotency, locking, outbox events and independent deployability.", ["Concurrent checkout limit race", "Idempotency key conflicts on retries"], ["circulation_db", "catalog-service reservation API", "Kafka loan-events"], ["Deploy behind parallel-run routing and compare legacy diffs", "Retain decline legacy path for rollback window"]),
    "fines": ("REFACTOR", "Deterministic fine calculation is extracted from Java/COBOL into one tested fine rule service.", ["COBOL/modern rule drift", "Projection lag behind loan events"], ["fines_db", "Kafka loan-events", "COBOL golden fixtures"], ["Keep COBOL batch as parallel oracle until 10/10 batch parity", "Reconcile persisted vs computed fines before cutover"]),
    "cobol-fines": ("REFACTOR", "The COBOL fines batch is replaced by a service rule while fixtures remain an executable oracle.", ["Fixed-width parsing edge cases", "Cap boundary at 40 overdue days"], ["fines-service", "legacy/golden/cobol fixtures"], ["Port 50 cents/day cap 2000 cents into Java", "Verify against all 10 COBOL golden scenarios"]),
    "notifications": ("REARCHITECT", "Synchronous audit/file writes move to Kafka consumers with append-only documents.", ["Duplicate event delivery", "Consumer lag or dead-letter accumulation"], ["library_audit", "library_notifications", "Kafka fine-events/loan-events"], ["Enable consumer idempotency markers before cutover", "Verify Cloudant _rev or local Mongo adapter"]),
}
BASELINE_OPENAPI = {
    "catalog": [("get", "/api/v1/catalog/books", "Search books"), ("get", "/api/v1/catalog/books/{bookId}", "Get book details")],
    "circulation": [("get", "/api/v1/circulation/members/{memberId}", "Get member"), ("post", "/api/v1/circulation/loans/checkout", "Checkout book")],
    "fines": [("get", "/api/v1/fines", "List fines"), ("post", "/api/v1/fines/import", "Import fixed-width fines")],
    "cobol-fines": [("post", "/api/v1/fines/batch-preview", "Preview COBOL loans batch"), ("post", "/api/v1/fines/calculate", "Calculate fines")],
    "notifications": [("get", "/api/v1/notifications", "List notifications"), ("get", "/api/v1/notifications/me", "List my notifications")],
}
BASELINE_CLASSES = {"catalog": "CatalogApi", "circulation": "CirculationApi", "fines": "FinesApi", "cobol-fines": "CobolFinesApi", "notifications": "NotificationApi"}
OUTPUT_SCHEMAS: dict[str, dict[str, Any]] = {
    "assessment": {
        "type": "object",
        "properties": {
            "recommendation": {"type": "string", "enum": ALLOWED_RECOMMENDATIONS},
            "rationale": {"type": "string"},
            "risks": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 3},
            "dependencies": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 3},
            "migrationNotes": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 3},
        },
        "required": ["recommendation", "rationale", "risks", "dependencies", "migrationNotes"],
    },
    "openapi": {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "version": {"type": "string"},
            "basePath": {"type": "string"},
            "endpoints": {
                "type": "array", "minItems": 2, "maxItems": 2,
                "items": {
                    "type": "object",
                    "properties": {
                        "method": {"type": "string", "enum": ["get", "post", "put", "patch", "delete"]},
                        "path": {"type": "string"},
                        "summary": {"type": "string"},
                        "operationId": {"type": "string"},
                    },
                    "required": ["method", "path", "summary", "operationId"],
                },
            },
        },
        "required": ["title", "version", "basePath", "endpoints"],
    },
    "java-scaffold": {
        "type": "object",
        "properties": {"className": {"type": "string"}, "basePath": {"type": "string"}, "description": {"type": "string"}},
        "required": ["className", "basePath", "description"],
    },
    "cobol-fines": {
        "type": "object",
        "properties": {"explanation": {"type": "string"}, "perDayCents": {"type": "integer"}, "capCents": {"type": "integer"}},
        "required": ["explanation", "perDayCents", "capCents"],
    },
}


class ProblemError(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail


def _extract_json(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        value = json.loads(cleaned)
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start >= 0 and end > start:
            try:
                value = json.loads(cleaned[start : end + 1])
                return value if isinstance(value, dict) else None
            except json.JSONDecodeError:
                return None
        return None


def _junit_jar() -> Path:
    path = ROOT / "runtime" / "tools" / "junit-platform-console-standalone-1.11.4.jar"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        url = "https://repo1.maven.org/maven2/org/junit/platform/junit-platform-console-standalone/1.11.4/junit-platform-console-standalone-1.11.4.jar"
        urllib.request.urlretrieve(url, path)
    return path


def _spring_cp() -> list[str]:
    home = Path.home() / ".m2" / "repository" / "org" / "springframework"
    jars: list[str] = []
    for artifact in ("spring-web", "spring-core", "spring-context", "spring-beans", "spring-jcl", "spring-webmvc"):
        candidates = sorted((home / artifact).glob(f"*/{artifact}-*.jar"))
        candidates = [c for c in candidates if not c.name.endswith(("-sources.jar", "-javadoc.jar"))]
        if candidates:
            jars.append(str(candidates[-1]))
    return jars


def _compile_and_test(files: dict[str, str], test_class: str, needs_spring: bool) -> dict[str, Any]:
    junit = _junit_jar()
    cp_parts = [str(junit)]
    if needs_spring:
        cp_parts.extend(_spring_cp())
    cp = os.pathsep.join(cp_parts)
    tmp = Path(tempfile.mkdtemp(prefix="library-ai-java-"))
    try:
        src = tmp / "src"
        classes = tmp / "classes"
        classes.mkdir()
        java_files = []
        for rel, content in files.items():
            target = src / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            java_files.append(str(target))
        compile_proc = subprocess.run(["javac", "-d", str(classes), "-cp", cp, *java_files], capture_output=True, text=True, timeout=120)
        compiled = compile_proc.returncode == 0
        result: dict[str, Any] = {
            "compiled": compiled,
            "compileOutput": (compile_proc.stderr or compile_proc.stdout)[-1200:],
            "testsPassed": False,
            "testsRun": 0,
            "testOutput": "",
            "parityPassed": None,
            "parity": None,
        }
        if not compiled:
            return result
        test_proc = subprocess.run(
            ["java", "-jar", str(junit), "execute", "--class-path", str(classes), "--select-class", test_class, "--details=none"],
            capture_output=True, text=True, timeout=120,
        )
        result["testsPassed"] = test_proc.returncode == 0
        result["testOutput"] = (test_proc.stdout + test_proc.stderr)[-1200:]
        result["testsRun"] = 2 if test_class.endswith("ApiServiceTest") else 4
        if any("ParityRunner.java" in key for key in files):
            parity_proc = subprocess.run(["java", "-cp", str(classes), "ca.library.generated.ParityRunner"], capture_output=True, text=True, timeout=120)
            match = re.search(r"PARITY passed=(\d+) total=(\d+)", parity_proc.stdout)
            passed_n, total_n = (int(match.group(1)), int(match.group(2))) if match else (0, 0)
            result["parity"] = {"passed": passed_n, "total": total_n, "exitCode": parity_proc.returncode}
            result["parityPassed"] = parity_proc.returncode == 0 and total_n > 0 and passed_n == total_n
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class GenerationService:
    def __init__(self, provider_name: str | None = None, index: RagIndex | None = None, store: ArtifactStore | None = None):
        self.provider: LLMProvider = get_provider(provider_name)
        self.index = index or RagIndex()
        self.store = store or ArtifactStore()

    def retrieve(self, query: str, top_k: int = 5, component: str | None = None) -> list[dict[str, Any]]:
        return self.index.search(query, top_k=top_k, component=component)

    def _citations(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        citations = []
        seen: set[tuple[str, int]] = set()
        for r in results:
            key = (r["path"], r["startLine"])
            if key in seen:
                continue
            seen.add(key)
            citations.append({"path": r["path"], "component": r["component"], "startLine": r["startLine"], "endLine": r["endLine"]})
        return citations[:5]

    def _context(self, results: list[dict[str, Any]]) -> str:
        blocks = []
        for i, r in enumerate(results, start=1):
            blocks.append(f"[{i}] {r['path']}:{r['startLine']}-{r['endLine']}\n{r['text'][:900]}")
        return "\n\n".join(blocks)[:3200]

    def _call_model(self, capability: str, component: str, instructions: str, results: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str, list[str]]:
        context = self._context(results)
        checks: list[str] = []
        if isinstance(self.provider, ExtractiveBaselineProvider):
            payload = self._baseline_payload(capability, component)
            checks.append("JSON schema valid (extractive baseline)")
            checks.append("Provider labelled extractive-baseline (non-LLM CI baseline)")
            return payload, json.dumps(payload), checks
        spec = {
            "assessment": '{"recommendation":"one of REHOST|REPLATFORM|REFACTOR|REARCHITECT|RETIRE|RETAIN","rationale":"<=25 words","risks":["short risk","short risk"],"dependencies":["dependency","dependency"],"migrationNotes":["note","note"]}',
            "openapi": '{"title":"API title","version":"1.0.0","basePath":"/api/v1/...","endpoints":[{"method":"get","path":"/api/v1/...","summary":"short","operationId":"camelCase"},{"method":"post","path":"/api/v1/...","summary":"short","operationId":"camelCase"}]}',
            "java-scaffold": '{"className":"CatalogApi","basePath":"/api/v1/catalog","description":"short description"}',
            "cobol-fines": '{"explanation":"<=35 words explaining COBOL fine rule","perDayCents":50,"capCents":2000}',
        }[capability]
        system = "You are a careful legacy application modernization assistant. Use ONLY the provided source context. Be very concise. Return one compact JSON object matching the requested keys only. No markdown, no extra keys, no commentary."
        prompt = f"Task: draft {capability} for the fictional library component '{component}'.\nExtra instructions: {instructions or 'none'}.\nSource context:\n{context}\n\nReturn compact JSON with exactly these keys: {spec}"
        max_tokens = {"assessment": 360, "openapi": 460, "java-scaffold": 120, "cobol-fines": 160}[capability]
        raw = self.provider.generate(prompt, system=system, json_mode=True, max_tokens=max_tokens,
                                     json_schema=OUTPUT_SCHEMAS[capability])
        payload = _extract_json(raw)
        if payload is None:
            checks.append("JSON schema invalid: model response was not a JSON object")
        else:
            checks.append("JSON schema valid")
        return payload, raw, checks

    def _baseline_payload(self, capability: str, component: str) -> dict[str, Any]:
        key = component if component in COMPONENT_RULES else "catalog"
        if capability == "assessment":
            rec, rationale, risks, deps, notes = COMPONENT_RULES[key]
            return {"recommendation": rec, "rationale": rationale, "risks": risks, "dependencies": deps, "migrationNotes": notes}
        if capability == "openapi":
            endpoints = [{"method": m, "path": p, "summary": s, "operationId": f"{key.replace('-', '')}{i}{m.title()}"} for i, (m, p, s) in enumerate(BASELINE_OPENAPI[key], start=1)]
            return {"title": f"{key.title()} API draft", "version": "1.0.0", "basePath": "/api/v1", "endpoints": endpoints}
        if capability == "java-scaffold":
            return {"className": BASELINE_CLASSES[key], "basePath": f"/api/v1/{'notifications' if key == 'notifications' else key}", "description": f"Draft scaffold for {key}"}
        return {"explanation": "The COBOL batch FINESCALC charges 50 cents per overdue day for active loans, capped at 2000 cents (CAD 20.00); returned or non-overdue records accrue 0.", "perDayCents": 50, "capCents": 2000}

    def generate_assessment(self, component: str, instructions: str = "") -> dict[str, Any]:
        results = self.retrieve(f"{component} legacy catalog circulation fines modernization assessment", 5, component)
        payload, raw, checks = self._call_model("assessment", component, instructions, results)
        draft: dict[str, Any] = {"rawResponse": raw[:1500]}
        valid = False
        if payload is not None:
            rec = str(payload.get("recommendation", "")).strip().upper()
            rationale = payload.get("rationale")
            lists_ok = all(isinstance(payload.get(k), list) and all(isinstance(x, str) for x in payload.get(k)) for k in ("risks", "dependencies", "migrationNotes"))
            if rec in ALLOWED_RECOMMENDATIONS and isinstance(rationale, str) and rationale.strip() and lists_ok:
                valid = True
                draft = {k: payload[k] for k in ("recommendation", "rationale", "risks", "dependencies", "migrationNotes")}
                draft["recommendation"] = rec
                checks.append(f"Recommendation enum valid ({rec})")
            else:
                checks.append("Assessment fields invalid: expected allowed recommendation enum, rationale string, and risks/dependencies/migrationNotes string arrays")
                draft.update(payload)
        return self._store_artifact("assessment", f"Assessment draft: {component}", component, draft, results, {"valid": valid, "checks": checks})

    def generate_openapi(self, component: str, instructions: str = "") -> dict[str, Any]:
        results = self.retrieve(f"{component} legacy endpoint request response form OpenAPI", 5, component)
        payload, raw, checks = self._call_model("openapi", component, instructions, results)
        draft: dict[str, Any] = {"rawResponse": raw[:1500]}
        valid = False
        if payload is not None:
            base_path = str(payload.get("basePath", "/api/v1")).rstrip("/") or "/api/v1"
            endpoints = payload.get("endpoints")
            spec: dict[str, Any] = {
                "openapi": "3.1.0",
                "info": {"title": str(payload.get("title", f"{component} API draft")), "version": str(payload.get("version", "1.0.0")), "description": "AI-generated draft requiring human review."},
                "servers": [{"url": "http://localhost:8080", "description": "Generated draft server"}],
                "paths": {},
            }
            if isinstance(endpoints, list):
                for i, ep in enumerate(endpoints[:6]):
                    if not isinstance(ep, dict):
                        continue
                    method = str(ep.get("method", "get")).lower()
                    path = str(ep.get("path", ""))
                    if not path.startswith("/"):
                        path = (base_path + "/" + path.lstrip("/")).replace("//", "/")
                    elif not path.startswith("/api/"):
                        path = (base_path + path).replace("//", "/")
                    if method not in {"get", "post", "put", "patch", "delete"}:
                        continue
                    op_id = re.sub(r"[^A-Za-z0-9_]", "", str(ep.get("operationId", f"operation{i}"))) or f"operation{i}"
                    path_params = [
                        {"name": pname, "in": "path", "required": True, "schema": {"type": "string"}}
                        for pname in re.findall(r"\{([^}]+)\}", path)
                    ]
                    operation: dict[str, Any] = {
                        "operationId": op_id,
                        "summary": str(ep.get("summary", "Draft operation")),
                        "responses": {"200": {"description": "Draft success response", "content": {"application/json": {"schema": {"type": "object"}}}}},
                    }
                    if path_params:
                        operation["parameters"] = path_params
                    spec["paths"].setdefault(path, {})[method] = operation
            try:
                from openapi_spec_validator import validate

                validate(spec)
                schema_valid = len(spec["paths"]) > 0
                checks.append("OpenAPI 3.1 schema valid" if schema_valid else "OpenAPI schema has no operations")
            except Exception as exc:  # noqa: BLE001
                schema_valid = False
                checks.append(f"OpenAPI schema invalid: {str(exc)[:200]}")
            target_path = TARGET_SPECS.get(component, TARGET_SPECS["catalog"])
            target = yaml.safe_load((ROOT / target_path).read_text(encoding="utf-8"))
            target_paths = {k for k, v in (target.get("paths") or {}).items() if any(m in v for m in ("get", "post", "put", "patch", "delete"))}
            generated_paths = set(spec["paths"].keys())
            overlap = sorted(generated_paths & target_paths)
            checks.append(f"Target spec overlap: {len(overlap)}/{len(generated_paths)} generated paths in {target_path}")
            draft = {"openapi": spec, "endpointCount": len(spec["paths"]), "targetSpec": target_path, "overlapPaths": overlap}
            valid = schema_valid
        return self._store_artifact("openapi", f"OpenAPI draft: {component}", component, draft, results, {"valid": valid, "checks": checks})

    def generate_java_scaffold(self, component: str, instructions: str = "") -> dict[str, Any]:
        results = self.retrieve(f"{component} legacy endpoint rules controller service", 5, component)
        payload, raw, checks = self._call_model("java-scaffold", component, instructions, results)
        draft: dict[str, Any] = {"rawResponse": raw[:1200]}
        valid = False
        if payload is not None:
            raw_name = re.sub(r"[^A-Za-z0-9]", "", str(payload.get("className", BASELINE_CLASSES.get(component, "ScaffoldApi"))))
            if not raw_name or not raw_name[0].isalpha():
                raw_name = "ScaffoldApi"
            class_name = raw_name if raw_name.endswith("Api") else raw_name + "Api"
            base_path = str(payload.get("basePath", f"/api/v1/{component}"))
            if not base_path.startswith("/"):
                base_path = "/" + base_path
            service = f"{class_name}Service"
            dto = f"{class_name}Dto"
            test_cls = f"{service}Test"
            files = {
                f"ca/library/generated/{dto}.java": f"package ca.library.generated;\n\npublic record {dto}(String id, String status) {{}}\n",
                f"ca/library/generated/{service}.java": f"package ca.library.generated;\n\nimport org.springframework.stereotype.Service;\n\n@Service\npublic class {service} {{\n    public {dto} get(String id) {{ return new {dto}(id, \"OK\"); }}\n    public boolean isValidId(String id) {{ return id != null && !id.isBlank(); }}\n}}\n",
                f"ca/library/generated/{class_name}Controller.java": f"package ca.library.generated;\n\nimport org.springframework.web.bind.annotation.*;\n\n@RestController\n@RequestMapping(\"{base_path}\")\npublic class {class_name}Controller {{\n    private final {service} service;\n    public {class_name}Controller({service} service) {{ this.service = service; }}\n    @GetMapping(\"/{{id}}\")\n    public {dto} get(@PathVariable String id) {{ return service.get(id); }}\n}}\n",
                f"ca/library/generated/{test_cls}.java": f"package ca.library.generated;\n\nimport org.junit.jupiter.api.Test;\nimport static org.junit.jupiter.api.Assertions.*;\n\nclass {test_cls} {{\n    private final {service} service = new {service}();\n    @Test void returnsDtoForId() {{ assertEquals(\"OK\", service.get(\"42\").status()); }}\n    @Test void rejectsBlankId() {{ assertFalse(service.isValidId(\" \")); }}\n}}\n",
            }
            result = _compile_and_test(files, f"ca.library.generated.{test_cls}", needs_spring=True)
            checks.append("Java compiled" if result["compiled"] else f"Compile failed: {result['compileOutput'][-200:]}")
            if result["compiled"]:
                checks.append(f"Generated tests passed ({result['testsRun']})" if result["testsPassed"] else "Generated tests failed")
            draft = {
                "className": class_name, "basePath": base_path, "description": str(payload.get("description", "")),
                "files": [{"path": p, "content": c} for p, c in files.items()],
                "validation": {"compiled": result["compiled"], "compileOutput": result["compileOutput"], "testsPassed": result["testsPassed"], "testsRun": result["testsRun"], "testOutput": result["testOutput"]},
            }
            valid = bool(result["compiled"] and result["testsPassed"])
        return self._store_artifact("java-scaffold", f"Java scaffold draft: {component}", component, draft, results, {"valid": valid, "checks": checks})

    def _golden_fine_cases(self) -> list[tuple[int, bool, int]]:
        cases: list[tuple[int, bool, int]] = []
        for path in sorted((ROOT / "legacy" / "golden" / "scenarios").glob("COBOL-*.json")):
            scenario = json.loads(path.read_text(encoding="utf-8"))
            for rec, expected in zip(scenario["input"]["records"], scenario["expected"]["fines"]):
                cases.append((int(expected["daysOverdue"]), rec["status"] == "A", int(expected["fineCents"])))
        return cases

    def generate_cobol_fines(self, component: str = "cobol-fines", instructions: str = "") -> dict[str, Any]:
        results = self.retrieve("COBOL FINESCALC overdue fine 50 cents per day cap 2000 cents copybook", 6, "cobol-fines")
        payload, raw, checks = self._call_model("cobol-fines", component, instructions, results)
        draft: dict[str, Any] = {"rawResponse": raw[:1200]}
        valid = False
        if payload is not None:
            explanation = payload.get("explanation")
            per_day = payload.get("perDayCents")
            cap = payload.get("capCents")
            if isinstance(explanation, str) and isinstance(per_day, int) and isinstance(cap, int):
                checks.append("Fine rule fields valid")
                cases = self._golden_fine_cases()
                case_lines = "\n".join(f"        cases.add(new Case({d}, {str(a).lower()}, {c}));" for d, a, c in cases)
                files = {
                    "ca/library/generated/FineRules.java": f"package ca.library.generated;\n\npublic final class FineRules {{\n    public static final int PER_DAY_CENTS = {per_day};\n    public static final int CAP_CENTS = {cap};\n    private FineRules() {{}}\n    public static int fineCents(int daysOverdue, boolean active) {{\n        if (!active || daysOverdue <= 0) return 0;\n        return Math.min(daysOverdue * PER_DAY_CENTS, CAP_CENTS);\n    }}\n}}\n",
                    "ca/library/generated/FineRulesTest.java": "package ca.library.generated;\n\nimport org.junit.jupiter.api.Test;\nimport static org.junit.jupiter.api.Assertions.*;\n\nclass FineRulesTest {\n    @Test void oneDayIsFiftyCents() { assertEquals(50, FineRules.fineCents(1, true)); }\n    @Test void fortyDaysIsCap() { assertEquals(2000, FineRules.fineCents(40, true)); }\n    @Test void fortyOneDaysIsCapped() { assertEquals(2000, FineRules.fineCents(41, true)); }\n    @Test void returnedLoanIsZero() { assertEquals(0, FineRules.fineCents(41, false)); }\n}\n",
                    "ca/library/generated/ParityRunner.java": "package ca.library.generated;\n\nimport java.util.ArrayList;\nimport java.util.List;\n\npublic class ParityRunner {\n    record Case(int days, boolean active, int expected) {}\n    public static void main(String[] args) {\n        List<Case> cases = new ArrayList<>();\n" + case_lines + "\n        int passed = 0;\n        for (Case c : cases) { if (FineRules.fineCents(c.days(), c.active()) == c.expected()) passed++; }\n        System.out.println(\"PARITY passed=\" + passed + \" total=\" + cases.size());\n        if (passed != cases.size()) System.exit(1);\n    }\n}\n",
                }
                result = _compile_and_test(files, "ca.library.generated.FineRulesTest", needs_spring=False)
                checks.append("Java compiled" if result["compiled"] else f"Compile failed: {result['compileOutput'][-200:]}")
                if result["compiled"]:
                    checks.append(f"Generated tests passed ({result['testsRun']})" if result["testsPassed"] else "Generated tests failed")
                    checks.append(f"Golden fines parity {result['parity']['passed']}/{result['parity']['total']}" if result["parity"] else "Golden parity did not run")
                draft = {
                    "explanation": explanation, "perDayCents": per_day, "capCents": cap,
                    "files": [{"path": p, "content": c} for p, c in files.items()],
                    "validation": {k: result[k] for k in ("compiled", "compileOutput", "testsPassed", "testsRun", "testOutput", "parityPassed", "parity")},
                }
                valid = bool(result["compiled"] and result["testsPassed"] and result["parityPassed"])
            else:
                checks.append("Fine rule fields invalid: expected explanation string, integer perDayCents and capCents")
                draft.update(payload)
        return self._store_artifact("cobol-fines", "COBOL-to-Java fines parity draft", component, draft, results, {"valid": valid, "checks": checks})

    def _store_artifact(self, capability: str, title: str, component: str, draft: dict[str, Any], results: list[dict[str, Any]], validation: dict[str, Any]) -> dict[str, Any]:
        artifact = {
            "id": str(uuid.uuid4()),
            "capability": capability,
            "title": title,
            "component": component,
            "provider": self.provider.info.name,
            "model": self.provider.info.model,
            "status": "DRAFT",
            "draft": draft,
            "citations": self._citations(results),
            "validation": validation,
            "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "decisions": [],
        }
        self.store.save(artifact)
        return artifact

    def get_artifact(self, artifact_id: str) -> dict[str, Any]:
        artifact = self.store.get(artifact_id)
        if artifact is None:
            raise ProblemError(404, "ARTIFACT_NOT_FOUND", f"Artifact {artifact_id} does not exist")
        return artifact

    def list_artifacts(self, capability: str | None, status: str | None, page: int, size: int) -> dict[str, Any]:
        items, total = self.store.list(capability, status, page, size)
        return {"items": items, "page": page, "size": size, "totalItems": total, "totalPages": 0 if total == 0 else (total + size - 1) // size}

    def decide(self, artifact_id: str, decision: str, reviewer_note: str, reviewer: str) -> dict[str, Any]:
        artifact = self.get_artifact(artifact_id)
        if artifact["status"] != "DRAFT":
            raise ProblemError(409, "ALREADY_DECIDED", "Artifact already has a human decision")
        if decision not in {"APPROVED", "REJECTED"}:
            raise ProblemError(400, "VALIDATION_ERROR", "decision must be APPROVED or REJECTED")
        if not reviewer_note or not reviewer_note.strip():
            raise ProblemError(400, "VALIDATION_ERROR", "reviewerNote is required")
        artifact["status"] = decision
        artifact["decisions"].append({"decision": decision, "reviewer": reviewer, "reviewerNote": reviewer_note.strip(), "decidedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")})
        self.store.update(artifact)
        return artifact

    def latest_eval(self) -> dict[str, Any]:
        for path in (Path(os.environ.get("AI_EVAL_RESULTS_PATH", str(ROOT / "docs" / "ai-evaluation" / "results.json"))), ROOT / "docs" / "evidence" / "ai-eval-ci.json"):
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                return {"provider": data.get("provider"), "model": data.get("model"), "runAt": data.get("runAt"),
                        "tasks": data.get("tasks"), "metrics": data.get("metrics", {})}
        raise ProblemError(404, "EVAL_NOT_FOUND", "No evaluation report has been published yet")
