import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("agno-team")

from routers.auth import router as auth_router
from routers.conversation import router as conv_router
from routers.agent import router as agent_router
from routers.rag import router as rag_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    from db.users import init_db
    from ingestion.document_processor import startup_load_documents

    init_db()

    try:
        startup_load_documents()
    except Exception:
        logger.exception("Caricamento documenti RAG fallito.")

    yield


# App
app = FastAPI(title="AiTravelPlanner API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    expose_headers=["X-Total-Count"],
    max_age=600,
)

app.include_router(auth_router, prefix="/AiTravelPlanner")
app.include_router(conv_router, prefix="/AiTravelPlanner")
app.include_router(agent_router, prefix="/AiTravelPlanner")
app.include_router(rag_router, prefix="/AiTravelPlanner")
