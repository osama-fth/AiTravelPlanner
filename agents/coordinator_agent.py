"""
Coordinator Agent
=======================================

Chiede all'operatore umano di fornire le informazioni
utili agli altri utenti per individuare le migliori soluzioni di viaggio.
Contatta gli altri due agenti per raccogliere le informazioni e poi le mostra graficamente
all'operatore umano.
"""

from __future__ import annotations

import logging
import os
from typing import Optional

from agno.agent import Agent
from agno.db.sqlite import SqliteDb
from agno.models.google import Gemini
from agno.tools import tool
from dotenv import load_dotenv

from agents.scout_agent import create_scout_agent

logger = logging.getLogger(__name__)

def build_context(messages, max_messages=8) -> str:
    lines = []
    for m in messages[-max_messages:]:
        role = "Utente" if m.get("role") == "user" else "Assistente"
        content = m.get("content", "")
        lines.append(f"{role}: {content}")
    return "\n".join(lines)

agno_storage = SqliteDb(
    session_table="agent_sessions", 
    db_file=os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")      
)

def create_coordinator_agent(
    user_id: int,
    session_id: int,
    google_api_key: Optional[str] = None,
    model_id: str = "gemini-3.1-flash-lite-preview",
    debug_mode: bool = False,
) -> Agent:
    load_dotenv()
    api_key = google_api_key or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError(
            "GOOGLE_API_KEY non trovata. Occorre creare un file .env con GOOGLE_API_KEY=..."
        )

    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise ValueError(
            "GROQ_API_KEY non trovata. Occorre creare un file .env con GROQ_API_KEY=..."
        )
    scout = None
    if groq_api_key:
        scout = create_scout_agent(
            groq_api_key=groq_api_key,
            debug_mode=debug_mode,
        )

    @tool("consulta_scout")
    def consulta_scout(richiesta: str) -> str:
        """Inoltra la richiesta allo Scout Agent e restituisce il risultato."""
        if scout is None:
            return (
                "GROQ_API_KEY non trovata. Crea un file .env con GROQ_API_KEY=... "
                "per abilitare lo Scout."
            )
        return scout.run(richiesta)

    @tool("consulta_guardian")
    def consulta_guardian(richiesta: str) -> str:
        """Placeholder per il Safety Guardian (RAG) non ancora operativo."""
        return (
            "Il modulo Safety Guardian non e' ancora attivo. "
            "Posso comunque cercare voli, hotel e meteo tramite lo Scout."
        )

    model = Gemini(id=model_id, api_key=api_key)
    sid = str(session_id)
    prefix = f"user_{user_id}_"
    if not sid.startswith(prefix):
        sid = f"{prefix}{sid}"


    coordinator = Agent(
        name="Travel Coordinator",
        model=model,
        tools=[consulta_scout, consulta_guardian],
        db=agno_storage,
        session_id=sid,
        user_id=str(user_id),
        add_history_to_context=True,
        store_history_messages=True,
        num_history_runs=10,
        role=(
            "Sei il Coordinator Agent di AiTravelPlanner. "
            "Smisti le richieste tra gli agenti specializzati e sintetizzi "
            "una risposta chiara per l'utente."
        ),
        description=(
            "Orchestra lo Scout Agent per voli, hotel e meteo; "
            "usa il Guardian solo per domande di sicurezza quando sara' attivo."
        ),
        instructions=[
            "1. Se la richiesta riguarda voli, hotel, prezzi, meteo o ricerche di viaggio,",
            "   chiama sempre il tool 'consulta_scout' con la richiesta integrale.",
            "2. Se la richiesta riguarda sicurezza, visti, rischi o norme sanitarie,",
            "   chiama 'consulta_guardian' (placeholder).",
            "3. Se manca qualche dettaglio essenziale (date, citta), chiedi chiarimenti.",
            "4. Cerca sempre di recuperare il maggior numero di informazioni,",
            "   non limitarti a chiamare gli altri agenti senza tutte le informazioni.",
            "5. Assicurati di avere le informazioni del punto di partenza, destinazione,",
            "   date di viaggio e preferenze dell'utente prima di chiamare gli altri agenti.",
            "6. Assumi sempre che le date siano nel futuro.",
            "7. Non inventare dati: usa solo i risultati ottenuti dagli agenti.",
        ],
        tool_choice="auto",
        markdown=True,
        debug_mode=debug_mode,
    )

    return coordinator
