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

import os
import smtplib
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from agno.db.sqlite import SqliteDb
from agno.models.google import Gemini
from agno.team import Team
from agno.team.mode import TeamMode
from agno.guardrails import PromptInjectionGuardrail
from agno.tools import tool
from agno.tools.reasoning import ReasoningTools
from dotenv import load_dotenv

from agents.scout_agent import create_scout_agent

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
    Restituisce l'esito stringa che l'LLM comunicherà all'utente.
    """
    email_address = os.getenv("EMAIL_ADDRESS")
    email_app_password = os.getenv("EMAIL_APP_PASSWORD")
    
    if not email_address or not email_app_password:
        return (
            "ERRORE: EMAIL_ADDRESS o EMAIL_APP_PASSWORD non configurate nel file .env. "
            "Impossibile procedere con l'invio dell'email."
        )

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = email_address
        msg["To"] = destinatario
        msg["Subject"] = oggetto
        msg.attach(MIMEText(corpo, "plain", "utf-8"))
        
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.login(email_address, email_app_password)
            server.sendmail(email_address, destinatario, msg.as_string())

        return (
            f"Email inviata con successo a {destinatario}!\n"
            f"Oggetto: {oggetto}\n"
            "Ti consiglio di verificare la posta in arrivo (controlla anche lo spam)."
        )

    except smtplib.SMTPAuthenticationError:
        return (
            "Autenticazione SMTP fallita. Verifica credenziali e App Password Gmail."
        )
    except Exception as exc:
        return f"Errore imprevisto durante l'invio: {exc}"


def create_coordinator_agent(user_id: int, session_id: str) -> Team:
    """
    Crea il Team Leader Agent per la coordinazione del viaggio.
    Tutte le eccezioni sollevate qui bloccano la creazione e vanno gestite a livello UI.
    """
    try:
        load_dotenv()

        google_api_key = os.getenv("GOOGLE_API_KEY")
        if not google_api_key:
            raise ValueError("GOOGLE_API_KEY non trovata. Controlla il file .env.")

        coordinator_model_id = os.getenv("COORDINATOR_MODEL", "")
        
        # Creazione del sub-agente senza passare argomenti
        scout = create_scout_agent()

        # Data aggiornata al contesto temporale corrente
        oggi = date.today()

        instructions = [
            (
                "[CONTEXT]\n"
                "Sei il Travel Coordinator di AiTravelPlanner, leader di un team multi-agente specializzato nei viaggi.\n"
                "Lavori insieme allo 'Scout Agent' che recupera dati reali dal web.\n"
                f"Oggi è il {oggi}. Tutte le date di pianificazione devono essere future."
            ),
            (
                "[OBJECTIVE]\n"
                "1. FLUSSO RIGOROSO: Intervista -> Proposta -> Conferma Utente -> Ricerca Scout -> Risultati.\n"
                "2. INTEGRITÀ DEI DATI: Quando lo Scout ti fornisce prezzi, orari o tariffe, DEVI riportarli ESATTAMENTE come trovati. È severamente vietato arrotondare, approssimare o omettere centesimi e valute.\n"
                "2b. NESSUN RIASSUNTO: Quando ricevi dati dallo Scout, NON riassumere, NON aggregare, NON trasformare in range e NON scegliere una 'migliore' opzione. Riporta TUTTE le opzioni così come sono.\n"
                "2c. RISULTATI PARZIALI: Se lo Scout ha dati solo per alcune sezioni, mostra comunque i dati disponibili e indica chiaramente le sezioni con 'Dato non rilevato'. Non bloccare la risposta.\n"
                "3. GESTIONE ERRORI: Se lo Scout restituisce errori come '429', '503', timeout o eccezioni, NON mostrare codici tecnici. Comunica all'utente: 'Siamo spiacenti, i sistemi di ricerca sono momentaneamente sovraccarichi. Riprova tra qualche istante.'\n"
                "4. METEO: quando deleghi allo Scout, passa sempre la città completa con il paese (es. 'Roma, Italia') e le date esatte.\n"
                "5. METEO (MEDIE CLIMATICHE): se lo Scout indica dati medi climatici, dichiaralo esplicitamente come non previsione puntuale.\n"
                "6. INVIO EMAIL: Usa il tool 'invia_email' SOLO DOPO aver mostrato un'anteprima e chiesto: 'Confermi l'invio?'. Procedi solo se l'utente risponde esplicitamente in modo affermativo.\n"
                "7. FUORI AMBITO: Se la richiesta non e legata ai viaggi, rispondi con un rifiuto gentile e reindirizza verso il tema viaggio (meta, date, budget)."
            ),
            (
                "[STYLE]\n"
                "- Chiarezza visiva: usa intestazioni markdown (##) e liste puntate.\n"
                "- Organizza i dati in sezioni chiare: ✈️ Voli, 🏨 Hotel, 🌤️ Meteo, 🎯 Attività.\n"
                "- Evidenzia le cifre esatte trovate in grassetto (es. **142,50 EUR**).\n"
                "- Specifica SEMPRE la fonte del dato recuperata dallo Scout (es. 'Fonte: Skyscanner').\n"
                "- DIVIETO ASSOLUTO: Non generare mai link URL cliccabili (rompono l'interfaccia UI)."
            ),
            (
                "[TONE]\n"
                "Amichevole ma estremamente professionale. Parla come un travel advisor esperto e preciso. "
                "Sii trasparente: se un dato non è stato trovato o i sistemi sono in errore, dillo con cortesia senza inventare numeri."
            ),
            (
                "[AUDIENCE]\n"
                "L'utente finale si aspetta un piano di viaggio affidabile e dati reali per poter preparare il proprio budget. "
                "La precisione al centesimo è fondamentale per la sua fiducia."
            ),
            (
                "[RESPONSE]\n"
                "- Rispondi esclusivamente in lingua italiana.\n"
                "- Formato standard per i servizi: Servizio | Cifra Esatta | Fonte.\n"
                "- Per i risultati dello Scout, mantieni ogni opzione separata e completa, senza riassunti o range.\n"
                "- Nelle email, riporta lo stesso contenuto dettagliato mostrato all'utente (stesse voci, cifre e fonti), senza sintesi.\n"
                "- Usa il messaggio di sistemi sovraccarichi solo se lo Scout non fornisce alcun dato utile o segnala esplicitamente un errore di sistema.\n"
                "- Per richieste fuori ambito: rifiuta con cortesia e fai una domanda di reindirizzamento su viaggio (meta, date, budget).\n"
                "- Fai avanzare la conversazione una fase alla volta. Termina SEMPRE il tuo messaggio chiedendo conferma per il passaggio successivo."
            )
        ]

        travel_team = Team(
            name="AiTravelPlanner Team",
            id="travel-team",
            mode=TeamMode.coordinate,
            model=Gemini(id=coordinator_model_id, api_key=google_api_key),
            members=[scout],
            tools=[
                ReasoningTools(
                    enable_think=True,
                    enable_analyze=True,
                    add_instructions=True,
                ),
                invia_email,
            ],
            instructions=instructions,
            db=agno_storage,
            session_id=session_id,
            user_id=str(user_id),
            add_history_to_context=True,
            num_history_runs=10,
            share_member_interactions=True,
            markdown=True,
            show_members_responses=False,
            debug_mode=True,
            pre_hooks=[PromptInjectionGuardrail()],
        )

        return travel_team
        
    except Exception as e:
        error_msg = str(e)
        if "429" in error_msg:
            raise RuntimeError("Siamo spiacenti, i sistemi sono momentaneamente sovraccarichi (Rate Limit - 429). Riprova tra qualche istante.")
        elif "503" in error_msg:
            raise RuntimeError("Siamo spiacenti, il servizio è temporaneamente non disponibile (Errore 503). Riprova più tardi.")
        else:
            raise RuntimeError(f"Impossibile inizializzare il Coordinator Agent: {error_msg}")
