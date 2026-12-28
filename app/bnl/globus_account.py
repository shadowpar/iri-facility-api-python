"""Account endpoints for the Brookhaven Globus pilot."""

from fastapi import HTTPException

from app.routers.account.facility_adapter import FacilityAdapter
from .globus_auth import GlobusAuthMixin


class GlobusAccountAdapter(GlobusAuthMixin, FacilityAdapter):
    async def get_capabilities(self, name=None, modified_since=None, offset=0, limit=1000):
        raise HTTPException(501, "Capabilities are not available in the Globus pilot")

    async def get_projects(self, user):
        raise HTTPException(501, "Projects are not available in the Globus pilot")

    async def get_project_allocations(self, project, user):
        raise HTTPException(501, "Project allocations are not available in the Globus pilot")

    async def get_user_allocations(self, user, project_allocation):
        raise HTTPException(501, "User allocations are not available in the Globus pilot")
