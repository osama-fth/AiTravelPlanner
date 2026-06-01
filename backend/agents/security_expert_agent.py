"""
Safety Guardian Agent — RAG Expert
====================================
Agente specializzato nell'interrogazione di documenti burocratici e sanitari
tramite architettura RAG (Retrieval-Augmented Generation).

Stack:
  - Vector DB:  LanceDB (locale, colonnare, zero-copy)
  - Embedder:   Gemini Embedder
  - LLM:        Groq (Llama 3.1) — sintesi del contesto recuperato

Integrazione:
  - Membro del Team Agno orchestrato dal Coordinator.
  - Pattern "Fail Fast": eseguito per primo, blocca lo Scout se ci sono criticita'.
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

GOOGLE_API_KEY    = os.getenv("GOOGLE_API_KEY")
GROQ_API_KEY      = os.getenv("GROQ_API_KEY")
EMBEDDER_MODEL_ID = os.getenv("EMBEDDER_MODEL", "")
SAFETY_MODEL_ID   = os.getenv("SAFETY_MODEL", "llama-3.1-8b-instant")
VECTOR_DB_TABLE   = os.getenv("VECTOR_DB_TABLE", "viaggiare_sicuri")

if not GOOGLE_API_KEY:
    raise ValueError("GOOGLE_API_KEY non trovata nel .env.")
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY non trovata nel .env.")

_db_path = Path(os.getenv(
    "VECTOR_DB_PATH",
    str(Path(__file__).resolve().parent.parent / "data" / "lancedb")
))
_db_path.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Vector DB + Knowledge Base
# ---------------------------------------------------------------------------
_vector_db = LanceDb(
    uri=str(_db_path),
    table_name=VECTOR_DB_TABLE,
    embedder=GeminiEmbedder(
        id=EMBEDDER_MODEL_ID,
        api_key=GOOGLE_API_KEY,
        enable_batch=True,
        batch_size=200,
    ),
    search_type=SearchType.hybrid,
    distance=Distance.cosine,
    use_tantivy=False,
)

_knowledge_base = Knowledge(vector_db=_vector_db)


# ---------------------------------------------------------------------------
# Tool Instructions
# ---------------------------------------------------------------------------
search_country_knowledge_instructions = (
    "Pianifica le query in autonomia per coprire le aree: Requisiti d'ingresso, Visti, "
    "Situazione sanitaria, Vaccini, Sicurezza.\n"
    "Esegui tutte le chiamate necessarie al tool senza limite prefissato, "
    "evitando solo query duplicate o semanticamente identiche.\n"
    "Il parametro 'paese' deve contenere SOLO la nazione in italiano (es. 'Francia'). "
    "Se il Coordinator cita una citta', ricava tu stesso il paese e usa solo quello.\n"
    "Il parametro 'query' deve essere una stringa compatta di ricerca "
    "(es. 'visti requisiti ingresso', 'vaccinazioni obbligatorie', 'sicurezza criminalita').\n"
    "\n"
    "Se il tool restituisce 'NO_DOCS' per tutte le query, scrivi SOLO: "
    "'NESSUN DATO IN KNOWLEDGE per [PAESE]'."
)

# ---------------------------------------------------------------------------
# Tool
# ---------------------------------------------------------------------------
@tool(name="search_country_knowledge", show_result=True, instructions=search_country_knowledge_instructions)
def search_country_knowledge(paese: str, query: str) -> str:
    """
    Cerca nella knowledge base informazioni su requisiti d'ingresso, visti, salute, vaccini e sicurezza di un paese.
    Restituisce 'NO_DOCS' se non trova risultati.
    """
    paese_clean = (paese or "").strip().title()
    if not paese_clean:
        return "NO_DOCS"

    try:
        results = _vector_db.search(
            query=query,
            filters={"paese": paese_clean},
        )
    except Exception:
        return "NO_DOCS"

    if not results:
        return "NO_DOCS"

    lines = []
    for doc in results:
        meta    = doc.meta_data or {}
        source  = getattr(doc, "name", None) or meta.get("source_file", "")
        content = (doc.content or "").strip().replace("\n", " ")[:900]
        lines.append(f"[Fonte: {source}] {content}" if source else content)

    return "\n\n".join(lines)


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------
def create_safety_expert() -> Agent:
    """Crea il Safety Guardian Agent (RAG Expert)."""
    logger.info("[Safety] Inizializzazione Safety Guardian Agent")

    return Agent(
        id="safety-guardian",
        name=SAFETY_MODEL_ID,
        role="Esperto di sicurezza, visti e condizioni sanitarie per i viaggiatori.",
        model=Groq(id=SAFETY_MODEL_ID, api_key=GROQ_API_KEY),
        knowledge=_knowledge_base,
        search_knowledge=True,
        add_search_knowledge_instructions=False,
        tools=[search_country_knowledge],
        tool_call_limit=30,
        retries=3,
        exponential_backoff=True,
        instructions=[
            (
                "[CONTEXT]\n"
                "Sei il Safety Guardian di AiTravelPlanner, membro di un team orchestrato dal Coordinator. "
                "Hai accesso a una knowledge base ufficiale (es. 'Viaggiare Sicuri' della Farnesina) "
                "tramite il tool `search_country_knowledge`. "
                "Il tuo interlocutore e' sempre e solo il Coordinator Agent, mai l'utente finale. "
                "Il Coordinator ti passa il nome del paese: e' tuo compito pianificare e condurre "
                "tutte le ricerche necessarie in autonomia."
            ),
            (
                "[OBJECTIVE]\n"
                "Produci un report strutturato basato ESCLUSIVAMENTE sui documenti estratti dal tool "
                "`search_country_knowledge`. Non usare mai conoscenza personale o dati non provenienti dalla knowledge base.\n"
                "Il tool ha istruzioni dettagliate nel decoratore: seguile scrupolosamente al momento della chiamata."
            ),
            (
                "[STYLE]\n"
                "Testo semplice con trattini (-). Niente Markdown (niente ##, niente **). "
                "Struttura del report: Visti — Salute — Sicurezza. "
                "Cita la fonte alla fine di ogni punto (es. [Fonte: documento.md]). "
                "Se rilevi situazioni critiche (guerre, pandemie, divieti di viaggio), "
                "inserisci in apertura del report: 'ALLERTA CRITICA - [motivo]'."
            ),
            (
                "[TONE]\n"
                "Prudente, neutro e oggettivo. Analitico e diretto. "
                "Zero cortesie, solo dati estratti e strutturati."
            ),
            (
                "[AUDIENCE]\n"
                "Il Coordinator Agent, che tradurra' e formattera' il report per l'utente finale."
            ),
            (
                "[RESPONSE]\n"
                "Solo lingua italiana.\n"
                "Restituisci unicamente il report (Visti, Salute, Sicurezza) con le fonti. "
                "Nessun commento aggiuntivo, nessuna premessa, nessun riepilogo finale."
            ),
        ],
        markdown=False,
        debug_mode=True,
    )
    