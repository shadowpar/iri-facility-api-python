"""Public inventory for the Brookhaven home directory pilot."""

from app.routers.status.facility_adapter import FacilityAdapter
from app.routers.status.models import Resource, ResourceType, Status, StorageOperation

from .facility import CATALOG_LAST_MODIFIED, HOME_RESOURCE_ID, SCDF_SITE_ID


class BNLStatusAdapter(FacilityAdapter):
    async def get_resources(
        self, offset, limit, name=None, description=None, group=None,
        modified_since=None, resource_type=None, current_status=None,
        capability=None, site_id=None,
    ):
        resource = await self.get_resource(HOME_RESOURCE_ID)
        resources = Resource.find(
            [resource], name=name, description=description, group=group,
            modified_since=modified_since, resource_type=resource_type,
            current_status=current_status, capability=capability, site_id=site_id,
        )
        return resources[offset:offset + limit]

    async def get_resource(self, id_):
        if id_ != HOME_RESOURCE_ID:
            return None
        return Resource(
            id=HOME_RESOURCE_ID,
            last_modified=CATALOG_LAST_MODIFIED,
            site_id=SCDF_SITE_ID,
            name="SCDF Home Directories",
            description="Home directories accessible through the SDCC SFTP service.",
            resource_type=ResourceType.storage_filesystem,
            current_status=Status.unknown,
            storage_operations=[
                StorageOperation.resolve_storage_locations,
                StorageOperation.get_storage_access_endpoints,
            ],
        )

    async def get_resources_for_endpoint(self, endpoint):
        return []

    async def get_events(self, offset, limit, **filters):
        return []

    async def get_event(self, id_):
        return None

    async def get_incidents(self, offset, limit, **filters):
        return []

    async def get_incident(self, id_):
        return None
