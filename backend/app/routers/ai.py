from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.models import AIConversation, City
from app.services.ai_analyst import (
    MissingOpenAIKeyError,
    generate_structured_recommendations,
    run_ai_chat,
)

router = APIRouter(prefix="/api/ai", tags=["AI Environmental Analyst"])


class AIChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=100)
    city_id: int
    ward_id: Optional[int] = None
    question: str = Field(..., min_length=1, max_length=2000)


class AIAnalyzeRequest(BaseModel):
    city_id: int
    ward_id: Optional[int] = None


@router.get("/status")
def get_ai_status():
    cfg = get_settings()
    return {
        "configured": cfg.openai_configured,
        "provider": cfg.llm_provider_label,
        "base_url": cfg.openai_base_url or "https://api.openai.com/v1",
        "model": cfg.openai_model,
        "tools_available": [
            "get_city_overview",
            "get_ward_statistics",
            "compare_wards",
            "get_temperature_history",
            "get_vegetation_statistics",
            "identify_hotspots",
            "calculate_temperature_variation",
            "analyze_vegetation_temperature_relationship",
        ],
    }


@router.get("/history/{session_id}")
def get_chat_history(session_id: str, db: Session = Depends(get_db)):
    rows = (
        db.query(AIConversation)
        .filter(AIConversation.session_id == session_id)
        .order_by(AIConversation.created_at.asc(), AIConversation.conversation_id.asc())
        .all()
    )
    return [
        {
            "conversation_id": r.conversation_id,
            "session_id": r.session_id,
            "city_id": r.city_id,
            "ward_id": r.ward_id,
            "user_question": r.user_question,
            "ai_response": r.ai_response,
            "tools_used": r.tools_used or [],
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.delete("/history/{session_id}")
def clear_chat_history(session_id: str, db: Session = Depends(get_db)):
    deleted = (
        db.query(AIConversation)
        .filter(AIConversation.session_id == session_id)
        .delete(synchronize_session=False)
    )
    db.commit()
    return {"session_id": session_id, "deleted_turns": deleted}


@router.post("/chat")
def chat_with_analyst(payload: AIChatRequest, db: Session = Depends(get_db)):
    try:
        return run_ai_chat(
            db=db,
            session_id=payload.session_id,
            user_question=payload.question,
            city_id=payload.city_id,
            selected_ward_id=payload.ward_id,
        )
    except MissingOpenAIKeyError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenAI analyst request failed: {exc}")


@router.post("/analyze")
def analyze_city_or_ward(payload: AIAnalyzeRequest, db: Session = Depends(get_db)):
    city = db.query(City).filter(City.city_id == payload.city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"City with id {payload.city_id} not found")
    return generate_structured_recommendations(
        db=db,
        city_id=payload.city_id,
        ward_id=payload.ward_id,
    )
