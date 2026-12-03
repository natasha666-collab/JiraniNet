"""
backend/config.py
─────────────────
Central configuration for JiraniNet.

All values are read from environment variables (with sensible defaults).
Load a .env file by calling load_dotenv() before importing this module,
or rely on the application entry point (main.py) to do so.

No secrets are hardcoded here.  Tokens and API keys must be supplied
through the environment or a .env file that is excluded from version control.
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

# ── Database ──────────────────────────────────────────────────────────────────
DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./jiraninet.db")

# ── Demo authentication tokens ────────────────────────────────────────────────
# WARNING: These are demo-only tokens.  They are not suitable for production.
# In production, replace the entire auth system with JWT or OAuth2.
ADMIN_TOKEN: str = os.getenv("JIRANINET_ADMIN_TOKEN", "")
RESIDENT_TOKEN: str = os.getenv("JIRANINET_RESIDENT_TOKEN", "")

if not ADMIN_TOKEN:
    logger.warning(
        "JIRANINET_ADMIN_TOKEN is not set.  "
        "The admin demo token will be empty and authentication will fail."
    )
if not RESIDENT_TOKEN:
    logger.warning(
        "JIRANINET_RESIDENT_TOKEN is not set.  "
        "The resident demo token will be empty and authentication will fail."
    )

# ── Browser sessions (signed, expiring session tokens) ────────────────────────
# The login pages exchange a master token for a signed session token, so the
# master token is never stored in the browser. See backend/auth/session_tokens.py.
#
# JIRANINET_SESSION_SECRET signs the session tokens: at least 32 random
# characters, never a master token. Changing it signs every browser out.
# It is REQUIRED when JIRANINET_REQUIRE_SESSION_SECRET=1 or when running on
# Render (Render sets RENDER=true for every service). Without it there, browser
# sign-in is disabled (HTTP 503); master tokens still work for API clients.
# In local development only, a key derived from two strong master tokens is
# used when the secret is unset.
SESSION_SECRET: str = os.getenv("JIRANINET_SESSION_SECRET", "").strip()
SESSION_SECRET_MIN_LENGTH: int = 32
DERIVED_KEY_MIN_TOKEN_LENGTH: int = 16
REQUIRE_SESSION_SECRET: bool = (
    os.getenv("JIRANINET_REQUIRE_SESSION_SECRET", "").strip().lower() in {"1", "true", "yes"}
    or os.getenv("RENDER", "").strip().lower() == "true"
)
SESSION_TTL_HOURS: int = int(os.getenv("JIRANINET_SESSION_TTL_HOURS", "12"))
REMEMBER_TTL_DAYS: int = int(os.getenv("JIRANINET_REMEMBER_TTL_DAYS", "7"))

# ── AI provider ───────────────────────────────────────────────────────────────
AI_PROVIDER: str = os.getenv("AI_PROVIDER", "mock").lower()
AI_API_KEY: str = os.getenv("JIRANINET_AI_API_KEY", "")
AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4o-mini")
AI_TIMEOUT_SECONDS: int = int(os.getenv("AI_TIMEOUT_SECONDS", "30"))
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

if AI_PROVIDER == "openai" and not AI_API_KEY:
    logger.warning(
        "AI_PROVIDER is set to 'openai' but JIRANINET_AI_API_KEY is not set.  "
        "Falling back to MockAIProvider."
    )
    AI_PROVIDER = "mock"

if AI_PROVIDER == "gemini" and not GEMINI_API_KEY:
    logger.warning(
        "AI_PROVIDER is set to 'gemini' but GEMINI_API_KEY is not set. "
        "Falling back to MockAIProvider."
    )
    AI_PROVIDER = "mock"

# ── Simulation ────────────────────────────────────────────────────────────────
SIMULATION_INTERVAL_SECONDS: int = int(os.getenv("SIMULATION_INTERVAL_SECONDS", "60"))

# ── Seeding ───────────────────────────────────────────────────────────────────
# Increment SEED_VERSION when the seed schema changes to force a full reseed.
SEED_VERSION = os.getenv("SEED_VERSION", "1.2")
# Seed interval in minutes (5-minute intervals → 26,208 records for 13 nodes over 7 days)
SEED_INTERVAL_MINUTES: int = int(os.getenv("SEED_INTERVAL_MINUTES", "5"))
SEED_LOOKBACK_DAYS: int = int(os.getenv("SEED_LOOKBACK_DAYS", "7"))
SEED_RANDOM_SEED: int = int(os.getenv("SEED_RANDOM_SEED", "42"))

# ── Anomaly detection thresholds (all configurable) ───────────────────────────
ANOMALY_MULTIPLIER: float = float(os.getenv("ANOMALY_MULTIPLIER", "2.0"))
ANOMALY_PACKET_LOSS_ABSOLUTE: float = float(os.getenv("ANOMALY_PACKET_LOSS_ABSOLUTE", "10.0"))
ANOMALY_MIN_BASELINE_SAMPLES: int = int(os.getenv("ANOMALY_MIN_BASELINE_SAMPLES", "5"))
CORRELATION_WINDOW_MINUTES: int = int(os.getenv("CORRELATION_WINDOW_MINUTES", "15"))
BASELINE_LOOKBACK_DAYS: int = int(os.getenv("BASELINE_LOOKBACK_DAYS", "7"))
BASELINE_HOUR_BAND_MINUTES: int = int(os.getenv("BASELINE_HOUR_BAND_MINUTES", "30"))

# ── Timezone ──────────────────────────────────────────────────────────────────
COMMUNITY_TIMEZONE: str = os.getenv("COMMUNITY_TIMEZONE", "Africa/Nairobi")

# ── Node Downtime scenario — affected nodes (configurable) ────────────────────
NODE_DOWNTIME_TARGETS: list[str] = [
    n.strip()
    for n in os.getenv("NODE_DOWNTIME_TARGETS", "Node B2,Node D1").split(",")
    if n.strip()
]

# ── Per-node baseline parameters used by the seeder and simulation ────────────
# Format: { node_name: { metric: (mean, std) } }
# These define what "normal" looks like for each node.
NODE_BASELINE_PARAMS: dict = {
    # Zone A
    "Node A1": {"latency_ms": (28.0, 4.0), "packet_loss_pct": (0.8, 0.4), "throughput_mbps": (95.0, 8.0)},
    "Node A2": {"latency_ms": (32.0, 5.0), "packet_loss_pct": (1.0, 0.5), "throughput_mbps": (88.0, 10.0)},
    "Node A3": {"latency_ms": (25.0, 3.5), "packet_loss_pct": (0.6, 0.3), "throughput_mbps": (105.0, 7.0)},
    # Zone B
    "Node B1": {"latency_ms": (35.0, 6.0), "packet_loss_pct": (1.2, 0.6), "throughput_mbps": (82.0, 12.0)},
    "Node B2": {"latency_ms": (30.0, 4.5), "packet_loss_pct": (0.9, 0.4), "throughput_mbps": (91.0, 9.0)},
    "Node B3": {"latency_ms": (27.0, 3.0), "packet_loss_pct": (0.7, 0.3), "throughput_mbps": (98.0, 8.0)},
    # Zone C
    "Node C1": {"latency_ms": (40.0, 7.0), "packet_loss_pct": (1.5, 0.7), "throughput_mbps": (78.0, 14.0)},
    "Node C2": {"latency_ms": (38.0, 6.5), "packet_loss_pct": (1.3, 0.6), "throughput_mbps": (80.0, 11.0)},
    "Node C3": {"latency_ms": (33.0, 5.5), "packet_loss_pct": (1.1, 0.5), "throughput_mbps": (87.0, 10.0)},
    # Zone D
    "Node D1": {"latency_ms": (45.0, 8.0), "packet_loss_pct": (1.8, 0.8), "throughput_mbps": (72.0, 15.0)},
    "Node D2": {"latency_ms": (42.0, 7.5), "packet_loss_pct": (1.6, 0.7), "throughput_mbps": (75.0, 13.0)},
    # Zone E
    "Node E1": {"latency_ms": (29.0, 4.0), "packet_loss_pct": (0.9, 0.4), "throughput_mbps": (93.0, 9.0)},
    "Node E2": {"latency_ms": (31.0, 4.5), "packet_loss_pct": (1.0, 0.5), "throughput_mbps": (90.0, 10.0)},
}

# ── Zone → node mapping (derived from NODE_BASELINE_PARAMS keys) ──────────────
ZONE_NODES: dict[str, list[str]] = {
    "Zone A": ["Node A1", "Node A2", "Node A3"],
    "Zone B": ["Node B1", "Node B2", "Node B3"],
    "Zone C": ["Node C1", "Node C2", "Node C3"],
    "Zone D": ["Node D1", "Node D2"],
    "Zone E": ["Node E1", "Node E2"],
}

VALID_ZONES: list[str] = list(ZONE_NODES.keys())
VALID_ISSUE_TYPES: list[str] = [
    "slow_connection",
    "intermittent_connection",
    "no_signal",
    "other",
]
