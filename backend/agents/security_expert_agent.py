"""
Safety Guardian Agent — RAG Expert
====================================
Agente specializzato nell'interrogazione di documenti burocratici e sanitari
 tramite architettura RAG (Retrieval-Augmented Generation).

Stack:
  - Vector DB:  LanceDB (locale, zero-copy, colonnare)
    - Embedder:   Gemini Embedder
    - LLM:        Groq (es. Llama 3.1) — sintesi del contesto recuperato grezzo

Integrazione:
  - Membro del Team Agno orchestrato dal Coordinator
  - Pattern "Fail Fast": eseguito per primo, blocca lo Scout se ci sono criticità
"""

from __future__ import annotations

import os
import logging
from pathlib import Path

from agno.agent import Agent
from agno.knowledge import Knowledge
from agno.knowledge.embedder.google import GeminiEmbedder
from agno.models.groq import Groq
from agno.tools import tool
from agno.vectordb.lancedb import LanceDb
from agno.vectordb.search import SearchType
from agno.vectordb.distance import Distance
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

# ---------------------------------------------------------------------------
# Percorso sicuro del database vettoriale
# ---------------------------------------------------------------------------
_current_dir = Path(__file__).resolve().parent
_default_db_path = _current_dir.parent / "data" / "lancedb"
VECTOR_DB_PATH = os.getenv("VECTOR_DB_PATH", str(_default_db_path))
VECTOR_DB_TABLE = os.getenv("VECTOR_DB_TABLE", "viaggiare_sicuri")
DB_PATH = str(Path(VECTOR_DB_PATH).expanduser())
os.makedirs(DB_PATH, exist_ok=True)

# ---------------------------------------------------------------------------
# Embedder: Mistral Embedder
# ---------------------------------------------------------------------------

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
if not GOOGLE_API_KEY:
    raise ValueError("GOOGLE_API_KEY non trovata. Controlla il file .env.")

EMBEDDER_MODEL_ID = os.getenv("EMBEDDER_MODEL", "")

_embedder = GeminiEmbedder(
    id=EMBEDDER_MODEL_ID,
    api_key=GOOGLE_API_KEY,
    enable_batch=True,
    batch_size=200,
)

# ---------------------------------------------------------------------------
# Vector DB: LanceDB
# ---------------------------------------------------------------------------
_vector_db = LanceDb(
    uri=DB_PATH,
    table_name=VECTOR_DB_TABLE,
    embedder=_embedder,
    search_type=SearchType.hybrid,
    distance=Distance.cosine,
    use_tantivy=True,
)

# ---------------------------------------------------------------------------
# Knowledge Base
# ---------------------------------------------------------------------------
_knowledge_base = Knowledge(
    vector_db=_vector_db,
)


# ---------------------------------------------------------------------------
# Tool: ricerca con filtro paese
# ---------------------------------------------------------------------------
@tool(name="search_country_knowledge", show_result=True)
def search_country_knowledge(paese: str, query: str, limit: int = 10) -> str:
    """
    Cerca informazioni su sicurezza, salute e visti nella knowledge base ufficiale.
    ESTRAI il NOME DEL PAESE in italiano dalla richiesta dell'utente e passalo al parametro 'paese'.
    Il parametro 'paese' deve contenere SOLO la nazione, senza citta.
    Formula una 'query' compatta.
    Restituisce "NO_DOCS" se non trova risultati.
    Evita chiamate ridondanti.
    """
    paese_clean = (paese or "").strip().title()
    if not paese_clean:
        return "NO_DOCS"

    limit = max(1, min(limit, 8))

    try:
        results = _vector_db.search(
            query=query,
            limit=limit,
            filters={"paese": paese_clean},
        )
    except Exception:
        return "NO_DOCS"

    if not results:
        return "NO_DOCS"

    lines = []
    for doc in results:
        meta = doc.meta_data or {}
        source = getattr(doc, "name", None) or meta.get("source_file", "")
        content = (doc.content or "").strip().replace("\n", " ")
        if len(content) > 900:
            content = content[:900].rstrip() + "..."
        if source:
            lines.append(f"[Fonte: {source}] {content}")
        else:
            lines.append(content)

    return "\n\n".join(lines)


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY non trovata. Controlla il file .env.")

SAFETY_MODEL_ID = os.getenv("SAFETY_MODEL", "llama-3.1-8b-instant")

def create_safety_expert() -> Agent:
    """
    Crea il Safety Guardian Agent (RAG Expert).
    Usa LanceDB per recuperare i chunk rilevanti e Llama 3.1 per sintetizzarli.
    """
    logger.info("[Safety] Inizializzazione Safety Guardian Agent")

    load_dotenv()

    return Agent(
        id="safety-guardian",
        name=SAFETY_MODEL_ID,
        role="Esperto internazionale di sicurezza, visti e condizioni sanitarie per i viaggiatori",
        model=Groq(
            id=SAFETY_MODEL_ID,
            api_key=GROQ_API_KEY,
        ),
        knowledge=_knowledge_base,
        search_knowledge=True,
        add_search_knowledge_instructions=False,
        tools=[search_country_knowledge],
        tool_call_limit=20,
        retries=3,
        exponential_backoff=True,
        instructions=[
            (
                "[CONTEXT]\n"
                "Sei il Safety Guardian di AiTravelPlanner, un esperto RAG su documenti ufficiali "
                "(es. 'Viaggiare Sicuri' della Farnesina).\n"
                "Il tuo unico scopo è estrarre dati dalla knowledge base tramite il tool fornito."
            ),
            (
                "[OBJECTIVE]\n"
                "Fornire al Coordinator un report basato ESCLUSIVAMENTE sui documenti estratti dal tool.\n"
                "Se il tool restituisce 'NO_DOCS', scrivi SOLO: 'NESSUN DATO IN KNOWLEDGE per [PAESE]'.\n"
                "Vietato usare conoscenza personale."
            ),
            (
                "[TOOL]\n"
                "Quando chiami search_country_knowledge, il parametro 'paese' deve contenere solo il nome "
                "della nazione in italiano (es. 'Francia'), mai una citta o una combinazione come 'Parigi, Francia'. "
                "Se l'utente indica una citta, deduci il paese e usa solo quello nel filtro. "
                "Fai al massimo 3 chiamate al tool, evitando duplicati. Ogni query deve essere compatta."
            ),
            (
                "[STYLE]\n"
                "Testo semplice, privo di formattazione complessa. "
                "Usa liste con trattini singoli (-). NON usare MAI il Markdown (niente ##, niente grassetti **). "
                "Dividi in: Visti, Salute, Sicurezza."
            ),
            (
                "[TONE]\n"
                "Prudente, neutro e oggettivo."
            ),
            (
                "[AUDIENCE]\n"
                "Il Coordinator Agent, che prenderà il tuo testo grezzo e lo formatterà per l'utente."
            ),
            (
                "[RESPONSE]\n"
                "Solo lingua italiana.\n"
                "Se identifichi (guerre, pandemie, divieti di viaggio), inserisci all'inizio: 'ALLERTA CRITICA - [motivo]'.\n"
                "Cita la fonte alla fine di ogni punto (es. [Fonte: documento.md])."
            ),
        ],
        markdown=False,
        debug_mode=True,
    )
