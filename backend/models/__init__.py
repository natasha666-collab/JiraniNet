"""
ORM model package.

Import individual model modules here so that database.init_db()
can register all tables.
"""

from backend.models import seed_meta  # noqa: F401
from backend.models import network_node  # noqa: F401
from backend.models import telemetry_record  # noqa: F401
from backend.models import alert  # noqa: F401

# Milestone 3: Resident reports and correlation.
from backend.models import resident  # noqa: F401
from backend.models import resident_report  # noqa: F401
from backend.models import correlation_record  # noqa: F401

# Milestone 4: Jirani AI conversations and messages.
from backend.models import ai_conversation  # noqa: F401
from backend.models import ai_message  # noqa: F401