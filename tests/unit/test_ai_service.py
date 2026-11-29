"""Unit tests for Jirani AI service."""

from backend.services.ai_service import AIService
from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord


class TestDetectZones:
    """Tests for detecting zones and network nodes."""

    def test_detects_explicit_zone(self):
        result = AIService.detect_zones("What is happening in Zone B?")
        assert result == ["Zone B"]

    def test_detects_individual_node(self):
        result = AIService.detect_zones("Check Node B2")
        assert result == ["Zone B"]

    def test_detects_multiple_nodes(self):
        result = AIService.detect_zones(
            "Compare Node A1 and Node C2"
        )
        assert result == ["Zone A", "Zone C"]

    def test_detects_node_without_node_prefix(self):
        result = AIService.detect_zones("Check B2")
        assert result == ["Zone B"]

    def test_defaults_to_all_zones(self):
        result = AIService.detect_zones("Show network status")
        assert result == [
            "Zone A",
            "Zone B",
            "Zone C",
            "Zone D",
            "Zone E",
        ]

    def test_detection_is_case_insensitive(self):
        result = AIService.detect_zones("check NODE D1")
        assert result == ["Zone D"]

class TestBuildContextTelemetry:
    """Tests that context includes the latest telemetry for each node."""

    def test_includes_latest_telemetry_for_each_node(self, db_session):
        from datetime import datetime

        nodes = [
            NetworkNode(
                name=f"Node B{i}",
                zone="Zone B",
                is_active=True,
                created_at=datetime.fromisoformat("2026-11-28T09:00:00+00:00"),
            )
            for i in range(1, 4)
        ]

        db_session.add_all(nodes)
        db_session.flush()

        records = [
            # Older record for B1
            TelemetryRecord(
                node_id=nodes[0].id,
                recorded_at=datetime.fromisoformat("2026-11-28T10:00:00+00:00"),
                latency_ms=50,
                packet_loss_pct=1,
                throughput_mbps=20,
                is_up=True,
            ),
            # Latest record for B1
            TelemetryRecord(
                node_id=nodes[0].id,
                recorded_at=datetime.fromisoformat("2026-11-28T11:00:00+00:00"),
                latency_ms=40,
                packet_loss_pct=0,
                throughput_mbps=25,
                is_up=True,
            ),
            TelemetryRecord(
                node_id=nodes[1].id,
                recorded_at=datetime.fromisoformat("2026-11-28T10:30:00+00:00"),
                latency_ms=60,
                packet_loss_pct=2,
                throughput_mbps=18,
                is_up=True,
            ),
            TelemetryRecord(
                node_id=nodes[2].id,
                recorded_at=datetime.fromisoformat("2026-11-28T10:45:00+00:00"),
                latency_ms=70,
                packet_loss_pct=3,
                throughput_mbps=15,
                is_up=False,
            ),
        ]

        db_session.add_all(records)
        db_session.commit()

        context = AIService().build_context(
            "What is happening in Zone B?",
            "admin",
            db_session,
        )

        telemetry = context["telemetry"]

        assert len(telemetry) == 3

        node_names = {record["node"] for record in telemetry}
        assert node_names == {"Node B1", "Node B2", "Node B3"}

        b1_record = next(
            record for record in telemetry
            if record["node"] == "Node B1"
        )
        assert b1_record["recorded_at"] == "2026-11-28 11:00:00+00:00"