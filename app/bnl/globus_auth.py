"""Shared Globus authentication for Brookhaven IRI resource adapters."""

import json
import os
from pathlib import Path
from time import time

import httpx

from app.types.user import User
from .registry_identity import resolve_registry_user


INTROSPECTION_URL = "https://auth.globus.org/v2/oauth2/token/introspect"
MAPPING_PATH = Path("/var/run/iri-globus/subject-mapping.json")
LOOKUP_PATH = Path("/var/run/iri-globus-lookup/credentials.json")


class GlobusAuthMixin:
    async def get_current_user(self, api_key: str, client_ip: str | None) -> str:
        client_id = os.environ["IRI_GLOBUS_RESOURCE_ID"]
        scope = os.environ["IRI_GLOBUS_SCOPE"]
        secret = os.environ["IRI_GLOBUS_CLIENT_SECRET"]
        try:
            lookup = json.loads(LOOKUP_PATH.read_text(encoding="utf-8"))
            if not isinstance(lookup, dict) or not all(
                isinstance(lookup.get(key), str) and lookup[key].strip()
                for key in ("match-username", "match-password", "registry-username", "registry-password")
            ):
                raise ValueError("Invalid COmanage lookup credentials")
        except FileNotFoundError:
            lookup = None
        except (OSError, ValueError):
            raise ValueError("COmanage lookup configuration is unavailable") from None

        data = {"token": api_key}
        if lookup is not None:
            data["include"] = "identity_set_detail,session_info"
        try:
            async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
                response = await client.post(
                    INTROSPECTION_URL,
                    auth=(client_id, secret),
                    data=data,
                )
            response.raise_for_status()
            claims = response.json()
        except (httpx.HTTPError, ValueError):
            # The shared router logs exceptions. Keep credentials and replies out.
            raise ValueError("Globus could not validate the bearer token") from None

        if not isinstance(claims, dict):
            raise ValueError("Invalid Globus introspection response")
        audience = claims.get("aud")
        scopes = claims.get("scope")
        expiration = claims.get("exp")
        subject = claims.get("sub")
        if (
            claims.get("active") is not True
            or claims.get("iss") not in {"https://auth.globus.org", "https://auth.globus.org/"}
            or not (audience == client_id or isinstance(audience, list) and client_id in audience)
            or not isinstance(scopes, str)
            or scope not in scopes.split()
            or type(expiration) not in (int, float)
            or not expiration > time()
            or not isinstance(subject, str)
            or not subject
        ):
            raise ValueError("Token is not valid for the Brookhaven IRI scope")

        if lookup is not None:
            try:
                async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
                    return await resolve_registry_user(client, claims, lookup)
            except (httpx.HTTPError, KeyError, TypeError, AttributeError):
                raise ValueError("COmanage identity lookup failed") from None

        try:
            mappings = json.loads(MAPPING_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            mappings = {}
        except (OSError, ValueError):
            raise ValueError("Globus identity mapping is unavailable") from None
        username = mappings.get(subject) if isinstance(mappings, dict) else None
        if not isinstance(username, str) or not username.strip():
            raise ValueError("Globus identity is not mapped to an SDCC account")
        return username

    async def get_user(self, user_id: str, api_key: str, client_ip: str | None) -> User:
        return User(id=user_id, name=user_id, username=user_id, api_key=api_key, client_ip=client_ip)
