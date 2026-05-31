"""
Document Processor con Controlli di Idempotenza
================================================

Modulo core riutilizzabile per l'elaborazione di documenti PDF:
1. Conversione PDF → Markdown
2. Chunking fisso
3. Embedding e storage in LanceDB

Implementa due blocchi di idempotenza per evitare duplicazioni:
  - Blocco 1: Verifica File System (salta conversione PDF se .md esiste)
  - Blocco 2: Verifica LanceDB (salta embedding se il paese è già indicizzato)

Convenzione nomi file: il nome del file è il paese (es. Italia.pdf, Francia.pdf).

Utilizzo:
  from helpers.document_processor import process_and_embed_document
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
from agno.knowledge.document import Document
from agno.knowledge.reader.markdown_reader import MarkdownReader
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

_KEEP_SECTIONS = (
    "documenti",
    "visti",
    "requisiti di ingresso",
    "situazione sanitaria",
    "vaccini",
    "salute",
    "sicurezza",
    "avvertenze",
    "aree di particolare cautela",
    "rischio terrorismo",
)

_DROP_SECTIONS = (
    "cronologia",
    "ambasciata",
    "consolati",
    "informazioni generali",
    "informazioni utili",
    "indicazioni per operatori",
    "informazioni per le aziende",
    "in italia",
    "moneta",
    "mobilita",
    "trasporti",
)


# ---------------------------------------------------------------------------
# Helpers directory
# ---------------------------------------------------------------------------


def _get_knowledge_dir() -> Path:
    """Restituisce (e crea se necessario) la cartella knowledge/."""
    base = Path(__file__).resolve().parent.parent
    folder = os.getenv("KNOWLEDGE_BASE_PATH", "knowledge").strip("/")
    path = base / folder
    path.mkdir(parents=True, exist_ok=True)
    return path


def _get_pdf_dir() -> Path:
    """Restituisce (e crea se necessario) la cartella knowledge_pdf/."""
    base = Path(__file__).resolve().parent.parent
    folder = os.getenv("PDF_KNOWLEDGE_BASE_PATH", "knowledge_pdf").strip("/")
    path = base / folder
    path.mkdir(parents=True, exist_ok=True)
    return path


# ---------------------------------------------------------------------------
# Pulizia Markdown
# ---------------------------------------------------------------------------


def _clean_markdown_for_rag(text: str) -> str:
    """Mantiene solo le sezioni rilevanti per visti/salute/sicurezza."""
    lines = text.splitlines()
    out_lines: list[str] = []
    keep_section = True

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip().lower().strip("* ")
            if title.startswith(_DROP_SECTIONS):
                keep_section = False
            elif title.startswith(_KEEP_SECTIONS) or title == "in primo piano":
                keep_section = True

        if keep_section:
            out_lines.append(line)

    cleaned = "\n".join(out_lines).strip()
    return cleaned if cleaned else text


# ---------------------------------------------------------------------------
# Blocco 1: Verifica File System + Conversione PDF
# ---------------------------------------------------------------------------


def _get_or_convert_markdown(pdf_path: Path) -> Path | None:
    """
    Restituisce il percorso al file .md, convertendo il PDF se necessario.
    Ritorna None se la conversione fallisce.

    Il file .md viene scritto solo dopo una conversione completa: nessuno stato
    parziale viene lasciato su disco in caso di errore.
    """
    md_path = _get_knowledge_dir() / (pdf_path.stem + ".md")

    if md_path.exists():
        logger.debug(f"[Blocco 1 FS] Markdown già presente: {md_path}")
        return md_path

    logger.debug(f"[Blocco 1 FS] Conversione PDF → Markdown: {pdf_path}")
    try:
        md_text = pymupdf4llm.to_markdown(str(pdf_path))
        cleaned = _clean_markdown_for_rag(md_text)
        md_path.write_text(cleaned, encoding="utf-8")
        logger.info(f"[Blocco 1 FS] Conversione completata: {md_path}")
        return md_path
    except Exception as e:
        logger.error(f"[Blocco 1 FS] Errore conversione PDF: {e}")
        # Rimuove file parziale se esiste
        if md_path.exists():
            md_path.unlink()
        return None


# ---------------------------------------------------------------------------
# Blocco 2: Verifica LanceDB
# ---------------------------------------------------------------------------


def _paese_already_indexed(paese: str, vector_db) -> bool:
    """
    Ritorna True se il paese è già presente in LanceDB.
    In caso di errore, ritorna False e procede con l'embedding.
    """
    try:
        if not vector_db.exists():
            logger.debug("[Blocco 2 LanceDB] Database non esiste. Procedo con embedding.")
            return False

        results = vector_db.search(
            query=f"informazioni su {paese}",
            limit=1,
            filters={"paese": paese},
        )
        if results:
            logger.debug(f"[Blocco 2 LanceDB] '{paese}' già indicizzato.")
            return True

        logger.debug(f"[Blocco 2 LanceDB] '{paese}' non trovato. Procedo con embedding.")
        return False

    except Exception as e:
        logger.warning(f"[Blocco 2 LanceDB] Errore verifica ({e}). Procedo comunque con embedding.")
        return False


# ---------------------------------------------------------------------------
# Chunking ed Embedding
# ---------------------------------------------------------------------------


def _chunk_and_embed(md_path: Path, paese: str, vector_db, knowledge_base: Knowledge) -> int:
    """
    Esegue chunking fisso ed embedding del file Markdown.

    Ritorna il numero di chunk indicizzati, oppure 0 in caso di errore.
    I chunk vengono contati prima dell'inserimento per avere un valore accurato
    indipendente dall'implementazione interna di knowledge_base.insert().
    """
    base_metadata = {
        "paese": paese,
        "fonte": "Viaggiare Sicuri",
        "source_file": md_path.name,
    }

    try:
        chunker = FixedSizeChunking(chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP)

        # Conta i chunk prima dell'inserimento
        md_text = md_path.read_text(encoding="utf-8")
        doc = Document(name=md_path.name, content=md_text, meta_data=base_metadata)
        chunks = chunker.chunk(doc)

        if not chunks:
            logger.warning("[Embedding] Nessun chunk generato.")
            return 0

        logger.debug(f"[Embedding] {len(chunks)} chunk da indicizzare...")

        reader = MarkdownReader(chunking_strategy=chunker, chunk=True)
        knowledge_base.insert(path=str(md_path), metadata=base_metadata, reader=reader)

        logger.debug(f"[Embedding] Completato: {len(chunks)} chunk indicizzati.")
        return len(chunks)

    except Exception as e:
        logger.error(f"[Embedding] Errore: {e}")
        return 0


# ---------------------------------------------------------------------------
# Entry point principale
# ---------------------------------------------------------------------------


def process_and_embed_document(
    file_path: str,
    vector_db=None,
    knowledge_base: Optional[Knowledge] = None,
) -> dict:
    """
    Elabora un documento PDF dalla conversione all'indicizzazione,
    applicando controlli di idempotenza per evitare duplicazioni.

    Pipeline:
      1. Valida il file (deve essere un PDF con nome = paese, es. Italia.pdf)
      2. [Blocco 1 FS]  Verifica se .md esiste, altrimenti converte
      3. [Blocco 2 DB]  Verifica se il paese è già in LanceDB
      4. Chunking, embedding e upsert

    Args:
        file_path:      Percorso assoluto al file PDF.
        vector_db:      Istanza di LanceDb (se None, usa quella dell'agente).
        knowledge_base: Istanza di Knowledge (se None, usa quella dell'agente).

    Returns:
        Dict con chiavi: status, message, country, markdown_file, chunks_created.
    """
    # Import lazy giustificato: evita dipendenza circolare con il modulo agente
    if vector_db is None or knowledge_base is None:
        from agents.security_expert_agent import _knowledge_base, _vector_db
        if vector_db is None:
            vector_db = _vector_db
        if knowledge_base is None:
            knowledge_base = _knowledge_base

    pdf_path = Path(file_path)

    # 1. Validazione
    if not pdf_path.exists():
        return {"status": "error", "message": f"File non trovato: {file_path}"}
    if pdf_path.suffix.lower() != ".pdf":
        return {"status": "error", "message": f"File non è un PDF: {file_path}"}

    # Il nome del file è il paese (Italia.pdf → "Italia")
    paese = pdf_path.stem.title()
    logger.debug(f"[Inizio] Elaborazione '{paese}' da {pdf_path.name}")

    # 2. Blocco 1: ottieni (o genera) il Markdown
    md_path = _get_or_convert_markdown(pdf_path)
    if md_path is None:
        return {"status": "error", "message": f"Errore nella conversione PDF: {pdf_path.name}", "country": paese}

    # 3. Blocco 2: verifica idempotenza su LanceDB
    if _paese_already_indexed(paese, vector_db):
        logger.debug(f"[Idempotenza] '{paese}' già indicizzato. Nessuna azione.")
        return {
            "status": "idempotent",
            "message": f"'{paese}' già indicizzato. Nessuna azione eseguita.",
            "country": paese,
            "markdown_file": md_path.name,
        }

    # 4. Chunking ed embedding
    chunks_created = _chunk_and_embed(md_path, paese, vector_db, knowledge_base)
    if chunks_created == 0:
        return {"status": "error", "message": "Errore durante embedding o nessun chunk generato.", "country": paese}

    logger.debug(f"[Completamento] '{paese}' indicizzato con successo. {chunks_created} chunk.")
    return {
        "status": "success",
        "message": f"'{paese}' elaborato e indicizzato con successo.",
        "country": paese,
        "markdown_file": md_path.name,
        "chunks_created": chunks_created,
    }


# ---------------------------------------------------------------------------
# Startup: caricamento documenti al boot
# ---------------------------------------------------------------------------


def startup_load_documents() -> None:
    """
    Carica e indicizza tutti i PDF presenti nella cartella configurata nel .env.
    Da chiamare una sola volta al boot dell'applicazione.

    Logga un riepilogo finale con contatori di successi, idempotenti ed errori.
    """
    # Import lazy: stessa giustificazione di process_and_embed_document
    from agents.security_expert_agent import _knowledge_base, _vector_db

    pdf_dir = _get_pdf_dir()
    pdf_files = sorted(pdf_dir.glob("*.pdf"))

    if not pdf_files:
        logger.debug(f"[Startup] Nessun PDF trovato in '{pdf_dir.name}/'")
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
