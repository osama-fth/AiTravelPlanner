from fastapi import APIRouter, HTTPException

from agents.coordinator_agent import create_coordinator_agent
from models.conversation_model import SetTitoloRequest, SessioneOut
from services.conversation import delete_session_from_db, get_chat_history, get_sessioni_utente, set_titolo_sessione

router = APIRouter(prefix="/conversation")


@router.get("/sessions/{user_id}", response_model=list[SessioneOut])
def sessions(user_id: int):
    return get_sessioni_utente(user_id)


@router.patch("/sessions/titolo")
def titolo(req: SetTitoloRequest):
    set_titolo_sessione(req.session_id, req.titolo)
    return {"message": "Titolo aggiornato."}

@router.get("/sessions/{user_id}/history/{session_id}")
def history(user_id: int, session_id: str):
    team = create_coordinator_agent(user_id=user_id, session_id=session_id)
    return get_chat_history(team, session_id)

@router.delete("/deletesessions/{session_id}")
def delete_session(session_id: str):
    return delete_session_from_db(session_id)