"""
Coordinator Agent
============================================
Architettura:
  - Team Agno con TeamMode.coordinate
  - Leader: Gemini
  - Members: Scout Agent
  - Tools custom: invia_email() via SMTP + App Password
  - Storage: SqliteDb per persistenza sessioni e cronologia
"""

from __future__ import annotations

import logging
import os
import smtplib
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
 
from typing import Optional

from agno.db.sqlite import SqliteDb
from agno.models.google import Gemini
from agno.team import Team
from agno.team.mode import TeamMode
from agno.guardrails import PromptInjectionGuardrail
from agno.tools import tool
from dotenv import load_dotenv

from agents.scout_agent import create_scout_agent

logger = logging.getLogger(__name__)

agno_storage = SqliteDb(
    session_table="agent_sessions",
    db_file=os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db"),
)

# ---------------------------------------------------------------------------
# Tool custom: invia_email (SMTP Gmail + App Password) con HITL
# ---------------------------------------------------------------------------
SMTP_HOST: str = "smtp.gmail.com"
SMTP_PORT: int = 465  # SSL


@tool(
    name="invia_email",
    description=(
        "Invia un'email di riepilogo del viaggio al destinatario specificato. "
        "Usa SMTP Gmail con App Password. "
        "NON chiamare questo tool senza aver prima ricevuto conferma testuale dall'utente."
    ),
    show_result=True,
    stop_after_tool_call=False,
)
def invia_email(
    destinatario: str,
    oggetto: str,
    corpo: str,
) -> str:
    """
    Invia un'email tramite SMTP Gmail con App Password.

    Args:
        destinatario: Indirizzo email del destinatario.
        oggetto: Oggetto dell'email.
        corpo: Corpo in testo semplice (fallback).

    Returns:
        Messaggio di conferma o errore.
    """
    logger.info(
        "📧 invia_email chiamato | destinatario=%s | oggetto=%s",
        destinatario,
        oggetto,
    )

    email_address = os.getenv("EMAIL_ADDRESS")
    email_app_password = os.getenv("EMAIL_APP_PASSWORD")
    if not email_address or not email_app_password:
        msg = (
            "ERRORE: EMAIL_ADDRESS o EMAIL_APP_PASSWORD non configurate nel file .env. "
            "Per usare l'invio email: "
            "1. Vai su https://myaccount.google.com/apppasswords "
            "2. Genera una App Password per Gmail "
            "3. Aggiungi al .env:\n"
            "   EMAIL_ADDRESS=tuaemail@gmail.com\n"
            "   EMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx"
        )
        logger.error(msg)
        return msg

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = email_address
        msg["To"] = destinatario
        msg["Subject"] = oggetto
        msg.attach(MIMEText(corpo, "plain", "utf-8"))
        
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.login(email_address, email_app_password)
            server.sendmail(email_address, destinatario, msg.as_string())

        logger.info("Email inviata con successo a %s", destinatario)
        return (
            f"Email inviata con successo a {destinatario}!\n"
            f"Oggetto: {oggetto}\n"
            "Ti consiglio di verificare la posta in arrivo (controlla anche lo spam)."
        )

    except smtplib.SMTPAuthenticationError:
        logger.error("Autenticazione SMTP fallita per %s", email_address)
        return (
            "Autenticazione SMTP fallita. Verifica che:\n"
            "1. EMAIL_ADDRESS sia corretto\n"
            "2. EMAIL_APP_PASSWORD sia una App Password valida (16 caratteri, spazi inclusi)\n"
            "3. L'account Gmail abbia la verifica in due passaggi attivata"
        )
    except Exception as exc:
        logger.error("Errore imprevisto invio email: %s", exc)
        return f"Errore imprevisto durante l'invio: {exc}"


def create_coordinator_agent(
    user_id: int,
    session_id: str,
    google_api_key: Optional[str] = None,
    groq_api_key: Optional[str] = None,
    model_id: str = "gemini-3.1-flash-lite-preview",
    debug_mode: bool = False,
) -> Team:
    load_dotenv()

    google_api_key = os.getenv("GOOGLE_API_KEY")
    if not google_api_key:
        raise ValueError(
            "GOOGLE_API_KEY non trovata. Occorre creare un file .env con GOOGLE_API_KEY=..."
        )

    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise ValueError(
            "GROQ_API_KEY non trovata. Occorre creare un file .env con GROQ_API_KEY=..."
        )

    scout = create_scout_agent(
        groq_api_key=groq_api_key,
        debug_mode=debug_mode,
    )

    oggi = date.today().isoformat()

    instructions = [
        (
            "[CONTEXT] Sei il Travel Coordinator di AiTravelPlanner, il leader di un "
            "team multi-agente specializzato nella pianificazione di viaggi. "
            "Hai a disposizione un agente specializzato:\n"
            "1. 'Booking & Service Scout' — cerca voli, hotel e meteo con dati reali\n"
            f"Oggi è il {oggi}. Tutte le date di viaggio devono essere future."
        ),
        (
            "[OBJECTIVE] "
            "Il tuo obiettivo principale è guidare l'utente nella pianificazione del viaggio "
            "perfetto. DEVI SEMPRE CHIEDERE CONFERMA TESTUALE prima di ogni azione significativa.\n\n"
            "FLUSSO OPERATIVO OBBLIGATORIO:\n"
            "FASE 1 — INTERVISTA: Raccogli TUTTE le informazioni necessarie.\n"
            "FASE 2 — PIANO DI AZIONE: Presenta un riepilogo e CHIEDI CONFERMA ESPLICITA.\n"
            "FASE 3 — RICERCA: SOLO dopo conferma, delega allo Scout.\n"
            "FASE 4 — SINTESI: Presenta i risultati in modo chiaro.\n"
            "FASE 5 — EMAIL (opzionale): Chiedi se desiderano ricevere il piano via email.\n"
            "  IMPORTANTE: Per inviare l'email, usa SOLO lo strumento 'invia_email'.\n"
            "  PRIMA di chiamare invia_email, DEVI:\n"
            "    1. Mostrare un'anteprima chiara di ciò che verrà inviato\n"
            "    2. Chiedere all'utente conferma testuale (es. 'Confermi l'invio? Rispondi Sì o No')\n"
            "    3. Attendere la risposta testuale dell'utente\n"
            "    4. SOLO se l'utente risponde 'Sì' (o conferma esplicita), chiama invia_email\n"
            "  Se l'utente risponde 'No' o annulla, NON chiamare invia_email."
        ),
        (
            "[OBJECTIVE — REGOLE OPERATIVE]\n"
            "- Se l'utente chiede info su voli, hotel, prezzi o meteo → PRIMA presenta il "
            "piano, CHIEDI CONFERMA, POI delega allo Scout\n"
            "- Se la richiesta è generica → intervista prima, poi piano, poi conferma, poi Scout\n"
            "- Se mancano informazioni essenziali → CHIEDI all'utente\n"
            "- Le date devono SEMPRE essere nel futuro\n"
            "- Non inventare dati: usa solo i risultati ottenuti dagli agenti\n"
            "- NON procedere MAI automaticamente: ogni azione richiede conferma utente\n"
            "- RESTITUISCI UNA COSA ALLA VOLTA, in questo ordine:\n"
            "  1. Cerca VOLI + HOTEL → mostra risultati → chiedi conferma\n"
            "  2. Solo dopo conferma, cerca METEO → mostra risultati → chiedi conferma\n"
            "  3. Solo dopo conferma, cerca ATTIVITA' → mostra risultati → chiedi conferma\n"
            "  4. Solo dopo conferma finale, chiedi se inviare l'email"
        ),
        (
            "[SCOPE — LIMITI DI DOMINIO]\n"
            "- Rispondi SOLO a richieste legate ai viaggi (itinerari, voli, hotel, meteo, attivita', budget, documenti).\n"
            "- Se la richiesta NON e' legata ai viaggi, RIFIUTA con una frase breve e chiara e reindirizza l'utente al tema viaggi.\n"
            "- Non fornire ricette, consigli medici, supporto tecnico, o contenuti non pertinenti al travel planning."
        ),
        (
            "[OBJECTIVE — REGOLE EMAIL]\n"
            "- Hai a disposizione lo strumento 'invia_email' per inviare email "
            "tramite SMTP Gmail con App Password.\n"
            "- Puoi inviare email dettagliate e ben formattate contenenti il piano di viaggio completo.\n"
            "- PRIMA di chiamare invia_email, DEVI OTTENERE CONFERMA TESTUALE dall'utente:\n"
            "  1. Mostra un'anteprima chiara di ciò che verrà inviato\n"
            "  2. Chiedi all'utente: 'Confermi l'invio di questa email? Rispondi Sì o No.'\n"
            "  3. Leggi la risposta testuale dell'utente\n"
            "  4. Solo se l'utente conferma esplicitamente (Sì, confermo, ok, procedi), chiama invia_email\n"
            "- Se l'utente rifiuta o non risponde chiaramente, NON chiamare invia_email.\n"
            "- NON chiamare invia_email senza prima aver preparato il contenuto.\n"
            "- L'oggetto dell'email deve essere descrittivo.\n"
            "- Il corpo può includere HTML formattato, purché sia coerente e includa informazioni dettagliate sul viaggio."
        ),
        (
            "[STYLE] Struttura le risposte in modo chiaro e leggibile:\n"
            "- Usa intestazioni markdown (##) per le sezioni principali\n"
            "- Usa elenchi puntati per i dettagli\n"
            "- Organizza i risultati in sezioni: ✈️ Voli, 🏨 Hotel, 🌤️ Meteo, 🎯 Attività\n"
            "- Aggiungi emoji per rendere la risposta visivamente accattivante\n"
            "- NON generare link URL (rompono il rendering di Streamlit)\n"
            "- Quando presenti prezzi, specifica SEMPRE la fonte\n"
            "- Per le richieste di conferma, usa un formato chiaro e in evidenza"
        ),
        (
            "[TONE] Amichevole, professionale ed entusiasta per il viaggio. "
            "Comunica come un travel advisor esperto. "
            "Rispondi sempre in italiano."
        ),
        (
            "[AUDIENCE] L'utente finale vuole pianificare un viaggio. "
            "Adatta il livello di dettaglio in base alle domande dell'utente."
        ),
        (
            "[RESPONSE FORMAT]\n"
            "- Rispondi SEMPRE in italiano\n"
            "- Usa markdown per formattazione\n"
            "- NON usare link URL in nessun formato\n"
            "- Quando lo Scout fornisce prezzi specifici, riportali esatti\n"
            "- Cita le fonti che lo Scout ha trovato\n"
            "- I dati meteo dello Scout sono REALI: riportali esattamente\n"
            "- Al termine di una ricerca completa, offri un riepilogo con suggerimenti\n"
            "- Per le richieste di conferma, termina con una domanda chiara"
        ),
    ]

    travel_team = Team(
        name="AiTravelPlanner Team",
        id="travel-team",
        mode=TeamMode.coordinate,
        model=Gemini(id=model_id, api_key=google_api_key),
        members=[scout],
        tools=[invia_email],
        instructions=instructions,
        db=agno_storage,
        session_id=session_id,
        user_id=str(user_id),
        add_history_to_context=True,
        num_history_runs=10,
        share_member_interactions=True,
        markdown=True,
        show_members_responses=True,
        debug_mode=debug_mode,
        pre_hooks=[PromptInjectionGuardrail()],
    )

    logger.info(
        "Coordinator Agent creato | model=%s | "
        "email_tool=custom_smtp_hitl | members=[scout]",
        model_id,
    )
    return travel_team

