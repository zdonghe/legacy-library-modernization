#!/usr/bin/env python3
"""Minimal IBM Cloudant HTTP helper for migration and E2E scripts.

Authentication precedence matches notification-service:
CLOUDANT_AUTH_HEADER, then CLOUDANT_APIKEY (exchanged at IBM IAM),
then static CLOUDANT_BEARER_TOKEN. Secrets are never logged.
"""
from __future__ import annotations

import os
import time
from typing import Any
from urllib.parse import quote

import httpx

DEFAULT_IAM_TOKEN_URL = "https://iam.cloud.ibm.com/identity/token"
APIKEY_GRANT_TYPE = "urn:ibm:params:oauth:grant-type:apikey"


def cloudant_auth_headers() -> dict[str, str]:
    auth_header = os.environ.get("CLOUDANT_AUTH_HEADER", "").strip()
    if auth_header:
        return {"Authorization": auth_header}
    bearer_token = os.environ.get("CLOUDANT_BEARER_TOKEN", "").strip()
    if bearer_token:
        return {"Authorization": f"Bearer {bearer_token}"}
    api_key = os.environ.get("CLOUDANT_APIKEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "Set CLOUDANT_APIKEY, CLOUDANT_BEARER_TOKEN, or CLOUDANT_AUTH_HEADER for Cloudant"
        )
    token_url = (os.environ.get("CLOUDANT_IAM_TOKEN_URL", "").strip()
                 or DEFAULT_IAM_TOKEN_URL)
    try:
        response = httpx.post(
            token_url,
            data={"grant_type": APIKEY_GRANT_TYPE, "apikey": api_key},
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
            timeout=30.0,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError(f"IBM IAM token exchange failed for Cloudant: {exc}") from exc
    access_token = payload.get("access_token") if isinstance(payload, dict) else None
    if not isinstance(access_token, str) or not access_token:
        raise RuntimeError("IBM IAM token response did not include an access_token")
    return {"Authorization": f"Bearer {access_token}"}


class CloudantClient:
    def __init__(self, base_url: str, headers: dict[str, str] | None = None,
                 timeout: float = 30.0):
        normalized = base_url.strip().rstrip("/")
        if not normalized:
            raise RuntimeError("CLOUDANT_URL is required for Cloudant mode")
        if not normalized.startswith(("http://", "https://")):
            normalized = "https://" + normalized
        self.base_url = normalized
        self._client = httpx.Client(
            base_url=normalized,
            headers=headers if headers is not None else cloudant_auth_headers(),
            timeout=timeout,
        )

    @classmethod
    def from_env(cls) -> "CloudantClient":
        base_url = os.environ.get("CLOUDANT_URL", "").strip()
        if not base_url:
            raise RuntimeError("CLOUDANT_URL is required for Cloudant mode")
        return cls(base_url)

    def close(self) -> None:
        self._client.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        delay = 0.5
        response: httpx.Response | None = None
        for attempt in range(6):
            response = self._client.request(method, path, **kwargs)
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == 5:
                return response
            retry_after = response.headers.get("Retry-After")
            try:
                wait = float(retry_after) if retry_after is not None else delay
            except ValueError:
                wait = delay
            time.sleep(min(max(wait, 0.0), 10.0))
            delay = min(delay * 2, 5.0)
        assert response is not None
        return response

    def __enter__(self) -> "CloudantClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def ensure_database(self, db: str) -> None:
        response = self._request("PUT", f"/{quote(db, safe='')}")
        if response.status_code in (200, 201, 202):
            return
        if response.status_code == 412:
            try:
                if response.json().get("error") == "file_exists":
                    return
            except ValueError:
                pass
        response.raise_for_status()

    def doc_count(self, db: str) -> int:
        response = self._request("GET", f"/{quote(db, safe='')}")
        response.raise_for_status()
        value = response.json().get("doc_count")
        return int(value) if isinstance(value, (int, float)) else 0

    def all_docs(self, db: str, limit: int = 10000) -> list[dict[str, Any]]:
        response = self._request(
            "GET",
            f"/{quote(db, safe='')}/_all_docs",
            params={"include_docs": "true", "limit": str(limit)},
        )
        response.raise_for_status()
        rows = response.json().get("rows", [])
        return [row["doc"] for row in rows if isinstance(row, dict) and "doc" in row]

    def count_docs(self, db: str, doc_type: str | None = None) -> int:
        docs = self.all_docs(db)
        if doc_type is None:
            return len([d for d in docs if not str(d.get("_id", "")).startswith("_design/")])
        return len([d for d in docs if d.get("type") == doc_type])

    def get_document(self, db: str, doc_id: str) -> dict[str, Any] | None:
        response = self._request(
            "GET", f"/{quote(db, safe='')}/{quote(doc_id, safe='')}"
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, dict) else None

    def put_document(self, db: str, doc_id: str, body: dict[str, Any],
                     accept_conflict: bool = False) -> httpx.Response:
        response = self._request("PUT", f"/{quote(db, safe='')}/{quote(doc_id, safe='')}", json=body)
        if response.status_code in (200, 201, 202):
            return response
        if accept_conflict and response.status_code == 409:
            return response
        response.raise_for_status()
        return response

    def reset_database(self, db: str) -> None:
        self.ensure_database(db)
        while True:
            docs = [d for d in self.all_docs(db)
                    if not str(d.get("_id", "")).startswith("_design/")]
            if not docs:
                return
            for doc in docs:
                doc_id = str(doc["_id"])
                response = self._request(
                    "DELETE",
                    f"/{quote(db, safe='')}/{quote(doc_id, safe='')}",
                    params={"rev": str(doc["_rev"])},
                )
                if response.status_code not in (200, 202, 404):
                    response.raise_for_status()
