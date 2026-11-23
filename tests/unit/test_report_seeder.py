"""Tests for demonstration report seeding."""

from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord
from backend.seed.seeder import reset as reset_database
from backend.models.correlation_record import CorrelationRecord
from backend.models.resident import Resident
from backend.models.resident_report import ResidentReport
from backend.seed.seeder import run as seed_run
from backend.seed.resident_seeder import seed_residents
from backend.seed.report_seeder import seed_demo_reports


def prepare_seed_data(db_session):
    seed_run(db_session)
    seed_residents(db_session)


def test_seed_demo_reports_creates_reports_and_assessments(db_session):
    prepare_seed_data(db_session)

    reports = seed_demo_reports(db_session)
    db_session.commit()

    assert len(reports) == 5

    assert db_session.query(ResidentReport).count() == 5
    assert db_session.query(CorrelationRecord).count() == 5

    for report in reports:
        assessment = (
            db_session.query(CorrelationRecord)
            .filter(CorrelationRecord.report_id == report.id)
            .first()
        )

        assert assessment is not None
        assert assessment.assessment_type == "initial"
        assert assessment.outcome in {
            "CORROBORATED",
            "UNVERIFIED",
            "BLIND_SPOT",
        }


def test_seed_demo_reports_is_idempotent(db_session):
    prepare_seed_data(db_session)

    first_run = seed_demo_reports(db_session)
    db_session.commit()

    second_run = seed_demo_reports(db_session)
    db_session.commit()

    assert len(first_run) == 5
    assert len(second_run) == 5

    assert db_session.query(ResidentReport).count() == 5
    assert db_session.query(CorrelationRecord).count() == 5

def test_database_reset_clears_report_data_and_preserves_network_seed(
    db_session,
):
    prepare_seed_data(db_session)

    seed_demo_reports(db_session)
    db_session.commit()

    reset_database(db_session)

    assert db_session.query(CorrelationRecord).count() == 0
    assert db_session.query(ResidentReport).count() == 0
    assert db_session.query(Resident).count() == 0

    assert db_session.query(NetworkNode).count() > 0
    assert db_session.query(TelemetryRecord).count() > 0