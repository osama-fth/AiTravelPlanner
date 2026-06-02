from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

from api.routers.auth import router as auth_router
from api.routers.conversation import router as conv_router
from api.routers.agent import router as agent_router
from api.routers.rag import router as rag_router
from db.users import init_db
from ingestion.document_processor import startup_load_documents

# Inizializzazione
init_db()
startup_load_documents()

# App
app = FastAPI(title="AiTravelPlanner API")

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
