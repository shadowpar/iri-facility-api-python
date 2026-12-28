"""Resolve an authenticated Brookhaven Globus identity to an SDCC account."""

import re
from uuid import UUID


MATCH_SEARCH = "https://comanage-match.sdcc.bnl.gov/match/api/1/v1/people/cilogon/iri-globus-lookup"
REGISTRY_PEOPLE = "https://comanage.sdcc.bnl.gov/registry/api/co/2/core/v1/people"
BNL_IDP = "66915734-43f8-46c6-af37-ec43d3536925"
SDCC_IDP = "7f7b390d-0228-4d28-b7d3-6fc2ded5f336"
TRUSTED_IDPS = frozenset({BNL_IDP, SDCC_IDP})
SDCC_EPPN = re.compile(r"([a-z_][a-z0-9_.-]*)@sdcc\.bnl\.gov", re.I)
BNL_ADDRESS = re.compile(r"[^@/\s]+@(?:sdcc\.)?bnl\.gov", re.I)


def bnl_evidence(claims):
    """Use attributes from the BNL identity that authenticated this session."""
    session = claims.get("session_info") or {}
    authenticated = session.get("authentications") or {}
    identities = claims.get("identity_set_detail") or []
    evidence = set()
    for identity in identities:
        subject = identity.get("sub")
        provider = identity.get("identity_provider")
        if provider not in TRUSTED_IDPS:
            continue
        if (authenticated.get(subject) or {}).get("idp") != provider:
            continue
        for field, kind in (("username", "eppn"), ("email", "email")):
            value = identity.get(field)
            if isinstance(value, str) and BNL_ADDRESS.fullmatch(value):
                evidence.add((kind, value.lower()))
    return sorted(evidence)


def account_from_registry(record, reference, authenticated_eppns):
    """Prefer the authenticated SDCC account, then use Registry order."""
    if (record.get("CoPerson") or {}).get("status") != "A":
        raise ValueError("The matched Registry account is not active")
    references = {
        item.get("identifier", "").lower()
        for item in record.get("Identifier", [])
        if item.get("type") == "reference" and item.get("status") == "A"
    }
    if references != {reference}:
        raise ValueError("The Registry record did not confirm the Match Reference ID")
    users = []
    for identity in record.get("OrgIdentity", []):
        if identity.get("status") not in {"A", "SY"}:
            continue
        for item in identity.get("Identifier", []):
            if item.get("type") == "eppn" and item.get("status") == "A":
                match = SDCC_EPPN.fullmatch(item.get("identifier") or "")
                if match:
                    users.append(match[1].lower())
    if not users:
        raise ValueError("The Registry record has no active linked SDCC username")

    authenticated_users = {
        match[1].lower()
        for eppn in authenticated_eppns
        if (match := SDCC_EPPN.fullmatch(eppn))
    }
    if not authenticated_users:
        return users[0]

    matching_users = authenticated_users.intersection(users)
    if len(matching_users) != 1:
        raise ValueError("The authenticated SDCC identity does not identify one linked account")
    return matching_users.pop()


async def resolve_registry_user(client, claims, credentials):
    evidence = bnl_evidence(claims)
    if not evidence:
        raise ValueError("An authenticated Brookhaven Globus identity is required")
    references = set()
    for kind, value in evidence:
        if kind == "email":
            attributes = {"emailAddresses": [{"type": "official", "address": value}]}
        else:
            attributes = {"identifiers": [{"type": kind, "identifier": value}]}
        response = await client.post(
            MATCH_SEARCH,
            auth=(credentials["match-username"], credentials["match-password"]),
            json={"sorAttributes": attributes},
        )
        if response.status_code == 404:
            continue
        if response.status_code != 200:
            raise ValueError("COmanage Match could not resolve the identity unambiguously")
        references.add(str(UUID(response.json()["referenceId"])))
    if len(references) != 1:
        raise ValueError("COmanage Match did not return one consistent Reference ID")
    reference = references.pop()
    response = await client.get(
        f"{REGISTRY_PEOPLE}/{reference}",
        auth=(credentials["registry-username"], credentials["registry-password"]),
    )
    response.raise_for_status()
    return account_from_registry(
        response.json(), reference, [value for kind, value in evidence if kind == "eppn"]
    )
