"""
ORM model package.

Import individual model modules here so that
database.init_db() can register all tables.
"""

from backend.models import seed_meta  # noqa: F401
from backend.models import network_node  # noqa: F401
from backend.models import telemetry_record  # noqa: F401
from backend.models import alert  # noqa: F401