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

from agents.rag_agent import _vector_db, _knowledge_base
from helpers.document_processor import process_and_embed_document

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rt_rag")

# Directory
_current_dir = Path(__file__).resolve().parent.parent
TEMP_DIR = _current_dir / "temp_uploads"
PDF_DIR = _current_dir / "documentazione_pdf"

TEMP_DIR.mkdir(exist_ok=True)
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
    temp_path = TEMP_DIR / raw_name
    pdf_path = PDF_DIR / raw_name

    try:
        # Salva temporaneamente
        with temp_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Sposta nella destinazione
        shutil.move(str(temp_path), str(pdf_path))

        # Elabora
        result = process_and_embed_document(str(pdf_path), _vector_db, _knowledge_base)

        return {
            "status": result.get("status"),
            "country": result.get("country"),
            "chunks": result.get("chunks_created", 0),
            "message": result.get("message"),
        }

    except Exception as e:
        if temp_path.exists():
            temp_path.unlink()
        logger.error(f"Errore upload: {e}")
        raise HTTPException(status_code=500, detail=str(e))
