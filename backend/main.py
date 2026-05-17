from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

from routers.rt_auth import router as auth_router
from routers.rt_conversation import router as conv_router
from routers.rt_agent import router as agent_router
from routers.rt_rag import router as rag_router
from helpers.db import init_db

app = FastAPI(title="AiTravelPlanner API")

init_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # dev; in prod metti il dominio reale
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/AiTravelPlanner")
app.include_router(conv_router, prefix="/AiTravelPlanner")
app.include_router(agent_router, prefix="/AiTravelPlanner")
app.include_router(rag_router, prefix="/AiTravelPlanner")
