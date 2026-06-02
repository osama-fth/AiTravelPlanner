"""
Document Processor con Controlli di Idempotenza
================================================

Modulo per l'elaborazione di documenti PDF:
1. Conversione PDF → Markdown (con pulizia sezioni)
2. Chunking fisso ed embedding in LanceDB

Idempotenza:
  - File System: salta conversione se .md esiste già
  - LanceDB: salta embedding se il paese è già indicizzato

Convenzione: il nome del file è il paese (es. Italia.pdf → "Italia").

Utilizzo:
    from ingestion.document_processor import process_and_embed_document
  result = process_and_embed_document("/path/to/Italia.pdf")
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Optional

import pymupdf4llm
from agno.knowledge import Knowledge
from agno.knowledge.chunking.fixed import FixedSizeChunking
from agno.knowledge.reader.markdown_reader import MarkdownReader
from ai.agents.security_expert_agent import _knowledge_base, _vector_db
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

_BASE_DIR = Path(__file__).resolve().parent.parent
_KNOWLEDGE_DIR = _BASE_DIR / os.getenv("KNOWLEDGE_BASE_PATH", "knowledge").strip("/")
_PDF_DIR = _BASE_DIR / os.getenv("PDF_KNOWLEDGE_BASE_PATH", "knowledge_pdf").strip("/")

_KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
_PDF_DIR.mkdir(parents=True, exist_ok=True)

_KEEP_SECTIONS = (
    "requisiti di ingresso",
    "visto di ingresso",
    "sicurezza",
    "indicazioni generali",
    "rischio terrorismo",
    "rischi ambientali",
    "avvertenze",
    "normative locali rilevanti",
    "aree di particolare cautela",
    "situazione sanitaria",
    "strutture sanitarie",
    "malattie presenti",
    "vaccinazioni"
)

_DROP_SECTIONS = (
    "cronologia",
    "in primo piano",
    "informazioni generali",
    "ambasciata",
    "consolati",
    "informazioni utili",
    "in italia",
    "indicazioni per operatori",
    "informazioni per le aziende",
    "formalità doganali",
    "mobilità",
    "trasporti"
)


# ---------------------------------------------------------------------------
# Pulizia Markdown
# ---------------------------------------------------------------------------


def _clean_markdown_for_rag(text: str) -> str:
    lines = text.splitlines()
    out_lines: list[str] = []
    
    keep_section = False 

    for line in lines:
        stripped = line.strip()
        
        is_markdown_header = stripped.startswith("#")
        is_bold_header = stripped.startswith("**") and stripped.endswith("**") and len(stripped) < 100

        if is_markdown_header or is_bold_header:
            title = stripped.replace("#", "").replace("*", "").strip().lower()
            if any(title.startswith(drop) for drop in _DROP_SECTIONS):
                keep_section = False
            elif any(title.startswith(keep) for keep in _KEEP_SECTIONS):
                keep_section = True

        if keep_section:
            out_lines.append(line)

    cleaned = "\n".join(out_lines).strip()

    return cleaned if cleaned else text

# ---------------------------------------------------------------------------
# Entry point principale
# ---------------------------------------------------------------------------

def process_and_embed_document(
    file_path: str,
    vector_db=None,
    knowledge_base: Optional[Knowledge] = None,
) -> dict:
    """
    Elabora un documento PDF dalla conversione all'indicizzazione.

    Pipeline:
      1. Valida il file (deve essere .pdf)
      2. Verifica se .md esiste, altrimenti converte
      3. Verifica se il paese è già in LanceDB
      4. Chunking, embedding e upsert

    Returns:
        Dict con chiavi: status, message, country, markdown_file, chunks_created.
    """
    if vector_db is None or knowledge_base is None:
        vector_db = vector_db or _vector_db
        knowledge_base = knowledge_base or _knowledge_base

    pdf_path = Path(file_path)

    if not pdf_path.exists():
        return {"status": "error", "message": f"File non trovato: {file_path}"}
    if pdf_path.suffix.lower() != ".pdf":
        return {"status": "error", "message": f"File non è un PDF: {file_path}"}

    paese = pdf_path.stem.title()
    md_path = _KNOWLEDGE_DIR / f"{pdf_path.stem}.md"

    # --- Blocco 1: conversione PDF → Markdown (idempotente su FS) ---
    if not md_path.exists():
        logger.debug(f"[Conversione] PDF → Markdown: {pdf_path.name}")
        try:
            md_text = pymupdf4llm.to_markdown(str(pdf_path))
            cleaned = _clean_markdown_for_rag(md_text)
            md_path.write_text(cleaned, encoding="utf-8")
            logger.info(f"[Conversione] Completata: {md_path.name}")
        except Exception as e:
            logger.error(f"[Conversione] Errore: {e}")
            if md_path.exists():
                md_path.unlink()
            return {"status": "error", "message": f"Errore conversione PDF: {pdf_path.name}", "country": paese}

    # --- Blocco 2: verifica idempotenza su LanceDB ---
    try:
        if vector_db.exists():
            results = vector_db.search(query=f"informazioni su {paese}", limit=1, filters={"paese": paese})
            if results:
                logger.debug(f"[Idempotenza] '{paese}' già indicizzato.")
                return {
                    "status": "idempotent",
                    "message": f"'{paese}' già indicizzato. Nessuna azione eseguita.",
                    "country": paese,
                    "markdown_file": md_path.name,
                }
    except Exception as e:
        logger.warning(f"[Idempotenza] Errore verifica ({e}). Procedo con embedding.")

    # --- Blocco 3: chunking ed embedding ---
    try:
        metadata = {"paese": paese, "fonte": "Viaggiare Sicuri", "source_file": md_path.name}
        chunker = FixedSizeChunking(chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP)
        reader = MarkdownReader(chunking_strategy=chunker, chunk=True)

        knowledge_base.insert(path=str(md_path), metadata=metadata, reader=reader)
        logger.info(f"[Embedding] '{paese}' indicizzato con successo.")

        return {
            "status": "success",
            "message": f"'{paese}' elaborato e indicizzato con successo.",
            "country": paese,
            "markdown_file": md_path.name,
        }
    except Exception as e:
        logger.error(f"[Embedding] Errore: {e}")
        return {"status": "error", "message": f"Errore durante embedding: {e}", "country": paese}


# ---------------------------------------------------------------------------
# Startup: caricamento documenti al boot
# ---------------------------------------------------------------------------


def startup_load_documents() -> None:
    """
    Carica e indicizza tutti i PDF presenti nella cartella configurata.
    Da chiamare una sola volta al boot dell'applicazione.
    """
    pdf_files = sorted(_PDF_DIR.glob("*.pdf"))

    if not pdf_files:
        logger.debug(f"[Startup] Nessun PDF trovato in '{_PDF_DIR.name}/'")
        return

    logger.debug(f"[Startup] {len(pdf_files)} PDF da elaborare...")

    counts = {"success": 0, "idempotent": 0, "error": 0}
    errors: list[str] = []

    for pdf_file in pdf_files:
        try:
            result = process_and_embed_document(str(pdf_file), _vector_db, _knowledge_base)
            status = result["status"]
            counts[status] = counts.get(status, 0) + 1
            icon = {"success": "✓", "idempotent": "⊘", "error": "✗"}.get(status, "?")
            logger.debug(f"[Startup] {icon} {pdf_file.name}: {result.get('message', '')}")
            if status == "error":
                errors.append(pdf_file.name)
        except Exception as e:
            counts["error"] += 1
            errors.append(pdf_file.name)
            logger.error(f"[Startup] ✗ {pdf_file.name}: eccezione non gestita → {e}")

        time.sleep(1)

    logger.info(
        f"[Startup] Completato — ✓ {counts['success']} indicizzati, "
        f"⊘ {counts['idempotent']} già presenti, "
        f"✗ {counts['error']} errori"
        + (f" ({', '.join(errors)})" if errors else "")
    )
