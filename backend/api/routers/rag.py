"""
Router RAG — Document Upload
=============================
POST /rt_rag/upload — Carica PDF, elabora e indicizza in LanceDB
"""

from __future__ import annotations

import os
import shutil
import logging
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from dotenv import load_dotenv

from ai.agents.security_expert_agent import _vector_db, _knowledge_base
from ingestion.document_processor import process_and_embed_document

logger = logging.getLogger("agno")
logger.setLevel(logging.DEBUG)

load_dotenv()

router = APIRouter(prefix="/rt_rag")

# Directory
_current_dir = Path(__file__).resolve().parents[2]
PDF_DIR = _current_dir / os.getenv("PDF_KNOWLEDGE_BASE_PATH", "knowledge_pdf").strip("/")
PDF_DIR.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# POST /rt_rag/upload
# ---------------------------------------------------------------------------
@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    """Carica un PDF, lo elabora e lo indicizza in LanceDB."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Solo file PDF")

    raw_name = os.path.basename(file.filename)
    pdf_path = PDF_DIR / raw_name

    try:
        # Salva direttamente nella destinazione finale
        with pdf_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Elabora
        result = process_and_embed_document(str(pdf_path), _vector_db, _knowledge_base)

        return {
            "status": result.get("status"),
            "country": result.get("country"),
            "chunks": result.get("chunks_created", 0),
            "message": result.get("message"),
        }

    except Exception as e:
        if pdf_path.exists():
            pdf_path.unlink()
        logger.error(f"[Upload] Errore upload documento: {e}")
        raise HTTPException(status_code=500, detail=str(e))
