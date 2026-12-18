"""Member 4: persistence extension for the admin workflows added at integration.

Kept in its own file so Member 1's repositories.py is not edited (Open/Closed).
"""
from .repositories import SqliteVehicleRepository


class SqliteVehicleAdminRepository(SqliteVehicleRepository):
    """Adds the queries the vehicle-verification workflow needs."""

    def by_status(self, status: str):
        return self._find("active=1 AND status=?", status)
