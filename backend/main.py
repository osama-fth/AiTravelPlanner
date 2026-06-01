from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

from routers.rt_auth import router as auth_router
from routers.rt_conversation import router as conv_router
from routers.rt_agent import router as agent_router
from routers.rt_rag import router as rag_router
from helpers.db import init_db
from helpers.document_processor import startup_load_documents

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
