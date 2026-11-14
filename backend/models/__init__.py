"""
backend/models/__init__.py
──────────────────────────
ORM model package.  Import individual model modules here so that
database.init_db() can register all tables by importing this package.

Models are added incrementally as each milestone is implemented.
Milestone 1: seed_meta only.
"""

from backend.models import seed_meta  # noqa: F401
