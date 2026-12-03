"""Jirani AI service: grounded context retrieval and conversation handling."""

import json
import logging
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.models.alert import Alert
from backend.models.ai_conversation import AIConversation
from backend.models.ai_message import AIMessage
from backend.models.correlation_record import CorrelationRecord
from backend.models.network_node import NetworkNode
from backend.models.resident import Resident
from backend.models.resident_report import ResidentReport
from backend.models.telemetry_record import TelemetryRecord
from backend.services.providers.base import AIProviderError
from backend.services.providers.factory import get_ai_provider
from backend.services.resident_identity import get_or_create_live_resident

logger = logging.getLogger(__name__)

MAX_HISTORY_MESSAGES = 20
MAX_CONTEXT_RECORDS = 10


class AIService:
    """Builds grounded JiraniNet context and manages AI conversations."""

    def __init__(self, provider=None):
        self.provider = provider or get_ai_provider()

    @staticmethod
    def detect_zones(question: str) -> list[str]:
        """Detect explicitly mentioned zones or network nodes."""

        detected = set()

        # Detect explicitly mentioned zones.
        for letter in "ABCDE":
            pattern = rf"\b(?:zone\s+{letter}|{letter}\s+zone)\b"

            if re.search(pattern, question, re.IGNORECASE):
                detected.add(f"Zone {letter}")

        # Detect valid node names, with or without the word "Node".
        node_pattern = r"\b(?:node\s*)?([A-C][1-3]|D[1-2]|E[1-2])\b"

        for match in re.finditer(node_pattern, question, re.IGNORECASE):
            node_name = match.group(1).upper()
            detected.add(f"Zone {node_name[0]}")

        # If no zone or node is specified, include all zones.
        return sorted(detected) if detected else [
            f"Zone {letter}" for letter in "ABCDE"
    ]
    def build_context(self, question: str, role: str, db: Session) -> dict:
        """Retrieve recent records relevant to the question."""
        zones = self.detect_zones(question)

        nodes = (
            db.query(NetworkNode)
            .filter(NetworkNode.zone.in_(zones))
            .all()
        )

        node_ids = [node.id for node in nodes]
        node_names = {node.id: node.name for node in nodes}

        alerts = []
        correlations = []
        telemetry = []

        if node_ids:
            alerts = (
                db.query(Alert)
                .filter(
                    Alert.node_id.in_(node_ids),
                    Alert.status == "active",
                )
                .order_by(Alert.last_detected_at.desc())
                .limit(MAX_CONTEXT_RECORDS)
                .all()
            )

            telemetry = []

            for node_id in node_ids:
                latest_record = (
                    db.query(TelemetryRecord)
                    .filter(TelemetryRecord.node_id == node_id)
                    .order_by(TelemetryRecord.recorded_at.desc())
                    .first()
                )

                if latest_record:
                    telemetry.append(latest_record)

            correlations = (
                db.query(CorrelationRecord, ResidentReport)
                .join(
                    ResidentReport,
                    CorrelationRecord.report_id == ResidentReport.id,
                )
                .filter(ResidentReport.zone.in_(zones))
                .order_by(CorrelationRecord.assessed_at.desc())
                .limit(MAX_CONTEXT_RECORDS)
                .all()
            )

        alert_context = []
        for alert in alerts:
            item = {
                "alert_id": alert.id,
                "zone": next(
                    (
                        node.zone
                        for node in nodes
                        if node.id == alert.node_id
                    ),
                    "Unknown",
                ),
                "metric": alert.metric,
                "reason": alert.reason,
                "status": alert.status,
                "last_detected_at": alert.last_detected_at,
            }

            if role == "admin":
                item["node"] = node_names.get(alert.node_id, "Unknown")
                item["current_value"] = alert.current_value
                item["threshold"] = alert.threshold

            alert_context.append(item)

        correlation_context = []
        for record, report in correlations:
            item = {
                "analysis_id": record.id,
                "zone": report.zone,
                "issue_type": report.issue_type,
                "outcome": record.outcome,
                "assessed_at": record.assessed_at,
            }

            if role == "admin":
                item["rationale"] = record.rationale

            correlation_context.append(item)
            
        telemetry_context = []
        for record in telemetry:
            node = next(
                (item for item in nodes if item.id == record.node_id),
                None,
            )

            if not node:
                continue

            item = {
                "zone": node.zone,
                "recorded_at": record.recorded_at,
                "is_up": record.is_up,
            }

            if role == "admin":
                item.update({
                    "node": node.name,
                    "latency_ms": record.latency_ms,
                    "packet_loss_pct": record.packet_loss_pct,
                    "throughput_mbps": record.throughput_mbps,
                })

            telemetry_context.append(item)

        return {
            "zones": zones,
            "alerts": alert_context,
            "correlations": correlation_context,
            "telemetry": telemetry_context,
        }

    @staticmethod
    def build_system_prompt(role: str, context: dict) -> str:
        """Build role-specific grounding instructions."""
        if role == "admin":
            role_instructions = (
                "You are speaking to a JiraniNet administrator. "
                "Use technical language and the available node-level "
                "telemetry values when relevant."
            )
        else:
            role_instructions = (
                "You are speaking to a JiraniNet resident. "
                "Use clear, simple language. Never reveal node IDs, "
                "raw telemetry values, or internal technical details. "
                "Refer to affected areas by zone only."
                "Never reveal internal database identifiers, including alert IDs,"
                "analysis IDs, report IDs, or node IDs. Refer to records using"
                "plain-language descriptions instead."
            )

        return (
            "You are Jirani AI, the network information assistant for "
            "JiraniNet.\n\n"
            f"{role_instructions}\n\n"
            "GROUNDING RULES:\n"
            "1. Use only the supplied context. Do not invent incidents, "
            "measurements, timestamps, alerts, or node names.\n"
            "2. If the context does not contain enough information, "
            "say so clearly.\n"
            "3. A Corroborated classification means telemetry is "
            "consistent with a reported issue; it does not prove "
            "causation.\n"
            "4. An Unverified classification does not mean a resident's "
            "report is false.\n"
            "5. A Blind Spot means insufficient telemetry was available "
            "to assess the report.\n"
            "6. Distinguish current alerts from historical records.\n"
            "7. Refer to available alert IDs and analysis IDs when useful.\n"
            "8. Never claim to have performed an action you did not perform.\n\n"
            "JIRANINET CONTEXT (JSON):\n"
            f"{json.dumps(context, default=str)}"
        )

    @staticmethod
    def _get_owner(db: Session, role: str) -> int:
        """Return the conversation owner identifier."""
        if role == "admin":
            # The demo environment has one administrator identity.
            return 1

        # Write path: every chat stores a conversation and messages, so the
        # live resident may be created here together with that write.
        resident = get_or_create_live_resident(db)
        return resident.id

    def chat(
        self,
        question: str,
        role: str,
        db: Session,
        conversation_id: int | None = None,
    ) -> dict:
        """Process a question and return a grounded AI response."""
        if not question or not question.strip():
            return {
                "error": "Please enter a question.",
                "conversation_id": conversation_id,
            }

        if role not in ("admin", "resident"):
            return {"error": "Invalid user role."}

        owner_id = self._get_owner(db, role)

        conversation = None

        if conversation_id is not None:
            conversation = (
                db.query(AIConversation)
                .filter(
                    AIConversation.id == conversation_id,
                    AIConversation.user_id == owner_id,
                    AIConversation.role == role,
                )
                .first()
            )

            if conversation is None:
                return {
                    "error": "Conversation not found.",
                    "conversation_id": conversation_id,
                }

        else:
            conversation = AIConversation(
                user_id=owner_id,
                role=role,
            )
            db.add(conversation)
            db.flush()

        context = self.build_context(question, role, db)

        if not any(context[key] for key in ("alerts", "correlations", "telemetry")):
            answer = "No relevant records were found for this query."

            context_references = {
                "alert_ids": [],
                "analysis_ids": [],
                "context_snapshot": context,
            }

            db.add(AIMessage(
                conversation_id=conversation.id,
                role="user",
                content=question.strip(),
                context_references=None,
            ))

            db.add(AIMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=answer,
                context_references=json.dumps(context_references, default=str),
            ))

            conversation.updated_at = datetime.now(timezone.utc).isoformat()
            db.commit()

            return {
                "conversation_id": conversation.id,
                "response": answer,
                "context_references": context_references,
            }

        system_prompt = self.build_system_prompt(role, context)

        history_records = (
            db.query(AIMessage)
            .filter(AIMessage.conversation_id == conversation.id)
            .order_by(AIMessage.id.desc())
            .limit(MAX_HISTORY_MESSAGES)
            .all()
        )

        history_records.reverse()

        messages = [
            {"role": item.role, "content": item.content}
            for item in history_records
            if item.role in ("user", "assistant")
        ]

        messages.append({
            "role": "user",
            "content": question.strip(),
        })

        context_references = {
            "alert_ids": [
                item["alert_id"] for item in context["alerts"]
            ],
            "analysis_ids": [
                item["analysis_id"] for item in context["correlations"]
            ],
            "context_snapshot": context,
        }

        try:
            answer = self.provider.complete(system_prompt, messages)

            if not isinstance(answer, str) or not answer.strip():
                raise AIProviderError("The AI provider returned an empty response.")

        except AIProviderError as exc:
            logger.warning("Jirani AI provider error: %s", exc)
            db.rollback()

            return {
                "error": "Jirani AI is temporarily unavailable. Please try again.",
                "conversation_id": conversation.id,
            }

        except Exception:
            logger.exception("Unexpected Jirani AI error.")
            db.rollback()

            return {
                "error": "Jirani AI encountered an unexpected error.",
                "conversation_id": conversation.id,
            }

        references_json = json.dumps(context_references, default=str)

        db.add(AIMessage(
            conversation_id=conversation.id,
            role="user",
            content=question.strip(),
            context_references=None,
        ))

        db.add(AIMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            context_references=references_json,
        ))

        conversation.updated_at = datetime.now(timezone.utc).isoformat()

        db.commit()

        return {
            "conversation_id": conversation.id,
            "response": answer,
            "context_references": context_references,
        }