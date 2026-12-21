"""Keycloak/OIDC JWT guard for direct AI service access (gateway also enforces
LIBRARIAN role). Set AI_AUTH_DISABLED=true only for unit tests/CI in-process
evaluation; local runtime and E2E use real Keycloak tokens.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Request
from jwt import PyJWKClient


class AuthError(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail


@lru_cache(maxsize=4)
def _jwks_client(issuer: str) -> PyJWKClient:
    return PyJWKClient(f"{issuer.rstrip('/')}/protocol/openid-connect/certs", cache_keys=True, lifespan=300)


def require_librarian(request: Request) -> dict[str, Any]:
    if os.environ.get("AI_AUTH_DISABLED", "false").lower() == "true":
        return {"preferred_username": "ci-librarian", "realm_access": {"roles": ["LIBRARIAN"]}}
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise AuthError(401, "UNAUTHORIZED", "Bearer token is required")
    token = header.split(" ", 1)[1].strip()
    issuer = os.environ.get("OIDC_ISSUER_URI", "http://localhost:8090/realms/library")
    try:
        signing_key = _jwks_client(issuer).get_signing_key_from_jwt(token)
        claims = jwt.decode(token, signing_key.key, algorithms=["RS256"], issuer=issuer, options={"verify_aud": False})
    except Exception as exc:  # noqa: BLE001
        raise AuthError(401, "UNAUTHORIZED", f"Invalid or expired token: {exc}") from exc
    roles = claims.get("realm_access", {}).get("roles", [])
    if "LIBRARIAN" not in roles:
        raise AuthError(403, "FORBIDDEN", "LIBRARIAN role is required")
    return claims
