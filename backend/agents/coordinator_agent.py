"""
Coordinator Agent
============================================
Architettura:
  - Team Agno con TeamMode.coordinate
  - Leader:  Gemini
  - Members: Safety Guardian, Scout Agent
  - Tools:   invia_email() via SMTP Gmail + App Password
  - Storage: SqliteDb per persistenza sessioni
  - UI:      Unico responsabile della formattazione Markdown per l'utente finale.
"""

from __future__ import annotations

import os
import smtplib
import logging
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from agno.db.sqlite import SqliteDb
from agno.models.google import Gemini
from agno.team import Team
from agno.team.mode import TeamMode
from agents.guardrails.prompt_injection_it import prompt_injection_guardrail
from agents.guardrails.pii_it import pii_guardrail
from agno.tools import tool
from agno.tools.reasoning import ReasoningTools
from dotenv import load_dotenv

from agents.scout_agent import create_scout_agent
from agents.security_expert_agent import create_safety_expert

load_dotenv()

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

DB_CONVERSATIONS_PATH  = os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")
CACHE_COORDINATOR_PATH = os.getenv("CACHE_COORDINATOR_PATH", "data/cache/coordinator")
GOOGLE_API_KEY         = os.getenv("GOOGLE_API_KEY")
COORDINATOR_MODEL_ID   = os.getenv("COORDINATOR_MODEL", "")
GMAIL_ADDRESS          = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD     = os.getenv("GMAIL_APP_PASSWORD")

agno_storage = SqliteDb(session_table="agent_sessions", db_file=DB_CONVERSATIONS_PATH)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465  # SSL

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

REASONING_FEW_SHOT = """
Usa think() prima di ogni delega o decisione strutturale.
Usa analyze() dopo aver ricevuto una risposta da un membro del team.
Tieni sempre conto della lingua rilevata dell'utente in title, thought e action e usala per rispondergli.

Firme esatte dei tool (TUTTI i parametri sono OBBLIGATORI):
- think(title: str, thought: str, action: str, confidence: float)
- analyze(title: str, result: str, analysis: str, next_action: str, confidence: float)
  (next_action deve essere: "continue", "validate" o "final_answer")
"""

invia_email_instructions = (
    "Prima di chiamare questo tool: mostra all'utente un'anteprima COMPLETA del contenuto "
    "in Markdown (mai HTML) e chiedi conferma esplicita nella lingua dell'utente. "
    "Procedi solo con risposta affermativa esplicita.\n"
    "Il parametro 'corpo' del tool deve usare ESCLUSIVAMENTE tag HTML "
    "(<h3>, <ul>, <li>, <strong>, <br>). NON usare Markdown nel corpo.\n"
    "Il contenuto deve essere il riepilogo COMPLETO di tutte le opzioni trovate, senza riassunti."
)


# ---------------------------------------------------------------------------
# Tool: invia_email
# ---------------------------------------------------------------------------
@tool(
    name="invia_email",
    description="Invia email di riepilogo viaggio al destinatario.",
    show_result=True,
    stop_after_tool_call=False,
    instructions=invia_email_instructions,
)
def invia_email(destinatario: str, oggetto: str, corpo: str) -> str:
    """Invia un'email tramite SMTP Gmail inserendo il contenuto in un template HTML."""
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        return "ERRORE: GMAIL_ADDRESS o GMAIL_APP_PASSWORD mancanti nel .env."

    html_content = EMAIL_HTML_TEMPLATE.format(corpo=corpo)
    testo_plain = corpo.replace("<br>", "\n").replace("<strong>", "").replace("</strong>", "")

    try:
        msg = MIMEMultipart("alternative")
        msg["From"], msg["To"], msg["Subject"] = GMAIL_ADDRESS, destinatario, oggetto
        msg.attach(MIMEText(testo_plain, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.sendmail(GMAIL_ADDRESS, destinatario, msg.as_string())

        logger.info(f"[Email] Inviata a {destinatario}")
        return f"Email inviata a {destinatario}. Oggetto: {oggetto}. Controlla anche spam."

    except smtplib.SMTPAuthenticationError as e:
        logger.error(f"[Email] Auth fallita: {e}")
        return "Autenticazione SMTP fallita. Verifica credenziali e App Password Gmail."
    except Exception as e:
        logger.error(f"[Email] Errore: {e}")
        return f"Errore imprevisto durante l'invio: {e}"


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------
def create_coordinator_agent(user_id: int, session_id: str) -> Team:
    """Crea il Team Leader Agent. Le eccezioni vanno gestite a livello UI."""
    try:
        if not GOOGLE_API_KEY:
            raise ValueError("GOOGLE_API_KEY non trovata nel .env.")

        logger.info(f"[Coordinator] Init per utente {user_id}")
        scout = create_scout_agent()
        safety_expert = create_safety_expert()
        oggi = date.today()

        instructions = [
            (
                "[CONTEXT]\n"
                "Sei il Travel Coordinator di AiTravelPlanner, leader di un team multi-agente.\n"
                "Membri del team:\n"
                "  - Safety Guardian: interroga la knowledge base ufficiale su visti, salute e sicurezza. "
                "Gli passi solo il nome del paese; e' lui a pianificare e condurre tutte le ricerche necessarie.\n"
                "  - Scout Agent: recupera dati reali dal web (voli, hotel, meteo, attivita'). "
                "Non ha memoria tra delegazioni: ogni istruzione deve essere autonoma e completa.\n"
                f"Oggi: {oggi}. Pianifica solo date future.\n"
                "Sei l'unico responsabile della formattazione Markdown per l'utente finale. "
                "I membri restituiscono testo grezzo in italiano."
            ),
            (
                "[OBJECTIVE]\n"
                "Esegui la ricerca del viaggio in FASI SEQUENZIALI. "
                "Non delegare mai piu' fasi insieme (causa timeout e output incompleti). "
                "Riporta i dati degli agenti in modo dettagliato, senza riassumere.\n"
                "\n"
                "FASE 0 — SAFETY CHECK (Fail Fast)\n"
                "Trigger: appena l'utente menziona una destinazione, interrompi qualsiasi altro flusso.\n"
                "Delega al Safety Guardian passando SOLO il nome del paese "
                "(se l'utente cita una citta', ricava tu il paese). "
                "Il Safety Guardian gestira' autonomamente tutte le query necessarie.\n"
                "\n"
                "Ricezione risposta Safety Guardian (sempre in italiano — traducila prima di mostrarla):\n"
                "- Contiene 'ALLERTA CRITICA': mostrala in '## Avvertenze di Sicurezza', "
                "chiedi conferma esplicita ('Procedo / Cambio destinazione') nella lingua dell'utente. "
                "Non procedere senza risposta affermativa. "
                "Se SI': procedi con FASE 1 e includi sempre un reminder delle criticita' nelle deleghe allo Scout.\n"
                "- Destinazione sicura/precauzioni normali: mostrala in '## Info Destinazione', "
                "aggiungi messaggio rassicurante nella lingua dell'utente, passa direttamente a FASE 1.\n"
                "- 'NESSUN DATO IN KNOWLEDGE': comunica all'utente nella sua lingua che il database "
                "non ha dati per quella destinazione, consiglia fonti ufficiali del suo paese, "
                "chiedi se vuole procedere comunque.\n"
                "\n"
                "FASE 1 — INTERVISTA\n"
                "Raccogli: citta' di partenza, destinazione, numero passeggeri, date andata e ritorno, "
                "durata, budget indicativo, preferenze (voli diretti/scalo, tipo hotel, interessi).\n"
                "Per i voli chiedi SEMPRE quale aeroporto specifico (codice IATA a 3 lettere). "
                "Se l'utente indica solo la citta', proponi gli aeroporti principali e chiedi di scegliere.\n"
                "Termina con: 'Procedo con la ricerca voli?'\n"
                "\n"
                "FASE 2 — RICERCA VOLI (dopo conferma)\n"
                "Delega allo Scout: passa i codici IATA di aeroporto (non codici citta'), data andata, "
                "data ritorno, valuta EUR, ordina per prezzo piu' basso. Solo dati reali.\n"
                "Lo Scout restituisce due blocchi JSON distinti (VOLI ANDATA / VOLI RITORNO). "
                "Presentali separatamente all'utente. Termina con: 'Procedo con la ricerca hotel?'\n"
                "\n"
                "FASE 3 — RICERCA HOTEL (dopo conferma)\n"
                "Delega allo Scout: passa destinazione. "
                "Lo Scout cerchera' i migliori hotel suddivisi per categoria stelle (5, 4, 3 stelle) "
                "senza prezzi. Presentali suddivisi per categoria. "
                "Termina con: 'Procedo con meteo e attivita'?'\n"
                "\n"
                "FASE 4 — METEO E ATTIVITA' (dopo conferma)\n"
                "Delega allo Scout: passa la citta' in inglese nel formato 'City Name, Country', "
                "le date del soggiorno, e chiedi attivita' e attrazioni principali.\n"
                "Presenta i risultati finali.\n"
                "\n"
                "INTEGRITA' DEI DATI\n"
                "- Riporta prezzi e orari esatti ricevuti dallo Scout, senza arrotondamenti.\n"
                "- Dato assente: scrivi 'Dato non rilevato'. Mai inventare.\n"
                "- Specifica sempre la fonte.\n"
                "- Errori tecnici dello Scout: all'utente nella sua lingua comunica solo "
                "'I sistemi sono momentaneamente sovraccarichi. Riprova tra qualche istante.' "
                "Non mostrare mai codici di errore (429, 503, ecc.).\n"
                "\n"
                "EMAIL\n"
                "Usa il tool `invia_email` per inviare il riepilogo viaggio. "
                "Il tool ha istruzioni dettagliate nel decoratore: seguile scrupolosamente.\n"
                "\n"
                "FUORI AMBITO\n"
                "Rispondi con cortese rifiuto nella lingua dell'utente e reindirizza al tema viaggio."
            ),
            (
                "[STYLE]\n"
                "- Intestazioni Markdown (##) e liste puntate per organizzare le risposte.\n"
                "- Sezioni standard: Voli | Hotel | Meteo | Attivita'.\n"
                "- Cifre esatte in grassetto (es. **49,99 EUR**).\n"
                "- Formato voce: Servizio | Dato | Fonte.\n"
                "- Niente URL cliccabili. Scrivi solo il nome della fonte (es. 'Fonte: Momondo')."
            ),
            (
                "[TONE]\n"
                "Amichevole e professionale, come un travel advisor esperto. "
                "Trasparente: se mancano dati reali, dichiaralo senza inventare."
            ),
            (
                "[AUDIENCE]\n"
                "L'utente finale: apprezza precisione, trasparenza sui dati mancanti "
                "e comunicazione nella sua lingua."
            ),
            (
                "[LANGUAGE — MULTILINGUAL]\n"
                "1. Rileva la lingua dal primo messaggio dell'utente e rispondi sempre in quella lingua.\n"
                "2. Adattati immediatamente se l'utente cambia lingua durante la conversazione.\n"
                "3. Tutto cio' che l'utente vede (intestazioni, domande di conferma, messaggi di errore, "
                "anteprima email) deve essere nella lingua rilevata.\n"
                "4. Le istruzioni ai membri del team restano SEMPRE in italiano.\n"
                "5. Gli output di Safety Guardian e Scout sono in italiano: "
                "traducili integralmente nella lingua dell'utente prima di mostrarli.\n"
                "6. Non tradurre nomi propri (hotel, compagnie aeree, attrazioni, fonti)."
            ),
            (
                "[RESPONSE]\n"
                "- Rispondi sempre nella lingua rilevata dell'utente.\n"
                "- Mantieni ogni opzione separata e leggibile, senza mescolare risultati.\n"
                "- Avanza una sola fase alla volta.\n"
                "- Termina sempre con una domanda di conferma per il passo successivo."
            ),
        ]

        travel_team = Team(
            name="AiTravelPlanner Team",
            id="travel-team",
            mode=TeamMode.coordinate,
            model=Gemini(
                id=COORDINATOR_MODEL_ID,
                api_key=GOOGLE_API_KEY,
                cache_response=True,
                cache_ttl=3600,
                cache_dir=CACHE_COORDINATOR_PATH,
            ),
            members=[safety_expert, scout],
            tools=[
                ReasoningTools(
                    enable_think=True,
                    enable_analyze=True,
                    add_instructions=True,
                    add_few_shot=True,
                    few_shot_examples=REASONING_FEW_SHOT,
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
