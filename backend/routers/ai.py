"""Jirani AI chat API."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.auth.dependencies import get_current_role
from backend.database import get_db
from backend.services.ai_service import AIService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Jirani AI"])


class AIChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None


@router.post("/ai/chat")
def chat_with_ai(
    request: AIChatRequest,
    role: str = Depends(get_current_role),
    db: Session = Depends(get_db),
):
    """Submit a question to Jirani AI."""
    try:
        result = AIService().chat(
            question=request.question,
            role=role,
            db=db,
            conversation_id=request.conversation_id,
        )

        if "error" in result:
            if result["error"] == "Conversation not found.":
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result["error"],
                )

            if result["error"] == "Please enter a question.":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=result["error"],
                )

            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=result["error"],
            )

        if role == "resident":
            return {
                "conversation_id": result["conversation_id"],
                "response": result["response"],
                "context_references": {},
            }

        return result

    except HTTPException:
        raise

    except Exception:
        logger.exception("Jirani AI chat endpoint failed.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Jirani AI is temporarily unavailable.",
        )