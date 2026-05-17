from fastapi import APIRouter, UploadFile, File, HTTPException
import shutil
import os
from pathlib import Path

router = APIRouter(prefix="/rt_rag")

TEMP_DIR = Path("temp_uploads")
TEMP_DIR.mkdir(exist_ok=True)


@router.post("/upload-temp")
async def upload_to_temp(file: UploadFile = File(...)):
    try:        
        raw_name = file.filename or "unknown"
        clean_name = os.path.basename(raw_name)
                
        file_path = TEMP_DIR / clean_name
        
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))