"""Baseline: the existing nine-table JiraniNet schema (Phase 1).

Matches the SQLAlchemy models in backend/models exactly (columns, nullability,
foreign keys, unique constraints and named indexes). Timestamps remain ISO-8601
TEXT (Phase 1). On PostgreSQL those timestamp columns use the "C" collation so
string comparison and ordering are byte-wise, matching SQLite.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-02
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"

    # Text for ISO-8601 timestamps; byte-order ("C") collation on PostgreSQL.
    ts = sa.Text(collation="C") if is_pg else sa.Text()
    ts_string = sa.String(collation="C") if is_pg else sa.String()

    op.create_table(
        "seed_meta",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("seed_version", sa.String(), nullable=False),
        sa.Column("seeded_at", ts_string, nullable=False),
        sa.Column("record_counts", sa.String(), nullable=False),
    )

    op.create_table(
        "network_nodes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("zone", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", ts, nullable=False),
    )
    op.create_index("ix_network_nodes_zone", "network_nodes", ["zone"])

    op.create_table(
        "telemetry_records",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("node_id", sa.Integer(), sa.ForeignKey("network_nodes.id"), nullable=False),
        sa.Column("recorded_at", ts, nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("packet_loss_pct", sa.Float(), nullable=True),
        sa.Column("throughput_mbps", sa.Float(), nullable=True),
        sa.Column("is_up", sa.Boolean(), nullable=False),
        sa.Column("scenario", sa.Text(), nullable=True),
    )
    op.create_index("ix_telemetry_node_recorded", "telemetry_records", ["node_id", "recorded_at"])
    op.create_index("ix_telemetry_recorded_at", "telemetry_records", ["recorded_at"])

    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("node_id", sa.Integer(), sa.ForeignKey("network_nodes.id"), nullable=False),
        sa.Column("metric", sa.Text(), nullable=False),
        sa.Column("current_value", sa.Float(), nullable=True),
        sa.Column("threshold", sa.Float(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("first_detected_at", ts, nullable=False),
        sa.Column("last_detected_at", ts, nullable=False),
        sa.Column("resolved_at", ts, nullable=True),
    )
    op.create_index("ix_alerts_node_metric_status", "alerts", ["node_id", "metric", "status"])
    op.create_index("ix_alerts_status", "alerts", ["status"])

    op.create_table(
        "residents",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("resident_session_id", sa.Text(), nullable=False, unique=True),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("created_at", ts, nullable=False),
    )
    op.create_index("ix_residents_session_id", "residents", ["resident_session_id"])

    op.create_table(
        "resident_reports",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("resident_id", sa.Integer(), sa.ForeignKey("residents.id"), nullable=False),
        sa.Column("zone", sa.Text(), nullable=False),
        sa.Column("issue_type", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("occurred_at", ts, nullable=False),
        sa.Column("submitted_at", ts, nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False, unique=True),
    )
    op.create_index("ix_resident_reports_resident_id", "resident_reports", ["resident_id"])
    op.create_index("ix_resident_reports_zone", "resident_reports", ["zone"])
    op.create_index("ix_resident_reports_occurred_at", "resident_reports", ["occurred_at"])

    op.create_table(
        "correlation_records",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("resident_reports.id"), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("window_start", ts, nullable=False),
        sa.Column("window_end", ts, nullable=False),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column("assessment_type", sa.Text(), nullable=False),
        sa.Column("assessed_at", ts, nullable=False),
    )
    op.create_index("ix_correlation_records_report_id", "correlation_records", ["report_id"])
    op.create_index("ix_correlation_records_report_assessed", "correlation_records", ["report_id", "assessed_at"])
    op.create_index("ix_correlation_records_outcome", "correlation_records", ["outcome"])

    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("created_at", ts, nullable=False),
        sa.Column("updated_at", ts, nullable=False),
    )
    op.create_index("ix_ai_conversations_user_role", "ai_conversations", ["user_id", "role"])

    op.create_table(
        "ai_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("ai_conversations.id"), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("context_references", sa.Text(), nullable=True),
        sa.Column("created_at", ts, nullable=False),
    )
    op.create_index("ix_ai_messages_conversation_id", "ai_messages", ["conversation_id"])


def downgrade() -> None:
    # Dropping the baseline removes all data. Run only on a disposable database.
    for table in (
        "ai_messages",
        "ai_conversations",
        "correlation_records",
        "resident_reports",
        "residents",
        "alerts",
        "telemetry_records",
        "network_nodes",
        "seed_meta",
    ):
        op.drop_table(table)
