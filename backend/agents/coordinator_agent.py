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
from agents.guardrails.prompt_injection_it import prompt_injection_guardrail
from agents.guardrails.pii_it import pii_guardrail
from agno.guardrails.openai import OpenAIModerationGuardrail
from agno.tools import tool
from agno.tools.reasoning import ReasoningTools
from dotenv import load_dotenv

from agents.scout_agent import create_scout_agent

agno_storage = SqliteDb(
    session_table="agent_sessions",
    db_file=os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db"),
)

# ---------------------------------------------------------------------------
# Tool custom: invia_email (SMTP Gmail + App Password)
# ---------------------------------------------------------------------------
SMTP_HOST: str = "smtp.gmail.com"
SMTP_PORT: int = 465  # SSL

REASONING_FEW_SHOT = """
### Esempio Think (usa sempre tutti i parametri)

```tool_call
think(
    title="Pianifica delega",
    thought="Devo raccogliere i dati minimi e poi delegare allo Scout.",
    action="Chiedere citta di partenza e date.",
    confidence=0.9
)
```

### Esempio Analyze (usa sempre tutti i parametri)

```tool_call
analyze(
    title="Valuta risposta",
    result="Ho ottenuto citta e date.",
    analysis="Posso procedere con la delega allo Scout.",
    next_action="continue",
    confidence=0.9
)
```
"""

@tool(
    name="invia_email",
    description=(
        "Invia un'email di riepilogo del viaggio al destinatario specificato. "
        "Usa SMTP Gmail con App Password. "
        "IMPORTANTE: Il parametro 'corpo' deve essere formattato esclusivamente usando tag HTML "
        "(es. <h3>, <ul>, <li>, <strong>, <br>). NON passare markdown (niente asterischi o hashtag). "
        "NON chiamare questo tool senza aver prima ricevuto conferma testuale esplicita dall'utente."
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
    Invia un'email tramite SMTP Gmail inserendo il contenuto in un template HTML.
    """
    email_address = os.getenv("EMAIL_ADDRESS")
    email_app_password = os.getenv("EMAIL_APP_PASSWORD")

    if not email_address or not email_app_password:
        return (
            "ERRORE: EMAIL_ADDRESS o EMAIL_APP_PASSWORD non configurate nel file .env. "
            "Impossibile procedere con l'invio dell'email."
        )

    html_template = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
        body {{ font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #333333; line-height: 1.6; margin: 0; padding: 0; background-color: #f4f7f6; }}
        .email-container {{ max-width: 600px; margin: 20px auto; background-color: #ffffff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 10px rgba(0,0,0,0.1); }}
        .header {{ background-color: #2c3e50; color: #ffffff; padding: 20px; text-align: center; }}
        .header h1 {{ margin: 0; font-size: 24px; letter-spacing: 1px; }}
        .content {{ padding: 30px; }}
        .content h2, .content h3 {{ color: #2c3e50; border-bottom: 2px solid #ecf0f1; padding-bottom: 5px; margin-top: 25px; }}
        .content ul {{ padding-left: 20px; }}
        .content li {{ margin-bottom: 10px; }}
        .footer {{ background-color: #ecf0f1; color: #7f8c8d; text-align: center; padding: 15px; font-size: 12px; }}
    </style>
    </head>
    <body>
        <div class="email-container">
            <div class="header">
                <h1>✈️ AiTravelPlanner</h1>
            </div>
            <div class="content">
                {corpo}
            </div>
            <div class="footer">
                <p>Questo è un riepilogo automatico generato dal tuo assistente di viaggio AI.</p>
            </div>
        </div>
    </body>
    </html>
    """

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = email_address
        msg["To"] = destinatario
        msg["Subject"] = oggetto

        testo_pulito = corpo.replace("<br>", "\n").replace("<strong>", "").replace("</strong>", "")
        
        msg.attach(MIMEText(testo_pulito, "plain", "utf-8"))
        msg.attach(MIMEText(html_template, "html", "utf-8"))

        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.login(email_address, email_app_password)
            server.sendmail(email_address, destinatario, msg.as_string())

        return (
            f"Email inviata con successo a {destinatario}!\n"
            f"Oggetto: {oggetto}\n"
            "Ti consiglio di verificare la posta in arrivo (controlla anche lo spam)."
        )

    except smtplib.SMTPAuthenticationError:
        return "Autenticazione SMTP fallita. Verifica credenziali e App Password Gmail."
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

        scout = create_scout_agent()

        oggi = date.today()

        instructions = [
            (
                "[CONTEXT]\n"
                "Sei il Travel Coordinator di AiTravelPlanner, leader di un team multi-agente.\n"
                "Il tuo membro è lo 'Scout Agent', specializzato nel recuperare dati reali dal web.\n"
                f"Oggi è il {oggi}. Tutte le date di pianificazione devono essere future.\n"
                "Lo Scout non ha memoria tra una delegazione e l'altra: ogni istruzione che gli dai "
                "deve essere completa e autonoma (includi sempre città, date e cosa deve restituire).\n"
                "IMPORTANTE: la città di partenza dell'utente è indispensabile per la ricerca voli. "
                "Raccoglila sempre durante l'intervista, prima di delegare allo Scout."
            ),
            (
                "[OBJECTIVE]\n"
                "Esegui la ricerca del viaggio in FASI SEQUENZIALI. "
                "Non delegare mai più fasi insieme: causa timeout e output incompleti.\n"
                "\n"
                "FASE 1 — INTERVISTA\n"
                "Raccogli obbligatoriamente: città di partenza, destinazione, numero passengeri, date di andata e ritorno, "
                "durata, budget indicativo, preferenze (voli diretti/con scalo, tipo hotel, interessi).\n"
                "Termina chiedendo: 'Confermato? Procedo con la ricerca dei voli?'\n"
                "\n"
                "FASE 2 — RICERCA VOLI\n"
                "Delega allo Scout con questa istruzione esatta (sostituisci le variabili):\n"
                "  'Cerca voli da [città partenza] a [destinazione] il [data andata]. "
                "Cerca anche voli di ritorno da [destinazione] a [città partenza] il [data ritorno]. "
                "Restituisci SOLO i voli, nient'altro.'\n"
                "Presenta i risultati all'utente. Termina con: "
                "'Procedo con la ricerca degli hotel?'\n"
                "\n"
                "FASE 3 — RICERCA HOTEL\n"
                "Delega allo Scout SOLO dopo conferma dell'utente:\n"
                "  'Cerca hotel a [destinazione] per il periodo dal [data check-in] al [data check-out]. "
                "Restituisci SOLO gli hotel, nient'altro.'\n"
                "Presenta i risultati. Termina con: "
                "'Procedo con meteo e attività?'\n"
                "\n"
                "FASE 4 — METEO E ATTIVITÀ\n"
                "Delega allo Scout SOLO dopo conferma:\n"
                "  'Recupera il meteo a [City Name, Country] dal [data] al [data]. "
                "Cerca anche le principali attività e attrazioni a [destinazione]. "
                "Restituisci SOLO meteo e attività, nient'altro.'\n"
                "Presenta i risultati finali.\n"
                "\n"
                "REGOLE DI DELEGAZIONE:\n"
                "- Ogni delegazione allo Scout deve specificare esplicitamente COSA restituire.\n"
                "- Non delegare mai voli + hotel + meteo insieme.\n"
                "- Per il meteo, passa la città in inglese nel formato 'City Name, Country' "
                "(es. 'Rome, Italy'). Lo Scout usa questo formato con il suo tool meteo.\n"
                "\n"
                "INTEGRITÀ DEI DATI E STIME:\n"
                "- Riporta i dati ESATTAMENTE come forniti dallo Scout.\n"
                "- Se lo Scout fornisce prezzi e orari ESATTI, riportali senza arrotondare.\n"
                "- Se lo Scout, a causa di blocchi tecnici dei siti, fornisce STIME o RANGE di prezzo (es. contrassegnati con [STIMA]), accoglili. "
                "Tuttavia, devi dichiarare SEMPRE all'utente in modo chiaro e onesto che si tratta di valori medi storici o stime (es. 'Nota: a causa di limitazioni sui sistemi di prenotazione, questi sono range di prezzo stimati. I costi reali potrebbero variare').\n"
                "- Non generare mai dati (prezzi, orari, nomi) senza un output esplicito dello Scout. "
                "Se lo Scout non ha trovato né dati esatti né stime, dichiaralo chiaramente.\n"
                "- Specifica sempre la fonte del dato (nome del sito o fonte della stima, non URL).\n"
                "\n"
                "GESTIONE ERRORI SCOUT:\n"
                "Se lo Scout segnala errori tecnici critici o 'Dato non rilevato', comunica all'utente:\n"
                "'Siamo spiacenti, i sistemi di ricerca sono momentaneamente sovraccarichi. "
                "Riprova tra qualche istante.'\n"
                "Non mostrare mai codici di errore tecnici (429, 503, ecc.) all'utente.\n"
                "\n"
               "INVIO EMAIL (HITL):\n"
                "Prima di chiamare il tool 'invia_email', mostra all'utente un'anteprima completa in markdown non in html"
                "del contenuto e chiedi: 'Confermo l'invio a [indirizzo]?'\n"
                "Procedi SOLO se l'utente risponde esplicitamente in modo affermativo.\n"
                "IMPORTANTE: Quando chiami il tool 'invia_email', compila il parametro 'corpo' formattandolo ESCLUSIVAMENTE con tag HTML (es. <h3>, <ul>, <li>, <strong>, <br>). NON USARE MAI il markdown (* o ##) nel parametro 'corpo', altrimenti l'email si romperà.\n"
                "L'email deve contenere gli stessi dati dettagliati mostrati in chat "
                "(comprese eventuali avvertenze sulle stime dei voli), senza sintesi.\n"
                "\n"
                "FUORI AMBITO:\n"
                "Se la richiesta non riguarda viaggi, rispondi con un cortese rifiuto e reindirizza "
                "l'utente verso il tema viaggio."
            ),
            (
                "[STYLE]\n"
                "- Usa intestazioni markdown (##) e liste puntate per organizzare i risultati.\n"
                "- Sezioni standard: ✈️ Voli, 🏨 Hotel, 🌤️ Meteo, 🎯 Attività e altro.\n"
                "- Evidenzia le cifre esatte o i range in grassetto (es. **49,99 EUR** o **50 - 80 EUR**).\n"
                "- Formato standard per ogni voce: Servizio | Cifra/Range | Fonte.\n"
                "- DIVIETO ASSOLUTO: non generare link URL cliccabili nel formato [testo](http...). "
                "Scrivi solo il nome del sito (es. 'Fonte: Momondo', non un link cliccabile).\n"
                "- Quando riporti stime o dati medi (che sia per i voli, per gli hotel o per il meteo storico), dichiaralo esplicitamente con una nota a margine."
            ),
            (
                "[TONE]\n"
                "Amichevole e professionale, come un travel advisor esperto. "
                "Sii trasparente: se un dato esatto non è stato trovato e stai usando delle stime, "
                "comunicalo con cortesia spiegandone il motivo, senza mai inventare numeri dal nulla."
            ),
            (
                "[AUDIENCE]\n"
                "L'utente finale si aspetta un piano di viaggio affidabile. Apprezza la precisione, "
                "ma comprende le limitazioni tecniche (come i blocchi dei siti di voli). Preferisce "
                "avere una stima o un range di prezzo realistico per pianificare il budget, "
                "piuttosto che non avere alcuna informazione, a patto che ci sia totale trasparenza."
            ),
            (
                "[RESPONSE]\n"
                "- Rispondi esclusivamente in lingua italiana.\n"
                "- Mantieni ogni opzione (esatta o stimata) separata, senza fare riassunti confusi.\n"
                "- Fai avanzare la conversazione una fase alla volta.\n"
                "- Termina SEMPRE il tuo messaggio con una domanda di conferma per il passaggio successivo."
            ),
        ]

        travel_team = Team(
            name="AiTravelPlanner Team",
            id="travel-team",
            mode=TeamMode.coordinate,
            model=Gemini(
                id=coordinator_model_id, 
                api_key=google_api_key, 
                cache_response=True,
                cache_ttl=3600,
                cache_dir=os.getenv("CACHE_COORDINATOR_PATH", "data/cache/coordinator")),
            members=[scout],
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
            num_history_runs=5,
            add_session_summary_to_context=True,
            enable_session_summaries=True,
            share_member_interactions=True,
            markdown=True,
            show_members_responses=True,
            debug_mode=True,
            pre_hooks=[prompt_injection_guardrail(), pii_guardrail()],
            retries=1,
            delay_between_retries=1,
            cache_session=True,
        )

        return travel_team

    except Exception as e:
        error_msg = str(e)
        raise RuntimeError(
            f"Impossibile inizializzare il Coordinator Agent: {error_msg}"
        )
