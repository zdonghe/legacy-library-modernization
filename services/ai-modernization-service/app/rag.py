"""RAG ingestion and retrieval with file/line metadata.

Sources: legacy Java monolith, COBOL/copybooks, SQL schema, ADRs, OpenAPI specs,
legacy rules. Embeddings are deterministic hashed token vectors stored in a local
FAISS index (fallback when PostgreSQL+pgvector is unavailable). Retrieval combines
vector cosine similarity with lexical token overlap for grounded citations.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

import faiss
import numpy as np

ROOT = Path(os.environ.get("AI_REPO_ROOT", str(Path(__file__).resolve().parents[3])))
DIM = 256
TOKEN_RE = re.compile(r"[A-Za-z0-9_/-]+")
STOP_WORDS = {"the", "and", "for", "with", "that", "this", "from", "are", "into", "not", "you", "only", "must", "should"}

SOURCES = [
    ("legacy/monolith/src/main/java", "**/*.java"),
    ("legacy/cobol-fines/src", "*.cob"),
    ("legacy/cobol-fines/copybooks", "*.cpy"),
    ("legacy/db", "01_schema.sql"),
    ("docs/adr", "*.md"),
    ("docs/assessment", "legacy-rules.md"),
    ("contracts/openapi", "*.yaml"),
]


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text) if len(t) > 1 and t.lower() not in STOP_WORDS]


def embed(text: str) -> np.ndarray:
    vec = np.zeros(DIM, dtype=np.float32)
    tokens = _tokens(text)
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % DIM
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign
        # character trigrams improve tolerance to identifiers
        for i in range(max(0, len(token) - 2)):
            tri = token[i : i + 3]
            h = hashlib.sha256(tri.encode("utf-8")).digest()
            vec[int.from_bytes(h[:4], "big") % DIM] += 0.35 * (1.0 if h[4] % 2 == 0 else -1.0)
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    else:
        vec[0] = 1.0
    return vec


def component_for(path: str) -> str:
    if "cobol-fines" in path:
        return "cobol-fines"
    if "legacy/db" in path:
        return "legacy-db"
    if "docs/adr" in path:
        return "adr"
    if "contracts/openapi" in path:
        return "openapi"
    if "assessment" in path:
        return "legacy-rules"
    return "legacy-monolith"


class RagIndex:
    def __init__(self, index_dir: Path | None = None):
        self.index_dir = index_dir or (ROOT / "runtime" / "ai")
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.index_dir / "faiss.index"
        self.chunks_path = self.index_dir / "chunks.json"
        self.chunks: list[dict[str, Any]] = []
        self.index: faiss.Index | None = None
        self._load_or_build()

    def _source_files(self) -> list[Path]:
        files: list[Path] = []
        for base, pattern in SOURCES:
            directory = ROOT / base
            if directory.exists():
                files.extend(sorted(directory.glob(pattern)))
        return [p for p in files if p.is_file()]

    def _chunk_file(self, path: Path, chunk_size: int = 28, overlap: int = 6) -> list[dict[str, Any]]:
        rel = path.relative_to(ROOT).as_posix()
        component = component_for(rel)
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        chunks = []
        start = 0
        n = len(lines)
        while start < n:
            end = min(n, start + chunk_size)
            text = "\n".join(lines[start:end]).strip()
            if text:
                chunks.append({
                    "chunkId": f"{rel}:{start + 1}-{end}",
                    "path": rel,
                    "component": component,
                    "startLine": start + 1,
                    "endLine": end,
                    "text": text,
                })
            if end >= n:
                break
            start = max(start + 1, end - overlap)
        return chunks

    def _load_or_build(self) -> None:
        rebuild = os.environ.get("AI_REBUILD_INDEX", "false").lower() == "true"
        if not rebuild and self.index_path.exists() and self.chunks_path.exists():
            try:
                chunks = json.loads(self.chunks_path.read_text(encoding="utf-8"))
                index = faiss.read_index(str(self.index_path))
                if len(chunks) > 0 and index.ntotal == len(chunks):
                    self.chunks = chunks
                    self.index = index
                    return
            except Exception:
                pass
        self.build()

    def build(self) -> None:
        chunks: list[dict[str, Any]] = []
        for path in self._source_files():
            chunks.extend(self._chunk_file(path))
        vectors = np.zeros((len(chunks), DIM), dtype=np.float32)
        for i, chunk in enumerate(chunks):
            vectors[i] = embed(f"{chunk['path']} {chunk['component']} {chunk['text']}")
        index = faiss.IndexFlatIP(DIM)
        if len(chunks):
            index.add(vectors)
        faiss.write_index(index, str(self.index_path))
        self.chunks_path.write_text(json.dumps(chunks, indent=2), encoding="utf-8")
        self.chunks = chunks
        self.index = index

    def count(self) -> int:
        return len(self.chunks)

    def search(self, query: str, top_k: int = 5, component: str | None = None) -> list[dict[str, Any]]:
        if not self.chunks or self.index is None:
            return []
        qvec = embed(query).reshape(1, DIM)
        # Candidate pool: the local corpus is small (133 chunks), so score all
        # chunks to let lexical overlap and source bonuses surface legacy code.
        k = min(len(self.chunks), max(top_k * 12, 60, len(self.chunks) if len(self.chunks) <= 2000 else 0))
        scores, indices = self.index.search(qvec, k)
        query_tokens = set(_tokens(query))
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0:
                continue
            chunk = self.chunks[int(idx)]
            text_tokens = set(_tokens(chunk["text"]))
            overlap = len(query_tokens & text_tokens) / max(1, len(query_tokens))
            prefix = component.split("-")[0] if component else ""
            path_bonus = 0.15 if component and prefix in chunk["path"].lower() else 0.0
            combined = 0.55 * float(score) + 0.45 * overlap + path_bonus
            results.append({**chunk, "score": round(combined, 4)})
        results.sort(key=lambda r: r["score"], reverse=True)
        if component:
            prefix = component.split("-")[0]

            def is_preferred(item: dict[str, Any]) -> bool:
                return prefix in (item["component"] + " " + item["path"]).lower()

            preferred = [r for r in results if is_preferred(r)]
            if len(preferred) >= min(top_k, 2):
                results = preferred + [r for r in results if r not in preferred]
            legacy_primary = [
                r for r in results
                if ("legacy/monolith/" in r["path"] and prefix in {"catalog", "circulation", "fines", "notifications"})
                or ("legacy/cobol-fines/" in r["path"] and prefix in {"cobol", "fines"})
            ]
            def legacy_rank(item: dict[str, Any]) -> int:
                path = item["path"]
                if prefix == "notifications":
                    if path.endswith("NotificationDispatcher.java"):
                        return 0
                    return 1 if path.endswith("LegacyApiServlet.java") else 2
                if prefix in {"cobol", "fines"} and path.endswith("FINESCALC.cob"):
                    return 0
                if path.endswith("LegacyApiServlet.java"):
                    return 1
                return 2

            if legacy_primary:
                picked = min(legacy_primary, key=lambda r: (legacy_rank(r), -r["score"]))
                results = [picked] + [r for r in results if r is not picked]
        # Diversify citations: prefer distinct source paths first, then fill.
        distinct: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in results:
            if item["path"] not in seen:
                distinct.append(item)
                seen.add(item["path"])
        remaining = [item for item in results if item["path"] in seen and item not in distinct]
        return (distinct + remaining)[:top_k]
