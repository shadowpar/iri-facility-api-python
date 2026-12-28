"""Authenticated discovery of SDCC home directories."""

import asyncio
import os
import ssl
from urllib.parse import quote

from fastapi import HTTPException
import ldap3
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars

from app.routers.storage.facility_adapter import FacilityAdapter
from app.routers.storage.models import AccessCapability, AccessEndpoint, AccessPermissions, AccessProtocol, LogicalName, StorageInstance, StorageIntent

from .facility import HOME_RESOURCE_ID
from .globus_auth import GlobusAuthMixin


LDAP_BASE = "cn=users,cn=accounts,dc=sdcc,dc=bnl,dc=gov"
LDAP_CA_FILE = "/etc/iri/ldap/idm-ca.pem"
HOME_SFTP_ID = "sdcc-home-sftp"
SFTP_HOST = "sftp.sdcc.bnl.gov"


def lookup_home_directory(username: str) -> str | None:
    host = os.environ.get("IRI_SDCC_LDAP_HOST", "").strip()
    if not host:
        raise HTTPException(503, "SDCC directory lookup is not configured")
    server = ldap3.Server(
        host, port=636, use_ssl=True, connect_timeout=5,
        tls=ldap3.Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=LDAP_CA_FILE),
    )
    try:
        with ldap3.Connection(
            server, authentication=ldap3.ANONYMOUS, auto_bind=True,
            auto_referrals=False, receive_timeout=8, raise_exceptions=True,
        ) as conn:
            conn.search(
                LDAP_BASE, f"(uid={escape_filter_chars(username)})",
                attributes=["homeDirectory"], size_limit=2, time_limit=5,
            )
            if len(conn.entries) != 1:
                return None
            paths = conn.entries[0].entry_attributes_as_dict.get("homeDirectory", [])
    except (LDAPException, OSError):
        raise HTTPException(503, "SDCC directory lookup is unavailable") from None
    if len(paths) == 1 and isinstance(paths[0], str) and paths[0].startswith("/"):
        return paths[0]
    return None


class BNLStorageAdapter(GlobusAuthMixin, FacilityAdapter):
    async def get_locations(self, resource, user, logicalpath, project, allocation, intent):
        if resource.id != HOME_RESOURCE_ID:
            raise HTTPException(404, "Storage resource not found")
        if (
            logicalpath not in (None, LogicalName.home)
            or project is not None
            or allocation is not None
            or intent in (StorageIntent.long_term_storage, StorageIntent.write)
        ):
            return []
        if not user.username:
            raise HTTPException(403, "No SDCC username was resolved")
        home = await asyncio.to_thread(lookup_home_directory, user.username)
        if home is None:
            raise HTTPException(404, "No SDCC home directory was found")
        return [StorageInstance(
            logical_name=LogicalName.home,
            path=home,
            # This pilot discovers paths without granting file operations via IRI.
            access=AccessPermissions(read=False, write=False, execute=False),
        )]

    async def get_access_endpoints(self, resource, user, protocol, endpoint_id):
        if resource.id != HOME_RESOURCE_ID:
            raise HTTPException(404, "Storage resource not found")
        if protocol not in (None, AccessProtocol.sftp) or endpoint_id not in (None, HOME_SFTP_ID):
            return []
        if not user.username:
            raise HTTPException(403, "No SDCC username was resolved")
        return [AccessEndpoint(
            id=HOME_SFTP_ID,
            resource_id=resource.id,
            protocol=AccessProtocol.sftp,
            display_name="SCDF Home Directory SFTP",
            description="Connect with your registered SDCC SSH key. The SFTP session starts in your home directory.",
            auth_type="ssh-key",
            capabilities=[AccessCapability.list, AccessCapability.read, AccessCapability.transfer],
            uri=f"sftp://{quote(user.username, safe='')}@{SFTP_HOST}",
            username=user.username,
        )]
