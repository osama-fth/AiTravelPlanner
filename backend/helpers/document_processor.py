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

Utilizzo:
  from helpers.document_processor import process_and_embed_document
  result = process_and_embed_document("/path/to/document.pdf")
"""

from __future__ import annotations

import os
import logging
import time
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
import pymupdf4llm
from agno.knowledge import Knowledge
from agno.knowledge.chunking.fixed import FixedSizeChunking
from agno.knowledge.document import Document

# Logger
logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

load_dotenv()


# ---------------------------------------------------------------------------
# Funzioni helper
# ---------------------------------------------------------------------------


def extract_paese_from_filename(filename: str) -> str:
    """Estrae il nome del paese dal nome del file."""
    name = filename.replace(".md", "").replace(".pdf", "")
    parts = name.split("_")
    if len(parts) > 1 and parts[0].isalpha():
        return parts[0].title()
    return name.replace("_", " ").title()


def ensure_knowledge_dir() -> Path:
    """Crea la cartella knowledge/ (o quella definita nel .env) se non esiste."""
    current_dir = Path(__file__).resolve().parent.parent
    knowledge_folder = os.getenv("KNOWLEDGE_BASE_PATH", "knowledge").strip("/")
    knowledge_dir = current_dir / knowledge_folder
    knowledge_dir.mkdir(parents=True, exist_ok=True)
    return knowledge_dir


def ensure_pdf_dir() -> Path:
    """Crea la cartella knowledge_pdf/ (o quella definita nel .env) se non esiste."""
    current_dir = Path(__file__).resolve().parent.parent
    pdf_folder = os.getenv("PDF_KNOWLEDGE_BASE_PATH", "knowledge_pdf").strip("/")
    pdf_dir = current_dir / pdf_folder
    pdf_dir.mkdir(parents=True, exist_ok=True)
    return pdf_dir


# ---------------------------------------------------------------------------
# Blocco 1: Verifica File System
# ---------------------------------------------------------------------------


def _check_and_get_markdown_path(pdf_path: Path) -> tuple[bool, Path]:
    """
    Verifica se la versione Markdown del PDF esiste già nel file system.

    Args:
        pdf_path: Percorso al file PDF

    Returns:
        (md_exists, md_path): Tuple con boolean e percorso al file .md
    """
    knowledge_dir = ensure_knowledge_dir()
    md_name = pdf_path.stem + ".md"
    md_path = knowledge_dir / md_name

    if md_path.exists():
        logger.debug(f"[Blocco 1 FS] File Markdown già presente: {md_path}")
        return True, md_path
    else:
        logger.debug(f"[Blocco 1 FS] File Markdown non trovato. Proceederò con conversione.")
        return False, md_path


def _convert_pdf_to_markdown(pdf_path: Path, md_path: Path) -> bool:
    """
    Converte un PDF in Markdown usando pymupdf4llm.

    Args:
        pdf_path: Percorso al file PDF
        md_path: Percorso dove salvare il file .md

    Returns:
        True se la conversione è riuscita, False altrimenti
    """
    try:
        logger.debug(f"[Conversione] Inizio conversione: {pdf_path}")
        md_text = pymupdf4llm.to_markdown(str(pdf_path))

        cleaned_text = _clean_markdown_for_rag(md_text)

        with md_path.open("w", encoding="utf-8") as f:
            f.write(cleaned_text)

        logger.info(f"[Conversione] PDF convertito con successo in Markdown. File salvato in: {md_path}")
        return True
    except Exception as e:
        logger.error(f"[Conversione] Errore durante la conversione PDF: {e}")
        return False


# ---------------------------------------------------------------------------
# Blocco 2: Verifica LanceDB
# ---------------------------------------------------------------------------


def _check_paese_in_db(
    paese: str,
    vector_db,
) -> bool:
    """
    Verifica se un paese è già indicizzato in LanceDB.

    Args:
        paese: Nome del paese
        vector_db: Istanza di LanceDb

    Returns:
        True se il paese è già nel DB, False altrimenti
    """
    try:
        if not vector_db.exists():
            logger.debug("[Blocco 2 LanceDB] Database non esiste ancora. Proceederò con embedding.")
            return False

            paese_clean = paese.title()
        # Ricerca semplice filtrando per metadato paese
        results = vector_db.search(
                query=f"informazioni su {paese}",
            limit=1,
                filters={"paese": paese},
        )

        if results and len(results) > 0:
            logger.debug(
                f"[Blocco 2 LanceDB] Paese '{paese}' già indicizzato in LanceDB. "
                f"Interruzione della pipeline."
            )
            return True
        else:
            logger.debug(f"[Blocco 2 LanceDB] Paese '{paese}' non trovato. Proceederò con embedding.")
            return False

    except Exception as e:
        logger.warning(
            f"[Blocco 2 LanceDB] Errore durante la verifica in LanceDB: {e}. "
            f"Procederò comunque con l'embedding."
        )
        return False


# ---------------------------------------------------------------------------
# Chunking e Embedding (Fixed Chunking)
# ---------------------------------------------------------------------------


CHUNK_SIZE = 800
CHUNK_OVERLAP = 100


def _clean_markdown_for_rag(text: str) -> str:
    """Mantiene solo le sezioni utili a visti/salute/sicurezza."""
    keep_prefixes = (
        "documenti",
        "visti",
        "requisiti di ingresso",
        "situazione sanitaria",
        "vaccin",
        "salute",
        "sicurezza",
        "avvertenze",
        "aree di particolare cautela",
        "rischio terrorismo",
    )
    drop_prefixes = (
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

    lines = text.splitlines()
    out_lines: list[str] = []
    keep_section = True

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip().lower()
            title = title.strip("* ")
            if title.startswith(drop_prefixes):
                keep_section = False
            elif title.startswith(keep_prefixes):
                keep_section = True
            elif title in {"in primo piano"}:
                keep_section = True
            else:
                keep_section = keep_section

        if keep_section:
            out_lines.append(line)

    cleaned = "\n".join(out_lines).strip()
    return cleaned if cleaned else text


def _build_fixed_chunker() -> FixedSizeChunking:
    """Crea un chunker a dimensione fissa (caratteri) con overlap."""
    return FixedSizeChunking(chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP)


def _fixed_chunk_markdown(
    text: str,
    source_file: str,
    chunker,
    base_metadata: dict,
) -> list[Document]:
    """
    Applica il chunking fisso a un documento Markdown.

    Args:
        text: Testo Markdown
        source_file: Nome del file sorgente
        chunker: Istanza di FixedSizeChunking
        base_metadata: Metadati da preservare sui chunk

    Returns:
        Lista di Document chunkizzati
    """
    doc = Document(
        name=source_file,
        content=text,
        meta_data=base_metadata,
    )
    chunks = chunker.chunk(doc)
    logger.debug(f"[Chunking] Generati {len(chunks)} chunk fissi da '{source_file}'")
    return chunks


def _embed_and_upsert(
    chunks: list[Document],
    vector_db,
    knowledge_base: Knowledge,
    md_path: Path,
    chunker,
    base_metadata: dict,
) -> bool:
    """
    Genera embedding per i chunk e li inserisce in LanceDb via Knowledge.

    Args:
        chunks: Lista di dizionari chunk
        vector_db: Istanza di LanceDb
        knowledge_base: Istanza di Knowledge
        md_path: Percorso al file .md per la Knowledge

    Returns:
        True se l'embedding è riuscito, False altrimenti
    """
    try:
        if not chunks:
            logger.warning("[Embedding] Nessun chunk da indicizzare.")
            return False

        logger.debug(f"[Embedding] Inizio embedding di {len(chunks)} chunk...")

        # Usa Knowledge con MarkdownReader + FixedSizeChunking per preservare metadati
        from agno.knowledge.reader.markdown_reader import MarkdownReader

        reader = MarkdownReader(chunking_strategy=chunker, chunk=True)

        knowledge_base.insert(
            path=str(md_path),
            metadata=base_metadata,
            reader=reader,
        )

        logger.debug(f"[Embedding] Completato. {len(chunks)} chunk indicizzati in LanceDB.")
        return True

    except Exception as e:
        logger.error(f"[Embedding] Errore durante l'embedding: {e}")
        return False


def process_and_embed_document(
    file_path: str,
    vector_db=None,
    knowledge_base: Optional[Knowledge] = None,
) -> dict:
    """
    Elabora un documento PDF dalla conversione all'indicizzazione,
    applicando controlli di idempotenza per evitare duplicazioni.

    Pipeline:
      1. Valida il file
      2. [Blocco 1 FS] Verifica se .md esiste già
      3. Se no, converte PDF → Markdown
      4. Estrae metadati (paese)
      5. [Blocco 2 LanceDB] Verifica se il paese è già indicizzato
      6. Se no, esegue chunking, embedding e upsert

    Args:
        file_path: Percorso assoluto al file PDF
        vector_db: Istanza di LanceDb (se None, la crea automaticamente)
        knowledge_base: Istanza di Knowledge (se None, la crea automaticamente)

    Returns:
        Dizionario con stato, metadati e informazioni del processo
    """

    # Lazy import per evitare dipendenze circolari
    if vector_db is None or knowledge_base is None:
        from agents.security_expert_agent import _vector_db, _knowledge_base

        if vector_db is None:
            vector_db = _vector_db
        if knowledge_base is None:
            knowledge_base = _knowledge_base

    pdf_path = Path(file_path)

    # 1. Validazione del file
    if not pdf_path.exists():
        logger.error(f"[Validazione] File non trovato: {file_path}")
        return {
            "status": "error",
            "message": f"File non trovato: {file_path}",
        }

    if not pdf_path.suffix.lower() == ".pdf":
        logger.error(f"[Validazione] File non è un PDF: {file_path}")
        return {
            "status": "error",
            "message": f"File non è un PDF: {file_path}",
        }

    logger.debug(f"[Inizio] Elaborazione documento: {pdf_path.name}")

    # Estrai il paese dal nome del file
    paese = extract_paese_from_filename(pdf_path.name).title()
    logger.debug(f"[Metadati] Paese estratto: {paese}")

    # 2. Blocco 1: Verifica File System
    md_exists, md_path = _check_and_get_markdown_path(pdf_path)

    if not md_exists:
        # Converti PDF a Markdown
        success = _convert_pdf_to_markdown(pdf_path, md_path)
        if not success:
            return {
                "status": "error",
                "message": f"Errore nella conversione PDF: {pdf_path.name}",
                "country": paese,
            }

    # 3. Blocco 2: Verifica LanceDB
    paese_already_indexed = _check_paese_in_db(paese, vector_db)

    if paese_already_indexed:
        logger.debug(
            f"[Idempotenza] Documento '{paese}' già elaborato. "
            f"Saltata l'indicizzazione per evitare duplicati."
        )
        return {
            "status": "idempotent",
            "message": f"Documento '{paese}' già indicizzato. Nessuna azione eseguita.",
            "country": paese,
            "markdown_file": md_path.name,
        }

    # 4. Chunking
    with md_path.open("r", encoding="utf-8") as f:
        md_text = f.read()

    base_metadata = {
        "paese": paese,
        "fonte": "Viaggiare Sicuri",
        "source_file": md_path.name
    }

    chunker = _build_fixed_chunker()
    chunks = _fixed_chunk_markdown(md_text, md_path.name, chunker, base_metadata)

    if not chunks:
        logger.error("[Chunking] Nessun chunk generato.")
        return {
            "status": "error",
            "message": "Errore: nessun chunk generato dal documento.",
            "country": paese,
        }

    # 5. Embedding e Upsert
    success = _embed_and_upsert(chunks, vector_db, knowledge_base, md_path, chunker, base_metadata)

    if not success:
        return {
            "status": "error",
            "message": "Errore durante l'embedding del documento.",
            "country": paese,
        }

    logger.debug(f"[Completamento] Elaborazione riuscita per '{paese}'. {len(chunks)} chunk indicizzati.")

    return {
        "status": "success",
        "message": f"Documento '{paese}' elaborato e indicizzato con successo.",
        "country": paese,
        "markdown_file": md_path.name,
        "chunks_created": len(chunks),
        "categories": [c.meta_data.get("categoria", "N/A") for c in chunks],
    }


# ---------------------------------------------------------------------------
# Startup: Caricamento Documenti al Boot
# ---------------------------------------------------------------------------

def startup_load_documents() -> None:
    """
    Carica e indicizza tutti i PDF presenti nella cartella definita nel .env al boot.
    Da chiamare una sola volta al startup dell'applicazione.
    """
    from agents.security_expert_agent import _vector_db, _knowledge_base

    pdf_dir = ensure_pdf_dir()

    if not pdf_dir.exists() or not list(pdf_dir.glob("*.pdf")):
        logger.debug(f"[Startup] Nessun PDF trovato in {pdf_dir.name}/")
        return

    pdf_files = sorted(pdf_dir.glob("*.pdf"))
    logger.debug(f"[Startup] Elaborazione {len(pdf_files)} PDF...")

    for pdf_file in pdf_files:
        try:
            result = process_and_embed_document(str(pdf_file), _vector_db, _knowledge_base)
            status = "✓" if result["status"] == "success" else "⊘" if result["status"] == "idempotent" else "✗"
            logger.debug(f"[Startup] {status} {pdf_file.name}: {result.get('message', '')}")
        except Exception as e:
            logger.error(f"[Startup] ✗ {pdf_file.name}: {e}")
        time.sleep(1)

    logger.debug("[Startup] Elaborazione documenti completata")
