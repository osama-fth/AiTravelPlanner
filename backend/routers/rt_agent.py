from fastapi import APIRouter, HTTPException

from agents.coordinator_agent import create_coordinator_agent
from models.conversation_model import ChatRequest, ChatResponse

router = APIRouter(prefix="/agent")

@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    try:
        team = create_coordinator_agent(
            user_id=req.user_id,
            session_id=req.session_id,
        )
        result = team.run(req.message)
        response_text = result.content if hasattr(result, "content") else str(result)
        return ChatResponse(response=response_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))