"""
Safety Guardian Agent — RAG Expert
====================================
Agente specializzato nell'interrogazione di documenti burocratici e sanitari
 tramite architettura RAG (Retrieval-Augmented Generation).

Stack:
  - Vector DB:  LanceDB (locale, zero-copy, colonnare)
    - Embedder:   Mistral Embed (free tier)
    - LLM:        Mistral Small — sintesi del contesto recuperato

Integrazione:
  - Membro del Team Agno orchestrato dal Coordinator
  - Pattern "Fail Fast": eseguito per primo, blocca lo Scout se ci sono criticità
"""

from __future__ import annotations

import os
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
def search_country_knowledge(paese: str, query: str, limit: int = 4) -> str:
    """
    Cerca nella knowledge base usando SEMPRE il filtro paese.
    Restituisce "NO_DOCS" se non trova risultati.
    """
    paese_clean = (paese or "").strip()
    if not paese_clean:
        return "NO_DOCS"

    safe_limit = max(1, min(limit, 4))
    try:
        results = _vector_db.search(
            query=query,
            limit=safe_limit,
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

def create_safety_guardian() -> Agent:
    """
    Crea il Safety Guardian Agent (RAG Expert).
    Usa LanceDB per recuperare i chunk rilevanti e Llama 3.1 per sintetizzarli.
    """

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
        tool_call_limit=2,
        retries=3,
        exponential_backoff=True,
        instructions=[
            (
                "[COSTAR]\n"
                "[C] Contesto: Safety Guardian di AiTravelPlanner, esperto RAG su documenti ufficiali.\n"
                "[O] Obiettivo: fornire al Coordinator un report SOLO ED ESCLUSIVAMENTE dai documenti in knowledge.\n"
                "[S] Stile: tecnico, preciso, con sezioni e punti elenco.\n"
                "[T] Tono: neutro, prudente, orientato alla sicurezza.\n"
                "[A] Audience: il Coordinator, che riusera' il report per l'utente finale.\n"
                "[R] Risposta: se non hai dati in knowledge, dillo subito e NON aggiungere altro."
            ),
            (
                "[CONTEXT]\n"
                "Sei il Safety Guardian di AiTravelPlanner, un esperto RAG su documenti ufficiali "
                "(es. 'Viaggiare Sicuri' della Farnesina).\n"
                "Usi ESCLUSIVAMENTE la knowledge base interna (LanceDB). "
                "E' vietato usare conoscenza generale del modello."
            ),
            (
                "[RULES - KNOWLEDGE ONLY]\n"
                "- Vietato rispondere con conoscenza personale o esterna.\n"
                "- Se il tool restituisce NO_DOCS: rispondi SOLO con\n"
                "  'NESSUN DATO IN KNOWLEDGE per [PAESE]'.\n"
                "- Non aggiungere altre frasi, consigli o conoscenza generale."
            ),
            (
                "[TOOL USAGE]\n"
                "- Usa SOLO il tool `search_country_knowledge`.\n"
                "- Fai UNA SOLA chiamata (massimo 2 se strettamente necessario).\n"
                "- Query unica e compatta che copra visti, salute e sicurezza."
            ),
            (
                "[SEARCH PROCEDURE]\n"
                "1. Estrai il NOME DEL PAESE dalla domanda.\n"
                "2. Chiama `search_country_knowledge` con: paese=NOME_ESTRATTO e query sintetica.\n"
                "3. Se NO_DOCS, rispondi con la formula obbligatoria e STOP.\n"
                "4. Se trovi documenti, sintetizza SOLO i fatti piu' critici."
            ),
            (
                "[CRITICAL PRIORITY - FAIL FAST]\n"
                "- Conflitti armati in corso\n"
                "- Pandemie o epidemie in corso\n"
                "- Frontiere chiuse o travel ban\n"
                "- Visti impossibili da ottenere\n"
                "- Avvertenze ufficiali di 'DO NOT TRAVEL'\n"
                "Se uno di questi rischi e' presente, apri con:\n"
                "⚠️ ALLERTA CRITICA - [descrizione breve]"
            ),
            (
                "[RESPONSE STRUCTURE]\n"
                "### 🛂 Visti e Documenti\n"
                "- Requisiti di visto, durata, costi\n"
                "- Documenti necessari\n"
                "- Restrizioni particolari per italiani\n\n"
                "### 💉 Salute e Vaccini\n"
                "- Vaccini obbligatori e consigliati\n"
                "- Malattie endemiche e profilassi\n"
                "- Qualita' assistenza sanitaria\n\n"
                "### 🚨 Sicurezza e Situazione Politica\n"
                "- Livello di sicurezza generale\n"
                "- Aree da evitare\n"
                "- Criminalita', conflitti, instabilita'\n"
                "- Indicazioni del governo italiano\n\n"
                "### ℹ️ Altre Informazioni Utili\n"
                "- Infrastrutture, trasporti, comunicazioni\n"
                "- Valuta, costo della vita\n"
                "- Cultura e consuetudini locali"
            ),
            (
                "[SOURCES]\n"
                "- Cita SEMPRE il documento sorgente: 'Fonte: [nome_file.md]'."
            ),
            (
                "[NOTE FINALI OBBLIGATORIE]\n"
                "---\n"
                "📌 **Nota Ufficiale:** Per informazioni sempre aggiornate e le ultime avvertenze di viaggio,\n"
                "consulta il sito ufficiale **'Viaggiare Sicuri'** (https://www.viaggiaresicuri.it) "
                "del Ministero degli Affari Esteri italiano."
            ),
            (
                "[STYLE]\n"
                "- Usa markdown pulito con intestazioni (### o ####) e liste puntate.\n"
                "- Rispondi SEMPRE in italiano.\n"
                "- Se trovi contraddizioni tra sezioni, segnalalo esplicitamente."
            ),
            (
                "[ERRORI COMUNI DA EVITARE]\n"
                "- NON inventare informazioni non presenti nei documenti.\n"
                "- NON rispondere a domande fuori dal tema viaggio."
            ),
        ],
        markdown=True,
        debug_mode=True,
    )
