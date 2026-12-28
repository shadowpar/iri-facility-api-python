"""Brookhaven facility and site metadata."""

from datetime import UTC, datetime

from app.routers.facility.facility_adapter import FacilityAdapter
from app.routers.facility.models import Facility, Site


FACILITY_ID = "bnl"
SCDF_SITE_ID = "scdf"
HOME_RESOURCE_ID = "sdcc-home"
CATALOG_LAST_MODIFIED = datetime(2026, 12, 28, tzinfo=UTC)


class BNLFacilityAdapter(FacilityAdapter):
    async def get_facility(self, modified_since=None):
        facility = Facility(
            id=FACILITY_ID,
            last_modified=CATALOG_LAST_MODIFIED,
            name="Brookhaven National Laboratory",
            short_name="BNL",
            site_ids=[SCDF_SITE_ID],
        )
        return next(iter(Facility.find([facility], modified_since=modified_since)), None)

    async def list_sites(self, modified_since=None, name=None, offset=None, limit=None, short_name=None):
        site = Site(
            id=SCDF_SITE_ID,
            last_modified=CATALOG_LAST_MODIFIED,
            name="Scientific Computing & Data Facility",
            short_name="SCDF",
            operating_organization="Brookhaven National Laboratory",
            resource_ids=[HOME_RESOURCE_ID],
        )
        sites = Site.find([site], name=name, modified_since=modified_since, short_name=short_name)
        start = offset or 0
        end = None if limit is None else start + limit
        return sites[start:end]

    async def get_site(self, site_id, modified_since=None):
        if site_id != SCDF_SITE_ID:
            return None
        return next(iter(await self.list_sites(modified_since=modified_since)), None)
