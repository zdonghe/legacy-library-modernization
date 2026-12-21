"""LLM provider abstraction: IBM watsonx.ai Granite (primary, unverified without
credentials), local Ollama Granite (fallback), and a deterministic extractive
baseline used only for CI/deterministic evaluation (clearly labelled non-LLM).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx


class ProviderError(RuntimeError):
    """Raised when the configured model provider is unavailable."""


@dataclass
class ProviderInfo:
    name: str
    model: str


class LLMProvider:
    info: ProviderInfo

    def generate(self, prompt: str, system: str = "", json_mode: bool = False, max_tokens: int = 320,
                 json_schema: dict[str, Any] | None = None) -> str:
        raise NotImplementedError


class OllamaProvider(LLMProvider):
    def __init__(self) -> None:
        self.base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        self.model = os.environ.get("OLLAMA_MODEL", "granite3.2:2b")
        self.info = ProviderInfo("ollama", self.model)

    def generate(self, prompt: str, system: str = "", json_mode: bool = False, max_tokens: int = 320,
                 json_schema: dict[str, Any] | None = None) -> str:
        body: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0, "num_predict": max_tokens, "seed": 42},
        }
        if system:
            body["system"] = system
        if json_schema is not None:
            body["format"] = json_schema
        elif json_mode:
            body["format"] = "json"
        try:
            response = httpx.post(f"{self.base_url}/api/generate", json=body, timeout=180.0)
            response.raise_for_status()
            text = response.json().get("response", "")
            if not isinstance(text, str) or not text.strip():
                raise ProviderError("Ollama returned an empty response")
            return text
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama provider unavailable: {exc}") from exc


class WatsonxProvider(LLMProvider):
    def __init__(self) -> None:
        self.api_key = os.environ.get("WATSONX_APIKEY", "")
        self.project_id = os.environ.get("WATSONX_PROJECT_ID", "")
        self.url = os.environ.get("WATSONX_URL", "https://us-south.ml.cloud.ibm.com").rstrip("/")
        self.model = os.environ.get("WATSONX_MODEL_ID", "ibm/granite-3-3-8b-instruct")
        self.info = ProviderInfo("watsonx", self.model)
        if not self.api_key or not self.project_id:
            raise ProviderError("WATSONX_APIKEY and WATSONX_PROJECT_ID are required for the watsonx provider")

    def _iam_token(self) -> str:
        try:
            response = httpx.post(
                "https://iam.cloud.ibm.com/identity/token",
                data={"grant_type": "urn:ibm:params:oauth:grant-type:apikey", "apikey": self.api_key},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )
            response.raise_for_status()
            return response.json()["access_token"]
        except (httpx.HTTPError, KeyError) as exc:
            raise ProviderError(f"IBM IAM token exchange failed: {exc}") from exc

    def generate(self, prompt: str, system: str = "", json_mode: bool = False, max_tokens: int = 320,
                 json_schema: dict[str, Any] | None = None) -> str:
        token = self._iam_token()
        full_prompt = f"{system}\n\n{prompt}\n\nReturn only a single JSON object." if json_mode else f"{system}\n\n{prompt}"
        body = {
            "model_id": self.model,
            "input": full_prompt,
            "project_id": self.project_id,
            "parameters": {"decoding_method": "greedy", "max_new_tokens": max_tokens, "temperature": 0, "stop_sequences": []},
        }
        try:
            response = httpx.post(
                f"{self.url}/ml/v1/text/generation?version=2024-05-31",
                json=body,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                timeout=120.0,
            )
            response.raise_for_status()
            return response.json()["results"][0]["generated_text"]
        except (httpx.HTTPError, KeyError, IndexError) as exc:
            raise ProviderError(f"watsonx generation failed: {exc}") from exc


class ExtractiveBaselineProvider(LLMProvider):
    """Deterministic non-LLM baseline used by CI and deterministic evaluation."""

    def __init__(self) -> None:
        self.info = ProviderInfo("extractive-baseline", "deterministic-extractive-1")

    def generate(self, prompt: str, system: str = "", json_mode: bool = False, max_tokens: int = 320,
                 json_schema: dict[str, Any] | None = None) -> str:
        return "{}"


def get_provider(name: str | None = None) -> LLMProvider:
    provider = (name or os.environ.get("AI_PROVIDER", "ollama")).strip().lower()
    if provider == "ollama":
        return OllamaProvider()
    if provider == "watsonx":
        return WatsonxProvider()
    if provider == "extractive-baseline":
        return ExtractiveBaselineProvider()
    raise ProviderError(f"Unsupported AI_PROVIDER: {provider}")
