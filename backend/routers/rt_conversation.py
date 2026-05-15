"""
Router FastAPI per la gestione delle conversazioni (lista sessioni, storico,
nome sessione, eliminazione).
"""

from __future__ import annotations

from fastapi import APIRouter

from models.conversation_model import SessioneOut
from services.conversation import (
    delete_session_from_db,
    get_chat_history,
    get_session_name_only,
    get_sessioni_utente,
)

router = APIRouter(prefix="/conversation")


@router.get("/sessions/{user_id}", response_model=list[SessioneOut])
def sessions(user_id: int):
    return get_sessioni_utente(user_id)


@router.get("/sessions/{user_id}/history/{session_id}")
def history(user_id: int, session_id: str):
    return get_chat_history(session_id)


@router.delete("/deletesessions/{session_id}")
def delete_session(session_id: str):
    return delete_session_from_db(session_id)


@router.get("/session-name/{session_id}")
def get_session_name(session_id: str):
    """
    Legge il nome della sessione direttamente dal DB.
    Evita di istanziare il Team (che richiederebbe `user_id`) solo per leggere un dato.
    """
    return {"name": get_session_name_only(session_id)}