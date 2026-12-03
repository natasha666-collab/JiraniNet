
"""Shared anomaly detection service for JiraniNet."""

from datetime import datetime, timedelta, timezone
from statistics import mean, stdev
from typing import Optional
from zoneinfo import ZoneInfo

from backend.config import (
    ANOMALY_MULTIPLIER,
    ANOMALY_PACKET_LOSS_ABSOLUTE,
    ANOMALY_MIN_BASELINE_SAMPLES,
    BASELINE_LOOKBACK_DAYS,
    BASELINE_HOUR_BAND_MINUTES,
    COMMUNITY_TIMEZONE,
    CORRELATION_WINDOW_MINUTES,
)
from backend.models.telemetry_record import TelemetryRecord


ANOMALY = "ANOMALY"
NORMAL = "NORMAL"
INSUFFICIENT_DATA = "INSUFFICIENT_DATA"

# Numeric representation of the "uptime" metric. Alert.current_value and
# Alert.threshold are Float columns (DOUBLE PRECISION on PostgreSQL), so the
# uptime metric reports 1.0 for UP and 0.0 for DOWN instead of a Boolean.
# The threshold is the expected value (UP). Telemetry is_up stays Boolean.
UPTIME_UP = 1.0
UPTIME_DOWN = 0.0


def evaluate_metric(
    metric: str,
    current_value: Optional[float],
    baseline_mean: Optional[float],
    baseline_std: Optional[float],
    sample_count: int,
    is_up: bool = True,
) -> dict:
    """
    Evaluate one network metric against its historical baseline.

    Returns ANOMALY, NORMAL, or INSUFFICIENT_DATA.
    """

    # A node being down is an anomaly independently of numeric baselines.
    if metric == "uptime":
        if not is_up:
            return {
                "status": ANOMALY,
                "metric": metric,
                "current_value": UPTIME_DOWN,
                "threshold": UPTIME_UP,
                "reason": "Network node is DOWN.",
                "baseline_samples": sample_count,
            }

        return {
            "status": NORMAL,
            "metric": metric,
            "current_value": UPTIME_UP,
            "threshold": UPTIME_UP,
            "reason": "Network node is UP.",
            "baseline_samples": sample_count,
        }

    # Validate the metric name.
    if metric not in {
        "latency_ms",
        "packet_loss_pct",
        "throughput_mbps",
    }:
        raise ValueError(f"Unsupported metric: {metric}")

    # Check whether enough baseline data is available.
    if (
        sample_count < ANOMALY_MIN_BASELINE_SAMPLES
        or current_value is None
        or baseline_mean is None
        or baseline_std is None
    ):
        return {
            "status": INSUFFICIENT_DATA,
            "metric": metric,
            "current_value": current_value,
            "threshold": None,
            "reason": "Insufficient baseline or measurement data.",
            "baseline_samples": sample_count,
        }

    if baseline_std < 0:
        raise ValueError("Baseline standard deviation cannot be negative.")

    multiplier = ANOMALY_MULTIPLIER

    # Higher latency indicates an anomaly.
    if metric == "latency_ms":
        threshold = baseline_mean + multiplier * baseline_std
        is_anomaly = current_value > threshold
        reason = (
            "Latency exceeds the upper baseline threshold."
            if is_anomaly
            else "Latency is within the expected range."
        )

    # Higher packet loss indicates an anomaly.
    elif metric == "packet_loss_pct":
        statistical_threshold = baseline_mean + multiplier * baseline_std
        threshold = min(
            statistical_threshold,
            ANOMALY_PACKET_LOSS_ABSOLUTE,
        )
        is_anomaly = (
            current_value > statistical_threshold
            or current_value > ANOMALY_PACKET_LOSS_ABSOLUTE
        )
        reason = (
            "Packet loss exceeds an anomaly threshold."
            if is_anomaly
            else "Packet loss is within the expected range."
        )

    # Lower throughput indicates an anomaly.
    else:
        threshold = baseline_mean - multiplier * baseline_std
        is_anomaly = current_value < threshold
        reason = (
            "Throughput falls below the lower baseline threshold."
            if is_anomaly
            else "Throughput is within the expected range."
        )

    return {
        "status": ANOMALY if is_anomaly else NORMAL,
        "metric": metric,
        "current_value": current_value,
        "threshold": round(threshold, 4),
        "reason": reason,
        "baseline_samples": sample_count,
    }


def calculate_baseline(
    db,
    node_id: int,
    metric: str,
    incident_at: datetime,
) -> dict:
    """
    Calculate historical baseline statistics for one node and metric.

    Uses the previous seven days, selecting observations within
    the configured same-hour time band in the community timezone.

    Only observations before the incident window are considered.
    """

    metric_columns = {
        "latency_ms": TelemetryRecord.latency_ms,
        "packet_loss_pct": TelemetryRecord.packet_loss_pct,
        "throughput_mbps": TelemetryRecord.throughput_mbps,
    }

    if metric not in metric_columns:
        raise ValueError(f"Unsupported baseline metric: {metric}")

    if incident_at.tzinfo is None or incident_at.utcoffset() is None:
        raise ValueError("incident_at must be timezone-aware.")

    # Convert the incident time to UTC for database comparisons.
    incident_utc = incident_at.astimezone(timezone.utc)

    # Exclude observations from the incident window and later.
    cutoff = incident_utc - timedelta(
        minutes=CORRELATION_WINDOW_MINUTES
    )

    lookback_start = cutoff - timedelta(
        days=BASELINE_LOOKBACK_DAYS
    )

    # Retrieve this node's historical observations.
    records = (
        db.query(TelemetryRecord)
        .filter(
            TelemetryRecord.node_id == node_id,
            TelemetryRecord.recorded_at >= lookback_start.isoformat(),
            TelemetryRecord.recorded_at < cutoff.isoformat(),
        )
        .all()
    )

    community_tz = ZoneInfo(COMMUNITY_TIMEZONE)
    incident_local = incident_utc.astimezone(community_tz)

    incident_minutes = (
        incident_local.hour * 60
        + incident_local.minute
    )

    values = []

    for record in records:
        # Ignore observations collected while the node was down.
        if not record.is_up:
            continue

        value = getattr(record, metric_columns[metric].key)

        if value is None:
            continue

        recorded_at = datetime.fromisoformat(record.recorded_at)

        if recorded_at.tzinfo is None:
            raise ValueError(
                "Telemetry timestamps must be timezone-aware."
            )

        recorded_local = recorded_at.astimezone(community_tz)

        recorded_minutes = (
            recorded_local.hour * 60
            + recorded_local.minute
        )

        # Calculate circular time-of-day difference.
        difference = abs(recorded_minutes - incident_minutes)
        difference = min(difference, 1440 - difference)

        if difference <= BASELINE_HOUR_BAND_MINUTES:
            values.append(float(value))

    sample_count = len(values)

    if sample_count < ANOMALY_MIN_BASELINE_SAMPLES:
        return {
            "mean": None,
            "std": None,
            "sample_count": sample_count,
            "status": INSUFFICIENT_DATA,
        }

    return {
        "mean": mean(values),
        "std": stdev(values),
        "sample_count": sample_count,
        "status": NORMAL,
    }


def evaluate_telemetry_record(db, record) -> dict:
    """
    Evaluate a live telemetry record against its historical baselines.

    Each numeric metric is evaluated independently. Uptime is
    evaluated separately because a node being DOWN is an anomaly
    even when numeric measurements are unavailable.
    """

    # Only evaluate records generated by the live simulator.
    if not record.scenario or not record.scenario.startswith("live_"):
        raise ValueError(
            "Only live telemetry records can be evaluated as incidents."
        )

    incident_at = datetime.fromisoformat(record.recorded_at)

    if incident_at.tzinfo is None or incident_at.utcoffset() is None:
        raise ValueError(
            "Telemetry record timestamp must be timezone-aware."
        )

    # Evaluate uptime independently of numeric baselines.
    results = {
        "uptime": evaluate_metric(
            metric="uptime",
            current_value=None,
            baseline_mean=None,
            baseline_std=None,
            sample_count=0,
            is_up=record.is_up,
        )
    }

    # Evaluate each numeric metric using its own historical baseline.
    numeric_metrics = (
        "latency_ms",
        "packet_loss_pct",
        "throughput_mbps",
    )

    for metric in numeric_metrics:
        baseline = calculate_baseline(
            db=db,
            node_id=record.node_id,
            metric=metric,
            incident_at=incident_at,
        )

        current_value = getattr(record, metric)

        evaluation = evaluate_metric(
            metric=metric,
            current_value=current_value,
            baseline_mean=baseline["mean"],
            baseline_std=baseline["std"],
            sample_count=baseline["sample_count"],
            is_up=record.is_up,
        )

        # Include baseline information to make results explainable.
        evaluation["baseline_mean"] = baseline["mean"]
        evaluation["baseline_std"] = baseline["std"]

        results[metric] = evaluation

    return {
        "node_id": record.node_id,
        "recorded_at": record.recorded_at,
        "scenario": record.scenario,
        "metrics": results,
    }
