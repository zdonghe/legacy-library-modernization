#!/usr/bin/env python3
"""Maps semantic golden scenario operations to legacy and modern HTTP endpoints."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode


@dataclass
class HttpRequest:
    method: str
    url: str
    body: dict[str, Any] | None = None
    idempotency_key: str | None = None


def _qs(params: dict[str, Any], keys: list[str]) -> str:
    pairs = [(k, params[k]) for k in keys if k in params and params[k] is not None]
    return ("?" + urlencode(pairs)) if pairs else ""


def _checkout_body(params: dict[str, Any]) -> dict[str, Any]:
    return {k: params[k] for k in ("memberId", "bookId", "asOf") if k in params}


def _return_renew_body(params: dict[str, Any]) -> dict[str, Any]:
    return {k: params[k] for k in ("asOf",) if k in params}


def build_request(target: str, base_urls: dict[str, str], scenario_id: str, step_index: int,
                  op: str, params: dict[str, Any]) -> HttpRequest:
    if target == "legacy":
        legacy = base_urls["legacy"].rstrip("/") + "/legacy/api"
        if op == "catalog.search":
            return HttpRequest("GET", f"{legacy}/catalog/books" + _qs(params, ["q", "field", "page", "size"]))
        if op == "catalog.get":
            return HttpRequest("GET", f"{legacy}/catalog/books/{params.get('bookId', '')}")
        if op == "member.get":
            return HttpRequest("GET", f"{legacy}/circulation/members/{params.get('memberId', '')}")
        if op == "member.loans":
            return HttpRequest("GET", f"{legacy}/circulation/members/{params.get('memberId', '')}/loans" + _qs(params, ["page", "size"]))
        if op == "loan.get":
            return HttpRequest("GET", f"{legacy}/circulation/loans/{params.get('loanId', '')}")
        if op == "overdue.list":
            return HttpRequest("GET", f"{legacy}/circulation/loans/overdue" + _qs(params, ["asOf"]))
        if op == "loan.checkout":
            return HttpRequest("POST", f"{legacy}/circulation/loans/checkout", _checkout_body(params))
        if op == "loan.return":
            return HttpRequest("POST", f"{legacy}/circulation/loans/{params.get('loanId', '')}/return", _return_renew_body(params))
        if op == "loan.renew":
            return HttpRequest("POST", f"{legacy}/circulation/loans/{params.get('loanId', '')}/renew", _return_renew_body(params))
        if op == "fines.import":
            return HttpRequest("POST", f"{legacy}/fines/import", {"finesData": params.get("finesData", "")})
        if op == "fines.list":
            return HttpRequest("GET", f"{legacy}/fines" + _qs(params, ["memberId", "page", "size"]))
    elif target == "modern":
        catalog = base_urls["catalog"].rstrip("/")
        circulation = base_urls["circulation"].rstrip("/")
        fines = base_urls["fines"].rstrip("/")
        if op == "catalog.search":
            return HttpRequest("GET", f"{catalog}/api/v1/catalog/books" + _qs(params, ["q", "field", "page", "size"]))
        if op == "catalog.get":
            return HttpRequest("GET", f"{catalog}/api/v1/catalog/books/{params.get('bookId', '')}")
        if op == "member.get":
            return HttpRequest("GET", f"{circulation}/api/v1/circulation/members/{params.get('memberId', '')}")
        if op == "member.loans":
            return HttpRequest("GET", f"{circulation}/api/v1/circulation/members/{params.get('memberId', '')}/loans" + _qs(params, ["page", "size"]))
        if op == "loan.get":
            return HttpRequest("GET", f"{circulation}/api/v1/circulation/loans/{params.get('loanId', '')}")
        if op == "overdue.list":
            return HttpRequest("GET", f"{circulation}/api/v1/circulation/loans/overdue" + _qs(params, ["asOf"]))
        if op == "loan.checkout":
            return HttpRequest("POST", f"{circulation}/api/v1/circulation/loans/checkout", _checkout_body(params),
                               f"parity-{scenario_id}-{step_index}-checkout")
        if op == "loan.return":
            return HttpRequest("POST", f"{circulation}/api/v1/circulation/loans/{params.get('loanId', '')}/return",
                               _return_renew_body(params), f"parity-{scenario_id}-{step_index}-return")
        if op == "loan.renew":
            return HttpRequest("POST", f"{circulation}/api/v1/circulation/loans/{params.get('loanId', '')}/renew",
                               _return_renew_body(params), f"parity-{scenario_id}-{step_index}-renew")
        if op == "fines.import":
            return HttpRequest("POST", f"{fines}/api/v1/fines/import", {"finesData": params.get("finesData", "")},
                               f"parity-{scenario_id}-{step_index}-fines")
        if op == "fines.list":
            return HttpRequest("GET", f"{fines}/api/v1/fines" + _qs(params, ["memberId", "page", "size"]))
    raise ValueError(f"Unsupported target/op: {target}/{op}")


def normalize_error(target: str, body: Any) -> str | None:
    if not isinstance(body, dict):
        return None
    if target == "legacy":
        return body.get("error")
    return body.get("code")
