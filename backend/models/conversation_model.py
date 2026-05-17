"""
Modelli Pydantic per le rotte di chat e conversazione.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Status delle risposte assistant
# ---------------------------------------------------------------------------
# - ok        -> risposta normale dal modello, persistita da Agno
# - blocked   -> bloccata da un guardrail (PII, prompt injection, ecc.):
#                viene persistita manualmente dal backend
# - error     -> errore tecnico (eccezione, evento run_error): NON persistita
# - timeout   -> RUN_TIMEOUT_SECONDS superato: NON persistita
# - cancelled -> annullata dall'utente: NON persistita
# - empty     -> il modello ha restituito una risposta vuota: NON persistita
MessageStatus = Literal["ok", "blocked", "error", "timeout", "cancelled", "empty"]


# ---------------------------------------------------------------------------
# Richieste / risposte rotte chat
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    user_id: int
    session_id: str
    message: str


class ChatResponse(BaseModel):
    response: str
    reasoning: Optional[str] = None
    status: MessageStatus = "ok"


class CancelRunRequest(BaseModel):
    user_id: int
    session_id: str


class CancelRunResponse(BaseModel):
    success: bool
    message: str


# ---------------------------------------------------------------------------
# Conversazioni / sessioni
# ---------------------------------------------------------------------------
class SetTitoloRequest(BaseModel):
    session_id: str
    titolo: str


class SessioneOut(BaseModel):
    session_id: str
    titolo: Optional[str] = None
    data: str