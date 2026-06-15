"""
Coordinator Agent
============================================
Architettura:
  - Team Agno con TeamMode.coordinate
  - Model:  Gemini
  - Members: Safety Expert, Scout Agent
  - Tools:   invia_email(), ReasoningTools 
  - Storage: SqliteDb per persistenza sessioni
"""

from __future__ import annotations

import os
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from agno.db.sqlite import SqliteDb
from agno.models.google import Gemini
from agno.team import Team
from agno.team.mode import TeamMode
from ai.guardrails.prompt_injection_it import prompt_injection_guardrail
from ai.guardrails.pii_it import pii_guardrail
from agno.tools import tool
from agno.tools.reasoning import ReasoningTools
from dotenv import load_dotenv

from ai.agents.scout_agent import create_scout_agent
from ai.agents.security_expert_agent import create_safety_expert
from ai.prompts.coordinator_prompt import (
    COORDINATOR_REASONING_FEW_SHOT,
    build_coordinator_instructions,
    build_invia_email_instructions,
)

load_dotenv()

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

DB_CONVERSATIONS_PATH = os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")
CACHE_COORDINATOR_PATH = os.getenv("CACHE_COORDINATOR_PATH", "data/cache/coordinator")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
COORDINATOR_MODEL_ID = os.getenv("COORDINATOR_MODEL", "")
GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")

agno_storage = SqliteDb(session_table="agent_sessions", db_file=DB_CONVERSATIONS_PATH)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465 

EMAIL_HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8">
<style>
  body {{ font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #333; line-height: 1.6; background: #f4f7f6; margin: 0; padding: 0; }}
  .wrap {{ max-width: 600px; margin: 20px auto; background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 10px rgba(0,0,0,.1); }}
  .head {{ background: #2c3e50; color: #fff; padding: 20px; text-align: center; }}
  .head h1 {{ margin: 0; font-size: 24px; letter-spacing: 1px; }}
  .body {{ padding: 30px; }}
  .body h2, .body h3 {{ color: #2c3e50; border-bottom: 2px solid #ecf0f1; padding-bottom: 5px; margin-top: 25px; }}
  .body ul {{ padding-left: 20px; }} .body li {{ margin-bottom: 10px; }}
  .foot {{ background: #ecf0f1; color: #7f8c8d; text-align: center; padding: 15px; font-size: 12px; }}
</style></head>
<body>
  <div class="wrap">
    <div class="head"><h1>AiTravelPlanner</h1></div>
    <div class="body">{corpo}</div>
    <div class="foot"><p>Riepilogo automatico generato dal tuo assistente di viaggio AI.</p></div>
  </div>
</body></html>"""


# ---------------------------------------------------------------------------
# Tool: invia_email
# ---------------------------------------------------------------------------
@tool(
    name="invia_email",
    description="Invia email di riepilogo finale del viaggio al destinatario.",
    show_result=False,
    stop_after_tool_call=False,
    instructions=build_invia_email_instructions(),
)
def invia_email(destinatario: str, oggetto: str, corpo: str) -> str:
    """Invia un'email tramite SMTP Gmail inserendo il contenuto in un template HTML."""
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        return "ERRORE: GMAIL_ADDRESS o GMAIL_APP_PASSWORD mancanti nel .env."

    html_content = EMAIL_HTML_TEMPLATE.format(corpo=corpo)
    testo_plain = (
        corpo.replace("<br>", "\n").replace("<strong>", "").replace("</strong>", "")
    )

    try:
        msg = MIMEMultipart("alternative")
        msg["From"], msg["To"], msg["Subject"] = GMAIL_ADDRESS, destinatario, oggetto
        msg.attach(MIMEText(testo_plain, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.sendmail(GMAIL_ADDRESS, destinatario, msg.as_string())

        logger.info(f"[Email] Inviata a {destinatario}")
        return (
            f"Email inviata a {destinatario}. Oggetto: {oggetto}. Controlla anche spam."
        )

    except smtplib.SMTPAuthenticationError as e:
        logger.error(f"[Email] Auth fallita: {e}")
        return "Autenticazione SMTP fallita. Verifica credenziali e App Password Gmail."
    except Exception as e:
        logger.error(f"[Email] Errore: {e}")
        return f"Errore imprevisto durante l'invio: {e}"


def create_coordinator_agent(
    user_id: int,
    session_id: str,
    model_id: str | None = None,
    scout_model_id: str | None = None,
    safety_model_id: str | None = None,
) -> Team:
    """Crea il Coordinator Agent."""
    try:
        if not GOOGLE_API_KEY:
            raise ValueError("GOOGLE_API_KEY non trovata nel .env.")

        logger.info(f"[Coordinator] Init per utente {user_id}")
        scout = create_scout_agent(model_id=scout_model_id)
        safety_expert = create_safety_expert(model_id=safety_model_id)

        instructions = build_coordinator_instructions()

        travel_team = Team(
            name="AiTravelPlanner Team",
            id="travel-team",
            mode=TeamMode.coordinate,
            model=Gemini(
                id=model_id or COORDINATOR_MODEL_ID,
                api_key=GOOGLE_API_KEY,
                cache_response=True,
                cache_ttl=3600, # 1 ora
                cache_dir=CACHE_COORDINATOR_PATH,
            ),
            members=[safety_expert, scout],
            tools=[
                ReasoningTools(
                    enable_think=True,
                    enable_analyze=True,
                    add_instructions=True,
                    add_few_shot=True,
                    few_shot_examples=COORDINATOR_REASONING_FEW_SHOT,
                ),
                invia_email,
            ],
            instructions=instructions,
            db=agno_storage,
            session_id=session_id,
            user_id=str(user_id),
            delegate_to_all_members=True,
            add_history_to_context=True,
            num_history_runs=10,
            share_member_interactions=True,
            markdown=True,
            show_members_responses=True,
            debug_mode=True,
            pre_hooks=[prompt_injection_guardrail(), pii_guardrail()],
            retries=3,
            exponential_backoff=True,
            cache_session=True,
            add_session_summary_to_context=True,
        )

        return travel_team

    except Exception as e:
        logger.error(f"[Coordinator] Init fallita: {e}")
        raise RuntimeError(f"Impossibile inizializzare il Coordinator Agent: {e}")
