#!/usr/bin/env python3
"""Generates infra/keycloak/library-realm.json for the fictional library scenario.

Users/credentials are local-development-only values and are documented in .env.example.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REALM_FILE = ROOT / "infra" / "keycloak" / "library-realm.json"

LIBRARIAN_PASSWORD = "library-librarian-dev"
MEMBER_PASSWORD = "library-member-dev"


def main() -> int:
    member_mapper = {
        "name": "memberId",
        "protocol": "openid-connect",
        "protocolMapper": "oidc-usermodel-attribute-mapper",
        "consentRequired": False,
        "config": {
            "user.attribute": "memberId",
            "claim.name": "memberId",
            "jsonType.label": "String",
            "id.token.claim": "true",
            "access.token.claim": "true",
            "userinfo.token.claim": "true",
            "multivalued": "false",
            "aggregate.attributes": "false",
        },
    }
    realm_roles_mapper = {
        "name": "realm roles",
        "protocol": "openid-connect",
        "protocolMapper": "oidc-usermodel-realm-role-mapper",
        "consentRequired": False,
        "config": {
            "multivalued": "true",
            "id.token.claim": "true",
            "access.token.claim": "true",
            "userinfo.token.claim": "true",
            "introspection.token.claim": "true",
            "claim.name": "realm_access.roles",
            "jsonType.label": "String",
        },
    }
    client = {
        "clientId": "library-web",
        "name": "Library Web (fictional client)",
        "description": "Public SPA/PKCE client; direct access grants enabled for local scripts/load tests only.",
        "enabled": True,
        "protocol": "openid-connect",
        "publicClient": True,
        "standardFlowEnabled": True,
        "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": True,
        "serviceAccountsEnabled": False,
        "fullScopeAllowed": True,
        "redirectUris": [
            "http://localhost:5173/*",
            "http://localhost:4173/*",
            "http://localhost:3000/*",
        ],
        "webOrigins": [
            "http://localhost:5173",
            "http://localhost:4173",
            "http://localhost:3000",
        ],
        "attributes": {
            "pkce.code.challenge.method": "S256",
            "post.logout.redirect.uris": "http://localhost:5173/*##http://localhost:4173/*##http://localhost:3000/*",
            "oauth2.device.authorization.grant.enabled": "false",
        },
        "protocolMappers": [realm_roles_mapper, member_mapper],
    }
    users = [
        {
            "username": "librarian-001",
            "enabled": True,
            "emailVerified": True,
            "firstName": "Fictional",
            "lastName": "Librarian",
            "email": "librarian-001@example.test",
            "realmRoles": ["LIBRARIAN"],
            "credentials": [{"type": "password", "value": LIBRARIAN_PASSWORD, "temporary": False}],
        }
    ]
    first_names = [
        "Maya", "Liam", "Sofia", "Ethan", "Zara", "Noah", "Amara", "Lucas", "Chloe", "Owen",
        "Priya", "Mateo", "Hannah", "Elijah", "Nora", "Caleb", "Leila", "Isaac", "Mila", "Jonah",
        "Aisha", "Theo", "Ivy", "Marcus", "Lina", "Omar", "Tessa", "Felix", "Ruby", "Dylan",
    ]
    for idx in range(1, 31):
        username = f"member-{idx:03d}"
        users.append({
            "username": username,
            "enabled": True,
            "emailVerified": True,
            "firstName": first_names[idx - 1],
            "lastName": "Member",
            "email": f"member{idx:03d}@example.test",
            "attributes": {"memberId": [str(idx)]},
            "realmRoles": ["MEMBER"],
            "credentials": [{"type": "password", "value": MEMBER_PASSWORD, "temporary": False}],
        })
    realm = {
        "realm": "library",
        "displayName": "Fictional University Library",
        "displayNameHtml": "<strong>Fictional University Library</strong>",
        "enabled": True,
        "registrationAllowed": False,
        "loginWithEmailAllowed": False,
        "duplicateEmailsAllowed": False,
        "resetPasswordAllowed": False,
        "editUsernameAllowed": False,
        "rememberMe": False,
        "verifyEmail": False,
        "sslRequired": "none",
        "accessTokenLifespan": 3600,
        "ssoSessionIdleTimeout": 28800,
        "ssoSessionMaxLifespan": 86400,
        "roles": {
            "realm": [
                {"name": "LIBRARIAN", "description": "Fictional library staff role"},
                {"name": "MEMBER", "description": "Fictional library member role"},
            ]
        },
        "clients": [client],
        "users": users,
    }
    REALM_FILE.parent.mkdir(parents=True, exist_ok=True)
    REALM_FILE.write_text(json.dumps(realm, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {REALM_FILE.relative_to(ROOT)} users={len(users)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
