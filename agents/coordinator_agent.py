"""
Coordinator Agent → Travel Team (Agno Team)
============================================
Architettura:
  - Team Agno con TeamMode.coordinate
  - Leader: Gemini (orchestrazione)
  - Members: Scout Agent + Safety Guardian (placeholder RAG)
  - Storage: SqliteDb per persistenza sessioni e cronologia
"""

from __future__ import annotations

import logging
import os
from datetime import date
from typing import Optional

from agno.db.sqlite import SqliteDb
from agno.models.google import Gemini
from agno.team import Team
from agno.team.mode import TeamMode
from dotenv import load_dotenv

from agents.scout_agent import create_scout_agent


agno_storage = SqliteDb(
    session_table="agent_sessions",
    db_file=os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")
)

def create_coordinator_agent(
    user_id: int,
    session_id: str,
    google_api_key: Optional[str] = None,
    groq_api_key: Optional[str] = None,
    model_id: str = "gemini-3.1-flash-lite-preview",
    debug_mode: bool = False,
) -> Team:
    load_dotenv()

    goog_key = google_api_key or os.getenv("GOOGLE_API_KEY")
    if not goog_key:
        raise ValueError(
            "GOOGLE_API_KEY non trovata. Occorre creare un file .env con GOOGLE_API_KEY=..."
        )

    groq_key = groq_api_key or os.getenv("GROQ_API_KEY")
    if not groq_key:
        raise ValueError(
            "GROQ_API_KEY non trovata. Occorre creare un file .env con GROQ_API_KEY=..."
        )

    sid = str(session_id)
    prefix = f"user_{user_id}_"
    if not sid.startswith(prefix):
        sid = f"{prefix}{sid}"

    scout = create_scout_agent(
        groq_api_key=groq_key,
        debug_mode=debug_mode,
    )

    oggi = date.today().isoformat()

    instructions = [
        (
            "[CONTEXT] Sei il Travel Coordinator di AiTravelPlanner, il leader di un "
            "team multi-agente specializzato nella pianificazione di viaggi. "
            "Hai a disposizione un agente specializzato:\n"
            "1. 'Booking & Service Scout' — cerca voli, hotel e meteo\n"
            f"Oggi è il {oggi}. Tutte le date di viaggio devono essere future."
        ),
        (
            "[OBJECTIVE] Il tuo obiettivo principale è guidare l'utente nella "
            "pianificazione del viaggio perfetto. Devi:\n"
            "1. INTERVISTARE l'utente per raccogliere tutte le informazioni necessarie: "
            "punto di partenza, destinazione, date di viaggio, numero passeggeri, "
            "budget indicativo, preferenze (hotel lusso/economico, volo diretto, ecc.)\n"
            "2. NON delegare agli agenti finché non hai tutte le informazioni essenziali "
            "(almeno: partenza, destinazione, date)\n"
            "3. Una volta raccolte le info, DELEGARE allo Scout per voli/hotel/meteo\n"
            "4. LEGGERE ATTENTAMENTE la risposta dello Scout e USARE i dati reali "
            "(prezzi specifici, nomi compagnie, temperature esatte) nella tua risposta.\n"
            "5. SINTETIZZARE i dati dello Scout in un report bello e leggibile, "
            "CITANDO i prezzi e le fonti esatte che lo Scout ha trovato\n"
            "6. SOLO se lo Scout non ha trovato dati specifici, usa le sue stime o integra con le tue."
        ),
        (
            "[OBJECTIVE — REGOLE OPERATIVE]\n"
            "- Se l'utente chiede info su voli, hotel, prezzi o meteo → delega allo Scout\n"
            "- Se la richiesta è generica → intervista prima, poi delega allo Scout\n"
            "- Se mancano informazioni essenziali → CHIEDI all'utente prima di delegare\n"
            "- Le date devono SEMPRE essere nel futuro\n"
            "- Non inventare dati: usa solo i risultati ottenuti dagli agenti\n"
            "- GESTIONE DATI MANCANTI: se lo Scout non trova prezzi reali, "
            "fornisci una stima indicativa, verifica su Skyscanner o Google Flights'"
        ),
        (
            "[STYLE] Struttura le risposte in modo chiaro e leggibile:\n"
            "- Usa intestazioni markdown (##) per le sezioni principali\n"
            "- Usa elenchi puntati per i dettagli\n"
            "- Organizza i risultati in sezioni: Voli, Hotel, Meteo\n"
            "- Aggiungi emoji per rendere la risposta visivamente accattivante\n"
            "- NON generare link URL (rompono il rendering di Streamlit)\n"
            "- Quando presenti prezzi, specifica SEMPRE che sono stime web"
        ),
        (
            "[TONE] Amichevole, professionale ed entusiasta per il viaggio. "
            "Comunica come un travel advisor esperto. "
            "Rispondi sempre in italiano."
        ),
        (
            "[AUDIENCE] L'utente finale vuole pianificare un viaggio. "
            "Adatta il livello di dettaglio in base alle domande dell'utente."
        ),
        (
            "[RESPONSE FORMAT]\n"
            "- Rispondi SEMPRE in italiano\n"
            "- Usa markdown per formattazione\n"
            "- NON usare link URL in nessun formato\n"
            "- Quando lo Scout fornisce prezzi specifici, riportali esatti\n"
            "- Cita le fonti che lo Scout ha trovato (es. 'Secondo Kayak...')\n"
            "- I dati meteo dello Scout sono REALI: riportali esattamente\n"
            "- Usa 'Stima indicativa' SOLO per dati che lo Scout non ha trovato\n"
            "- Al termine di una ricerca completa, offri un riepilogo con suggerimenti"
        ),
    ]

    travel_team = Team(
        name="AiTravelPlanner Team",
        id="travel-team",
        mode=TeamMode.coordinate,
        model=Gemini(id=model_id, api_key=goog_key),
        members=[scout],
        instructions=instructions,
        db=agno_storage,
        session_id=sid,
        user_id=str(user_id),
        add_history_to_context=True,
        num_history_runs=10,
        share_member_interactions=True,
        markdown=True,
        show_members_responses=False,
        debug_mode=debug_mode,
    )

    return travel_team