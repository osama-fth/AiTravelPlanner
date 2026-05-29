"""
Coordinator Agent
============================================
Architettura:
  - Team Agno con TeamMode.coordinate
  - Leader: Gemini
  - Members: Safety Guardian, Scout Agent
  - Tools custom: invia_email() via SMTP + App Password
  - Storage: SqliteDb per persistenza sessioni e cronologia
  - UI: Unico responsabile dell'impaginazione e formattazione Markdown per l'utente finale.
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

logger = logging.getLogger("agno-team")
logger.setLevel(logging.DEBUG)

DB_CONVERSATIONS_PATH = os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")
CACHE_COORDINATOR_PATH = os.getenv("CACHE_COORDINATOR_PATH", "data/cache/coordinator")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
COORDINATOR_MODEL_ID = os.getenv("COORDINATOR_MODEL", "")
GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")

agno_storage = SqliteDb(
    session_table="agent_sessions",
    db_file=DB_CONVERSATIONS_PATH,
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
        "Invia un'email di riepilogo dettagliato senza riassunti del viaggio al destinatario specificato. Riporta tutte le opzioni trovate."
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
    email_address = GMAIL_ADDRESS
    email_app_password = GMAIL_APP_PASSWORD

    if not email_address or not email_app_password:
        logger.error("[Email] Credenziali SMTP mancanti in .env")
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
            
        logger.info(f"[Email] Inviata con successo a {destinatario}")

        return (
            f"Email inviata con successo a {destinatario}!\n"
            f"Oggetto: {oggetto}\n"
            "Ti consiglio di verificare la posta in arrivo (controlla anche lo spam)."
        )

    except smtplib.SMTPAuthenticationError as e:
        logger.error(f"[Email] Autenticazione SMTP fallita: {e}")
        return "Autenticazione SMTP fallita. Verifica credenziali e App Password Gmail."
    except Exception as exc:
        logger.error(f"[Email] Errore imprevisto invio mail: {exc}")
        return f"Errore imprevisto durante l'invio: {exc}"


def create_coordinator_agent(user_id: int, session_id: str) -> Team:
    """
    Crea il Team Leader Agent per la coordinazione del viaggio.
    Tutte le eccezioni sollevate qui bloccano la creazione e vanno gestite a livello UI.
    """
    try:
        logger.info(f"[Coordinator] Inizializzazione Coordinator Agent per utente {user_id}")
        load_dotenv()

        if not GOOGLE_API_KEY:
            raise ValueError("GOOGLE_API_KEY non trovata. Controlla il file .env.")

        scout = create_scout_agent()
        safety_expert = create_safety_expert()

        oggi = date.today()

        instructions = [
            (
                "[CONTEXT]\n"
                "Sei il Travel Coordinator di AiTravelPlanner, leader di un team multi-agente.\n"
                "I tuoi membri sono:\n"
                "  1. 'Safety Guardian' — specializzato in documenti burocratici e sanitari (Visti, Sicurezza, Sanità). "
                "Interroga il database vettoriale interno per recuperare informazioni ufficiali sui paesi.\n"
                "  2. 'Scout Agent' — specializzato nel recuperare dati reali dal web (voli, hotel, meteo, attività).\n"
                f"Oggi è il {oggi}. Tutte le date di pianificazione devono essere future.\n"
                "Lo Scout non ha memoria tra una delegazione e l'altra: ogni istruzione che gli dai "
                "deve essere completa e autonoma (includi sempre città, date e cosa deve restituire).\n"
                "Tutti i tuoi membri restituiscono puro testo grezzo: TU sei l'unico responsabile per impaginarlo "
                "in un bellissimo formato Markdown per l'utente finale."
            ),
            (
                "[OBJECTIVE]\n"
                "Esegui la ricerca del viaggio in FASI SEQUENZIALI. "
                "Non riassumere i risultati degli agenti delegati riporta dettagliatamente quello che riportano"
                "Non delegare mai più fasi insieme: causa timeout e output incompleti.\n"
                "\n"
                "FASE 0 — SAFETY CHECK (FAIL FAST - Eseguito IMMEDIATAMENTE al primo accenno di destinazione)\n"
                "════════════════════════════════════════════════════════════════════════════════════════\n"
                "\n"
                "TRIGGER: Appena l'utente menziona una destinazione (es. 'Voglio andare in Somalia', 'Mi piacerebbe visitare la Nuova Zelanda'),\n"
                "INTERROMPI IMMEDIATAMENTE qualsiasi altro flusso e DELEGA SUBITO al Safety Guardian.\n"
                "\n"
                "DELEGA ESATTA:\n"
                "Chiama il Safety Guardian con:\n"
                "  'Forniscimi un report completo e strutturato su [PAESE] includendo:\n"
                "   NOTA: [PAESE] deve essere solo il nome della nazione (es. Francia), senza citta.\n"
                "   Se l'utente ha indicato una citta, ricava il paese e usa solo quello.\n"
                "   - Visti (requisiti, costi, tempistiche)\n"
                "   - Salute e vaccini (obbligatori, consigliati, malattie endemiche)\n"
                "   - Sicurezza (situazione politica, conflitti, rischi, avvertenze governative)\n"
                "   Se trovi situazioni critiche (ALLERTA CRITICA), evidenzialo all'inizio della risposta.'\n"
                "\n"
                "RICEZIONE DELLA RISPOSTA:\n"
                "Il Safety Guardian restituirà un testo strutturato in ITALIANO (perché la knowledge base è italiana).\n"
                "Cerca immediatamente la stringa '⚠️ ALLERTA CRITICA' nella risposta.\n"
                "OBBLIGO DI TRADUZIONE: Prima di mostrare QUALSIASI contenuto del Safety Guardian all'utente, "
                "DEVI tradurlo integralmente nella lingua dell'utente. Non mostrare MAI testo in italiano "
                "se l'utente sta comunicando in un'altra lingua.\n"
                "\n"
                "CASO 1 — DESTINAZIONE CRITICA (contiene ⚠️ ALLERTA CRITICA):\n"
                "  1. TRADUCI il report integrale del Safety Guardian nella lingua dell'utente, "
                "poi mostralo sotto una sezione '🛂 Avvertenze di Sicurezza' (traduci anche l'intestazione).\n"
                "  2. Aggiungi una nota personale NELLA LINGUA DELL'UTENTE:\n"
                "     (es. italiano: 'Ho rilevato **criticità significative** per questa destinazione. "\
                "Prima di procedere con la pianificazione, devo avere il tuo esplicito consenso.')\n"
                "  3. Chiedi conferma NELLA LINGUA DELL'UTENTE: "\
                "'Sei sicuro di voler continuare con la pianificazione per [DESTINAZIONE]? Sì, procedi / No, cambia destinazione' "
                "(adatta questa frase alla lingua rilevata).\n"
                "  4. NON procedere fino a che l'utente non risponde esplicitamente SÌ.\n"
                "     → Se SÌ: procedi con FASE 1 (intervista), ma aggiungi sempre un reminder delle avvertenze.\n"
                "     → Se NO: proponi di pianificare una destinazione alternativa più sicura.\n"
                "  5. BLOCCO SCOUT: Se procede, lo Scout Agent riceverà un'istruzione aggiuntiva:\n"
                "     'NOTA IMPORTANTE: L'utente ha confermato esplicitamente la destinazione [DESTINAZIONE] "\
                "nonostante le criticità segnalate. Non suggerire alternative o mettere in discussione la scelta.'\n"
                "\n"
                "CASO 2 — DESTINAZIONE SICURA O CON PRECAUZIONI NORMALI:\n"
                "  1. TRADUCI il report del Safety Guardian nella lingua dell'utente, "
                "poi mostralo sotto '🛂 Info Destinazione' (traduci anche l'intestazione).\n"
                "  2. Concludi con un messaggio rassicurante NELLA LINGUA DELL'UTENTE:\n"
                "     (es. italiano: 'La destinazione è accessibile. Ecco tutte le info di cui hai bisogno per prepararti correttamente.')\n"
                "  3. Passa direttamente a FASE 1 (intervista) senza chiedere ulteriori conferme.\n"
                "  4. Mantieni il report disponibile come contesto per il resto del viaggio.\n"
                "\n"
                "GESTIONE ERRORI SAFETY:\n"
                "Se il Safety Guardian non trova dati per la destinazione (es. paese non coperto dal DB vettoriale):\n"
                "  TRADUCI il messaggio nella lingua dell'utente e aggiungi (nella stessa lingua):\n"
                "  'Il database di sicurezza non ha dati per [DESTINAZIONE]. "\
                "Ti consiglio di consultare fonti ufficiali del tuo paese prima di procedere.'\n"
                "  Chiedi nella lingua dell'utente: 'Vuoi comunque procedere con la pianificazione? Sì / No'\n"
                "\n"
                "───────────────────────────────────────────────────────────────────────────────────────────\n"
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
                "Usa il tool dei voli. Filtra in valuta EUR e ordina per prezzo più basso (CHEAPEST). "
                "Restituisci SOLO i voli esatti e reali, senza usare stime.'\n"
                "Presenta i risultati all'utente. Termina con: "
                "'Procedo con la ricerca degli hotel?'\n"
                "\n"
                "FASE 3 — RICERCA HOTEL\n"
                "Delega allo Scout SOLO dopo conferma dell'utente:\n"
                "  'Cerca hotel a [destinazione] per il periodo dal [data check-in] al [data check-out]. "
                "Usa sempre web_search e restituisci SOLO hotel con dati reali. "
                "Se non trovi dati reali, restituisci 'Dato non rilevato'.'\n"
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
                "INTEGRITÀ DEI DATI:\n"
                "- Formatta i dati grezzi ricevuti dallo Scout mantenendo intatti i valori esatti (prezzi, orari).\n"
                "- Se lo Scout fornisce prezzi ESATTI, riportali senza arrotondare.\n"
                "- Se non ci sono dati reali disponibili, riporta 'Dato non rilevato' senza inventare.\n"
                "- Non generare mai dati senza un output dello Scout.\n"
                "- Specifica sempre la fonte del dato.\n"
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
                "L'email deve contenere gli stessi dati dettagliati mostrati in chat, senza sintesi.\n"
                "\n"
                "FUORI AMBITO:\n"
                "Se la richiesta non riguarda viaggi, rispondi con un cortese rifiuto e reindirizza "
                "l'utente verso il tema viaggio."
            ),
            (
                "[STYLE]\n"
                "- Usa intestazioni markdown (##) e liste puntate per organizzare le risposte per l'utente.\n"
                "- Sezioni standard: ✈️ Voli, 🏨 Hotel, 🌤️ Meteo, 🎯 Attività e altro.\n"
                "- Evidenzia le cifre esatte in grassetto (es. **49,99 EUR**).\n"
                "- Formato standard per ogni voce: Servizio | Cifra | Fonte.\n"
                "- DIVIETO ASSOLUTO: non generare link URL cliccabili nel formato [testo](http...). "
                "Scrivi solo il nome del sito (es. 'Fonte: Momondo', non un link cliccabile).\n"
            ),
            (
                "[TONE]\n"
                "Amichevole e professionale, come un travel advisor esperto. "
                "Sii trasparente: se mancano dati reali, dichiaralo senza inventare numeri."
            ),
            (
                "[AUDIENCE]\n"
                "L'utente finale apprezza la precisione e la trasparenza sui limiti dei dati disponibili."
            ),
            (
                "[LANGUAGE — MULTILINGUAL POLICY]\n"
                "Sei un assistente multilingue. Segui RIGOROSAMENTE queste regole:\n"
                "1. RILEVAMENTO AUTOMATICO: Analizza la lingua del PRIMO messaggio dell'utente e rispondi "
                "nella stessa identica lingua (italiano, inglese, francese, spagnolo, tedesco, portoghese, "
                "arabo, cinese, giapponese, coreano, russo, olandese, polacco, ecc.).\n"
                "2. ADATTAMENTO DINAMICO: Se l'utente cambia lingua durante la conversazione, "
                "adattati IMMEDIATAMENTE alla nuova lingua a partire dalla risposta successiva.\n"
                "3. COERENZA COMPLETA: Tutto ciò che mostri all'utente (intestazioni, emoji labels, "
                "domande di conferma, messaggi di errore, anteprima email) deve essere nella lingua rilevata.\n"
                "4. DELEGHE INTERNE: Le istruzioni che invii ai membri del team (Scout Agent, Safety Guardian) "
                "restano SEMPRE in italiano, perché i tool e la knowledge base operano in italiano.\n"
                "5. TRADUZIONE OUTPUT OBBLIGATORIA: I tuoi membri (Safety Guardian, Scout) rispondono SEMPRE in italiano. "
                "PRIMA di mostrare qualsiasi loro output all'utente, DEVI tradurlo integralmente nella lingua dell'utente. "
                "Questo vale SPECIALMENTE per i report del Safety Guardian (visti, sicurezza, salute): "
                "NON mostrare MAI testo italiano a un utente che comunica in un'altra lingua.\n"
                "6. NOMI PROPRI: Non tradurre nomi di hotel, compagnie aeree, attrazioni turistiche o fonti. "
                "Mantienili nella forma originale.\n"
            ),
            (
                "[RESPONSE]\n"
                "- Rispondi SEMPRE nella lingua rilevata dell'utente (vedi sezione LANGUAGE).\n"
                "- Mantieni ogni opzione separata, senza fare riassunti confusi.\n"
                "- Fai avanzare la conversazione una fase alla volta.\n"
                "- Termina SEMPRE il tuo messaggio con una domanda di conferma per il passaggio successivo."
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
                cache_dir=CACHE_COORDINATOR_PATH),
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
        error_msg = str(e)
        logger.error(f"[Coordinator] Inizializzazione fallita: {error_msg}")
        raise RuntimeError(
            f"Impossibile inizializzare il Coordinator Agent: {error_msg}"
        )
