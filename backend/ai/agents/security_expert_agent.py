"""
Safety Expert Agent — RAG Expert
====================================
Agente specializzato nell'interrogazione di documenti burocratici e sanitari
tramite architettura RAG (Retrieval-Augmented Generation).

Stack:
  - Vector DB:  LanceDB 
  - Embedder:   Gemini Embedder
  - LLM:        Groq 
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

from ai.prompts.security_expert_prompt import build_safety_expert_instructions, build_search_country_knowledge_instructions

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
    str(Path(__file__).resolve().parents[2] / "data" / "lancedb")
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
# TOOL - Search Country Knowledge
# ---------------------------------------------------------------------------
@tool(name="search_country_knowledge", instructions=build_search_country_knowledge_instructions(), show_result=True)
def search_country_knowledge(paese: str, query: str) -> str:
    """Interroga LanceDB per informazioni di sicurezza usando ricerca ibrida.
    Regole: usa SOLO query dense di parole chiave (es. 'sicurezza criminalità avvertenze',
    'visto passaporto dogana', 'vaccinazioni sanità ospedali').
    NON fare domande in linguaggio naturale. Il parametro 'paese': solo nome nazione in italiano."""
    paese_clean = (paese or "").strip().title()
    
    try:
        results = _vector_db.search(
            query=query,
            filters={"paese": paese_clean},
            limit=5
        )
    except Exception:
        return "NO_DOCS"

    if not results:
        return "NO_DOCS"

    lines = []
    for doc in results:
        meta = doc.meta_data or {}
        source = meta.get("source_file", "Documento Sconosciuto")
        lines.append(f"[Fonte: {source}] {doc.content}")

    return "\n\n".join(lines)


def create_safety_expert(model_id: str | None = None) -> Agent:
    """Crea il Safety Expert Agent."""
    logger.info("[Safety] Inizializzazione Safety Expert Agent")

    return Agent(
        id="safety-expert",
        name=model_id or SAFETY_MODEL_ID,
        role="Esperto di sicurezza, visti e condizioni sanitarie per i viaggiatori. Usa esclusivamente la sua Knowledge base per recuperare le informazioni.",
        model=Groq(id=model_id or SAFETY_MODEL_ID, api_key=GROQ_API_KEY),
        knowledge=_knowledge_base,
        search_knowledge=False,
        add_search_knowledge_instructions=False,
        tools=[search_country_knowledge],
        tool_call_limit=15,
        retries=3,
        exponential_backoff=True,
        instructions=build_safety_expert_instructions(),
        markdown=False,
        debug_mode=True,
    )
    