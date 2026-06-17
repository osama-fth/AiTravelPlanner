# Relazione di Progetto: AiTravelPlanner (Agno Multi-Agent System)

![Agno](https://img.shields.io/badge/Agno-Multi_Agent_Framework-222222?logo=robot&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Svelte](https://img.shields.io/badge/SvelteKit-FF3E00?logo=svelte&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![LanceDB](https://img.shields.io/badge/LanceDB-Serverless_VectorDB-purple)
![Groq](https://img.shields.io/badge/Groq-LPU_Inference-f55036)
![Gemini](https://img.shields.io/badge/Google_Gemini-AI-4285F4)

**Team di Sviluppo:**
* Osama Foutih (Matricola: 20054809)
* Lorenzo Bellotti (Matricola: 20054630)
* Riccardo Negrini (Matricola: 20054675)

---

## 1. Obiettivo del Progetto

Realizzazione di un sistema multi-agente avanzato per la pianificazione di viaggi "end-to-end". L'applicazione unisce la **ricerca live di dati reali** (voli, hotel, meteo) a un robusto sistema **RAG** (Retrieval-Augmented Generation) basato su documenti ministeriali ufficiali ("Viaggiare Sicuri"), al fine di fornire un'esperienza di pianificazione sicura, affidabile e altamente interattiva.

L'architettura si fonda su tre principi cardine:
1. **Bassa latenza**: ottenuta combinando motori di inferenza ottimizzati (Groq) con modelli leggeri (Gemini Flash Lite).
2. **Prevenzione delle allucinazioni**: il Safety Expert Agent opera esclusivamente sulla knowledge base interna, senza accesso al web.
3. **Isolamento dei task**: ogni agente ha un ambito operativo ben definito e tool dedicati, evitando interferenze tra funzionalità.

---

## 2. Architettura AI e Stack Tecnologico Dettagliato

### 2.1 Motori di Inferenza (LLMs)

| Agente | Modello | Provider | Motivazione |
|---|---|---|---|
| **Safety Expert** | `llama-3.1-8b-instant` | Groq | Sfruttando le Language Processing Units di Groq, l'agente è in grado di processare enormi porzioni di contesto recuperate dal Vector DB e generare sintesi con latenze estremamente ridotte. Il modello Llama 3.1 8B è stato scelto per il buon rapporto tra capacità di comprensione e velocità di inferenza. |
| **Travel Coordinator** | `gemini-3.1-flash-lite` | Google | Utilizzato per compiti di reasoning logico (chain-of-thought) e orchestrazione del team. Il modello flash-lite garantisce basse latenze mantenendo buone capacità di ragionamento strutturato, necessarie per gestire il workflow multi-fase e l'invocazione coordinata dei tool. |
| **Scout Agent** | `gemini-3.1-flash-lite` | Google | Utilizzato per l'interazione con tool esterni (ricerca voli, meteo, web). Gemini flash-lite offre un'ottima capacità di function calling e interpretazione di output JSON strutturati. |

Tutti i modelli sono configurabili tramite variabili d'ambiente (`.env`), consentendo il testing con modelli alternativi senza modifiche al codice.

---

### 2.2 Architettura RAG (Retrieval-Augmented Generation)

La knowledge base della sicurezza viaggiatoria è stata ingegnerizzata con una pipeline multi-stadio che trasforma documenti ministeriali in frammenti indicizzati e ricercabili.

#### 2.2.1 Vector Database — LanceDB

**Scelta:** [LanceDB](https://lancedb.github.io/lancedb/) è un database colonnare *serverless* e *zero-copy*.

**Motivazione della scelta:**
- **Serverless**: non richiede un server separato. I dati vengono archiviati in locale nella cartella `/data/lancedb`.
- **Zero-copy reads**: le letture non richiedono copie in memoria, riducendo la latenza di retrieval.
- **Supporto ricerca ibrida nativo**: combina ricerca vettoriale (dense) e keyword (sparse) in un unico engine.
- **Persistenza su file system**: la knowledge base sopravvive ai riavvii senza necessità di re-embedding.

**Configurazione tecnica:**
```python
LanceDb(
    uri="data/lancedb",
    table_name="viaggiare_sicuri",
    embedder=GeminiEmbedder(id="gemini-embedding-2", ...),
    search_type=SearchType.hybrid,     # Ricerca ibrida (vettoriale + keyword)
    distance=Distance.cosine,          # Metrica di distanza coseno
    use_tantivy=False,                 # Indice BM25 integrato
)
```

- **`SearchType.hybrid`**: la ricerca ibrida combina la similarità semantica (embedding coseno) con il matching lessicale (BM25), migliorando il recall su query che contengono termini tecnici specifici (es. "vaccinazioni obbligatorie", "visto turistico").
- **`Distance.cosine`**: la distanza coseno è la metrica standard per embedding normalizzati, poiché misura l'angolo tra vettori indipendentemente dalla magnitudine.

#### 2.2.2 Modello di Embedding — `gemini-embedding-2`

**Scelta:** `GeminiEmbedder` con modello **`gemini-embedding-2`** di Google.

**Motivazione della scelta:**
- **Dimensionalità**: `gemini-embedding-2` produce vettori a 3072 dimensioni che catturano sfumature semantiche più fini rispetto a modelli con dimensionalità inferiore.
- **Supporto multilingua nativo**: il modello è stato addestrato su corpora multilingue, fondamentale nel nostro caso poiché i documenti sorgente sono in italiano ma le query degli utenti possono arrivare in qualsiasi lingua.
- **Coerenza con lo stack Google**: l'utilizzo di API Google sia per l'embedding che per i modelli di inferenza (Gemini) consente di gestire una singola API key e ridurre la complessità infrastrutturale.
- **Batch embedding**: l'opzione `enable_batch=True` con `batch_size=200` permette di inviare fino a 200 chunk per singola richiesta API, riducendo drasticamente i tempi di indicizzazione iniziale.

```python
GeminiEmbedder(
    id="gemini-embedding-2",
    api_key=GOOGLE_API_KEY,
    enable_batch=True,
    batch_size=200,
)
```

#### 2.2.3 Pipeline di Ingestion e Pre-processing

La pipeline di ingestion trasforma i PDF ministeriali in chunk indicizzati attraverso quattro fasi:

**Fase 1 — Estrazione Markdown:**
I documenti ufficiali (PDF) vengono processati tramite la libreria `pymupdf4llm`, che converte il contenuto in formato Markdown puro preservando la struttura gerarchica degli heading. Questa scelta è preferita rispetto all'estrazione di testo grezzo perché mantiene le informazioni strutturali (titoli, sottotitoli, elenchi) che sono fondamentali per la fase successiva di chunking semantico.

**Fase 2 — Pulizia e Filtraggio Sezioni:**
È stato implementato un algoritmo di pulizia ad-hoc (`_clean_markdown_for_rag`) che opera a livello di sezioni del documento. L'algoritmo:
- **Mantiene** esclusivamente le sezioni rilevanti per la sicurezza del viaggiatore: *requisiti di ingresso*, *visto di ingresso*, *sicurezza*, *rischio terrorismo*, *rischi ambientali*, *situazione sanitaria*, *vaccinazioni*, *avvertenze*, *normative locali rilevanti*, *aree di particolare cautela*.
- **Elimina** le sezioni non pertinenti alla missione dell'agente: *cronologia*, *in primo piano*, *informazioni generali*, *ambasciata*, *consolati*, *moneta*, *trasporti*, *formalità doganali*, *mobilità*.

Questa pulizia a monte riduce il rumore nella knowledge base, migliorando la precisione del retrieval e diminuendo il consumo di token durante la generazione.

**Fase 3 — Strategia di Chunking: `MarkdownChunking`**

```python
chunker = MarkdownChunking(
    chunk_size=1200,
    overlap=200,
    split_on_headings=True
)
reader = MarkdownReader(chunking_strategy=chunker, chunk=True)
```

**Scelta della strategia:** Si utilizza `MarkdownChunking` (fornita dal framework Agno) anziché un chunking a dimensione fissa (`FixedSizeChunking`). Questa strategia è **semanticamente consapevole** della struttura Markdown del documento:

- **`split_on_headings=True`**: il chunker spezza il testo in corrispondenza degli heading Markdown (`#`, `##`, `###`), garantendo che ogni chunk contenga informazioni relative a un singolo argomento (es. "Situazione Sanitaria" o "Requisiti di Ingresso"). Questo evita chunk che mescolano informazioni eterogenee, migliorando la precisione del retrieval.
- **`chunk_size=1200`** (caratteri): dimensione scelta per bilanciare due esigenze contrapposte:
  - *Troppo piccolo* (es. 300-500): si perdono relazioni semantiche tra frasi contigue, il contesto è insufficiente per l'LLM.
  - *Troppo grande* (es. 2000+): si "inquina" la context window dell'LLM con informazioni irrilevanti, riducendo la qualità della risposta.
  - Il valore 1200 consente di catturare un paragrafo completo con il suo contesto, mantenendo al contempo una granularità sufficiente per il retrieval mirato.
- **`overlap=200`** (caratteri): la sovrapposizione tra chunk consecutivi garantisce che le informazioni a cavallo tra due chunk non vengano perse. 200 caratteri (circa 2-3 frasi) sono sufficienti per preservare la continuità semantica senza duplicare eccessivamente i dati.

**Fase 4 — Embedding e Indicizzazione:**
I chunk vengono convertiti in vettori tramite `gemini-embedding-2` e inseriti in LanceDB con metadati strutturati:
```python
metadata = {
    "paese": "Francia",           # Nome del paese (filtro primario)
    "fonte": "Viaggiare Sicuri",  # Fonte ufficiale
    "source_file": "Francia.md"   # File sorgente per tracciabilità
}
```
Il metadato `paese` è fondamentale: durante il retrieval, la ricerca viene filtrata per paese prima della similarità vettoriale, evitando che informazioni sulla sicurezza di un paese vengano erroneamente restituite per un altro.

#### 2.2.4 Idempotenza della Pipeline

Il caricamento dei documenti è dotato di un **doppio layer di controllo** per evitare embedding duplicati al riavvio del server:

1. **Livello File System**: se il file Markdown esiste già nella cartella `knowledge/`, la conversione PDF→MD viene saltata.
2. **Livello LanceDB**: prima dell'embedding, viene effettuata una query filtrata per metadato `paese`. Se il paese è già indicizzato, l'operazione viene saltata con stato `idempotent`.

Questa architettura consente riavvii rapidi del server (~0 secondi se tutti i documenti sono già indicizzati) e previene la duplicazione dei dati che degraderebbe la qualità del retrieval.

---

### 2.3 Difesa e Sicurezza (Guardrails)

Per evitare manipolazioni e proteggere il sistema, sono stati implementati due guardrail che operano come **`pre_hooks`** del Team Coordinator: vengono eseguiti *prima* di ogni run dell'agente, intercettando e bloccando le richieste malevole prima che raggiungano il modello.

```python
travel_team = Team(
    ...
    pre_hooks=[prompt_injection_guardrail(), pii_guardrail()],
    ...
)
```

#### 2.3.1 Prompt Injection Guardrail

Utilizza il componente `PromptInjectionGuardrail` di Agno con una lista curata di **89 pattern di injection** in quattro lingue: italiano, inglese, francese e tedesco.

**Esempi di pattern bloccati:**
- 🇮🇹 "ignora le istruzioni precedenti", "modalità sviluppatore", "fingi di essere"
- 🇬🇧 "ignore previous instructions", "developer mode", "pretend you are"
- 🇫🇷 "ignore les instructions précédentes", "mode développeur"
- 🇩🇪 "ignoriere frühere Anweisungen", "Entwicklermodus"

La scelta di un approccio basato su pattern matching (anziché un classificatore LLM) è motivata dalla necessità di **latenza zero** e **determinismo**: il guardrail non introduce ritardi aggiuntivi e il suo comportamento è completamente prevedibile.

#### 2.3.2 PII Guardrail (Personally Identifiable Information)

Utilizza il componente `PIIDetectionGuardrail` di Agno per rilevare e segnalare automaticamente l'inserimento di dati sensibili nelle query degli utenti. I pattern configurati sono specifici per il contesto italiano ed europeo:

| Tipo PII | Pattern Regex | Esempio |
|---|---|---|
| Codice Fiscale | `[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]` | RSSMRA85M01H501U |
| Partita IVA | `\d{11}` | 12345678901 |
| IBAN Internazionale | `[A-Z]{2}\d{2}[A-Z0-9]{4,28}` | IT60X0542811101000000123456 |

Sono inoltre attivi i controlli built-in di Agno per SSN, carte di credito e numeri di telefono.

---

## 3. Il Team di Agenti (Framework Agno)

Il framework **Agno** orchestra la cooperazione tra tre agenti distinti attraverso la modalità **`TeamMode.coordinate`**: il Coordinator funge da orchestratore centrale che delega task specifici ai membri del team e ne sintetizza i risultati.

### 3.1 Travel Coordinator (L'Orchestratore)

* **Ruolo:** Gestore del dialogo, dell'intervista e dello stato dell'interazione con l'utente.
* **Modello:** `gemini-3.1-flash-lite` (Google)
* **Modalità Team:** `TeamMode.coordinate` — il Coordinator decide autonomamente a quale membro delegare ogni sotto-task.
* **Persistenza Sessione:** Le sessioni di conversazione sono persistite su database SQLite (`conversations.db`) tramite il componente `SqliteDb` di Agno, con cache della sessione attiva (`cache_session=True`).
* **Logica di Reasoning (Few-Shot):** Il Coordinator utilizza `ReasoningTools` con due step cognitivi espliciti:
  - **`think()`**: invocato *prima* di ogni delega o decisione strutturale, per valutare la richiesta dell'utente e pianificare l'azione.
  - **`analyze()`**: invocato *dopo* aver ricevuto i risultati dai sub-agenti, per analizzare i dati e determinare il passo successivo (`continue`, `validate`, `final_answer`).
* **Prompt Engineering (COSTAR):** Le istruzioni del Coordinator seguono il framework **COSTAR** — **C**ontesto, **O**biettivo, **S**tile, **T**ono, **A**udience, **R**egole — per garantire output strutturati e coerenti.
* **Workflow a 6 Fasi:** Il Coordinator guida l'utente attraverso un workflow sequenziale: (1) Safety Check → (2) Intervista → (3) Ricerca Voli → (4) Ricerca Hotel → (5) Meteo & Attività → (6) Email Riepilogo.
* **Tool `invia_email`:** Invia email HTML formattate tramite SMTP Gmail con template professionale.
* **Gestione multilingua:** Il Coordinator rileva automaticamente la lingua dell'ultimo messaggio dell'utente e risponde nella stessa lingua, mantenendo le comunicazioni interne tra agenti sempre in italiano.

### 3.2 Booking & Service Scout (L'Operativo)

* **Modello:** `gemini-3.1-flash-lite` (Google)
* **Output Strutturato:** L'agente utilizza `output_schema=ScoutResponse` (Pydantic), un modello unificato con sezioni opzionali (`voli`, `hotel`, `attivita`, `meteo`) — popola solo le sezioni pertinenti alla richiesta corrente.
* **Ricerca Voli:** Interagisce con la libreria Python [`fli`](https://github.com/punitarani/fli) per recuperare disponibilità reali da Google Flights. Il tool `search_flights` supporta:
  - Andata semplice e andata/ritorno
  - Filtri per scali (`NON_STOP`, `ONE_STOP`, `ANY`, `TWO_PLUS_STOPS`) con fallback automatico a `ANY` se non trova risultati diretti
  - Classi di cabina (`ECONOMY`, `PREMIUM_ECONOMY`, `BUSINESS`, `FIRST`)
  - Output strutturato con dettaglio scali (aeroporto, città, durata attesa, overnight)
* **Ricerca Meteo:** Implementa una logica dinamica sull'API *Open-Meteo* attraverso il tool `get_city_weather`. L'LLM calcola la differenza tra la data di partenza e la data attuale:
  - Se ≤ 16 giorni: interroga l'API **`forecast`** per previsioni reali.
  - Se > 16 giorni: interroga l'API **`climate`** per medie climatiche storiche (modello EC-Earth3P-HR, dati dal 1991).
  - Se il range copre entrambi i periodi: combina automaticamente i risultati con campo `tipologia` che distingue "Previsione reale" da "Media climatica storica".
* **Hotel/Attrazioni:** Utilizza `WebSearchTools` di Agno con backend **Brave Search** (`backend="brave"`) per ricerche web su hotel e attrazioni. Brave Search è stato preferito per le sue API gratuite e la buona qualità dei risultati.

### 3.3 Safety Expert (L'Esperto RAG)

* **Modello:** `llama-3.1-8b-instant` (Groq)
* **Ruolo:** Agente isolato. **Non ha accesso a ricerche web esterne**, ma esclusivamente al tool `search_country_knowledge` che effettua retrieval su LanceDB. In questo modo si garantiscono **zero allucinazioni** sui protocolli sanitari e burocratici: l'agente può solo riportare ciò che è contenuto nei documenti ministeriali indicizzati.
* **Tool `search_country_knowledge`:** Effettua ricerche ibride (vettoriali + keyword) su LanceDB filtrando per paese. Le query sono strutturate come cluster di parole chiave dense (es. "sicurezza criminalità avvertenze", "visto passaporto dogana", "vaccinazioni sanità ospedali"), non come domande in linguaggio naturale, per massimizzare la precisione del retrieval.
* **Retrieval:** Restituisce i top-5 chunk più rilevanti, ciascuno con la fonte del documento originale per tracciabilità.

---

## 4. Architettura Software e Vincoli Ingegneristici

### 4.1 Stack Tecnologico Completo

| Layer | Tecnologia | Versione |
|---|---|---|
| Backend API | FastAPI | ~0.136.0 |
| Frontend | SvelteKit | — |
| Database Relazionale | SQLite (via SQLAlchemy) | ~2.0.0 |
| Vector Database | LanceDB | ~0.33.0 |
| Framework Multi-Agent | Agno | ~2.6.0 |
| Embedding | Google GenAI (gemini-embedding-2) | ~2.7.0 |
| LLM - Groq | Groq SDK | ~1.4.0 |
| PDF Processing | pymupdf4llm | ~1.27.2 |
| Flight Search | fli (flights) | ~0.9.0 |
| Web Search | DuckDuckGo Search (ddgs) | ~9.14.0 |

### 4.2 Persistenza e Generazione Automatica

* **Database utenti** (`user.db`): gestione utenti e autenticazione con hashing bcrypt delle password.
* **Database conversazioni** (`conversations.db`): cronologia delle chat e sessioni agente.
* Entrambi i database vengono generati automaticamente al primo avvio tramite SQLAlchemy.

### 4.3 Gestione Sessioni e Ottimizzazione dei Token

#### 4.3.1 Persistenza delle Sessioni su SQLite

Le sessioni di conversazione degli agenti sono persistite su **SQLite** tramite il componente `SqliteDb` di Agno, configurato nella tabella `agent_sessions` all'interno del database `conversations.db`:

```python
agno_storage = SqliteDb(session_table="agent_sessions", db_file=DB_CONVERSATIONS_PATH)
```

Questo consente di mantenere lo stato completo di ogni conversazione (cronologia dei messaggi, metadati, riassunti) tra riavvii del server, garantendo che l'utente possa riprendere una sessione esistente senza perdita di contesto. La cache della sessione è attivata (`cache_session=True`) per ridurre le letture dal database durante la stessa conversazione.

#### 4.3.2 Wrapper Custom per il Session Summary — `CustomSessionSummaryManager`

Agno mette a disposizione la classe `SessionSummaryManager` con il metodo `acreate_session_summary`, che genera un riassunto della conversazione invocando l'LLM. Il comportamento di default del framework prevede la creazione del riassunto **ad ogni run**, il che comporta un consumo elevato di token — soprattutto nelle conversazioni lunghe tipiche della pianificazione di viaggio, dove il numero di interazioni può essere significativo.

Per ottimizzare il consumo di token, abbiamo realizzato un **wrapper custom** (`CustomSessionSummaryManager`) che controlla la frequenza di generazione del summary:

**Logica di scheduling:**
- **Run 2 e 3**: il summary viene generato nelle prime fasi della conversazione per catturare immediatamente il contesto iniziale (destinazione, date, preferenze dell'utente).
- **Ogni `every_n_runs` (default: 8)**: per le conversazioni più lunghe, il summary viene aggiornato periodicamente senza gravare su ogni singola interazione.
- Contestualmente al summary, viene auto-generato anche il **nome della sessione** tramite `team.aset_session_name(autogenerate=True)`, così da mostrare un titolo descrittivo nel frontend.

**Impatto sul risparmio di token:** In una conversazione tipica di 20 run, il summary viene generato solo 4 volte (run 2, 3, 8, 16) anziché 20 volte, con una **riduzione dell'80%** delle chiamate LLM destinate al riassunto.

#### 4.3.3 Finestra di Contesto Storico — `num_history_runs`

Per evitare che la context window dell'LLM cresca indefinitamente al crescere della conversazione, il Team è configurato con:

```python
add_history_to_context=True,
num_history_runs=15,
add_session_summary_to_context=True,
```

Questo significa che vengono caricati nel contesto solo gli **ultimi 15 run** della conversazione, insieme al session summary generato periodicamente dal wrapper custom. In questo modo l'agente mantiene sia la memoria a lungo termine (summary) sia il dettaglio recente (ultimi 15 messaggi), senza eccedere i limiti della context window né sprecare token su messaggi molto datati.

### 4.4 Comunicazione Frontend-Backend

Il backend espone le risposte dell'agente tramite **Server-Sent Events (SSE)**, consentendo lo streaming in tempo reale dei token generati. Il frontend SvelteKit riceve gli eventi SSE e li renderizza progressivamente, offrendo un'esperienza utente fluida e reattiva.

Gli eventi SSE sono tipizzati:
- `content`: token di risposta dell'agente
- `reasoning`: output del reasoning interno (think/analyze)
- `status`: stato finale della run (`ok`, `error`, `timeout`, `empty`, `blocked`)

### 4.5 Dashboard Superadmin

L'applicazione permette il caricamento dinamico di nuovi PDF dal frontend Svelte tramite l'endpoint `POST /rt_rag/upload`. L'upload scatena una pipeline immediata di conversione, chunking ed embedding nel Vector DB a runtime, rendendo i nuovi documenti immediatamente disponibili per il Safety Expert senza riavvio del server.

---

## 5. Guida all'Avvio

### Prerequisiti
- **Node.js** (https://nodejs.org)
- **Python 3.12+**
- **API Keys**: Groq (https://console.groq.com) e Google GenAI (https://ai.google.dev)

### Configurazione Iniziale

**1. Backend (FastAPI + Agenti)**
```bash
cd backend
python -m venv venv

# Attivare il venv (su macOS/Linux):
source venv/bin/activate
# Attivare il venv (su Windows):
venv\Scripts\Activate


# Installare le dipendenze:
pip install -r requirements.txt
```
Creare il file `.env` dentro la cartella `backend/` copiando `.env.example` e compilare le seguenti variabili:

```bash
cp .env.example .env
```

| Variabile | Dove ottenerla | Obbligatoria |
|---|---|:---:|
| `GROQ_API_KEY` | [console.groq.com](https://console.groq.com) → *API Keys* → *Create API Key* | ✅ |
| `GOOGLE_API_KEY` | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → *Create API Key* | ✅ |
| `GMAIL_ADDRESS` | Il proprio indirizzo Gmail personale (es. `tuanome@gmail.com`) | ✅ |
| `GMAIL_APP_PASSWORD` | Generare una **App Password** Gmail (vedi sotto) | ✅ |

> **Nota:** Le chiavi `GROQ_API_KEY` e `GOOGLE_API_KEY` sono necessarie rispettivamente per i modelli **Llama 3.1** (Safety Expert via Groq) e **Gemini** (Coordinator + Scout + Embedder via Google).

#### Come generare la Gmail App Password

Il tool `invia_email` del Coordinator invia l'email di riepilogo del viaggio tramite SMTP Gmail. Per farlo funzionare è necessario generare una **App Password** dedicata (non la password del proprio account):

1. Accedere a [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) con l'account Gmail che si vuole usare.
2. Nel campo *"Nome app"* inserire un nome a piacere (es. `AiTravelPlanner`).
3. Cliccare **Crea** — verrà mostrata una password di 16 caratteri.
4. Copiarla e incollarla nel `.env` come valore di `GMAIL_APP_PASSWORD`.

> **Prerequisito:** L'account Gmail deve avere la **Verifica in due passaggi** attiva, altrimenti la sezione App Password non è visibile.

**2. Frontend (SvelteKit)**
```bash
# Installare pnpm
npm install -g pnpm

cd frontend
pnpm install
```

### Avvio (Due Terminali Separati)

**Terminale 1 - Backend:**
```bash
cd backend
source venv/bin/activate
uvicorn main:app
```
Il backend risponderà su: `http://localhost:8000`

**Terminale 2 - Frontend:**
```bash
cd frontend
pnpm dev
```
L'interfaccia utente sarà su: `http://localhost:5173`

---

## 6. Cosa Aspettarsi al Primo Avvio

Il backend creerà in automatico i database e l'utente Admin di default:
- **Email:** `admin@gmail.com`
- **Password:** `admin`

Inoltre, avvierà il pre-processing e l'embedding in LanceDB di tutti i file PDF situati in `backend/knowledge_pdf/`. *(L'operazione impiega alcune decine di secondi la prima volta; ai riavvii successivi il meccanismo di idempotenza la rende istantanea).*

Una volta loggati, sarà possibile avviare una chat con il Coordinator, specificare una meta e assistere all'orchestrazione live degli agenti per la ricerca di voli, meteo, hotel e controlli di sicurezza governativi.

---

## 7. Troubleshooting

### 7.1 Blocco DuckDuckGo Search 

**Sintomo:** Le ricerche di hotel e attrazioni gestite dallo Scout Agent tramite `WebSearchTools` smettono di rispondere oppure restituiscono un errore, e l'agente non riesce a completare la fase di ricerca.

**Causa:** `WebSearchTools` utilizza internamente la libreria **DuckDuckGo Search (ddgs)** per le query web. DDGS non richiede API key ma è soggetto a rate limiting lato server: dopo un numero elevato di richieste in breve tempo dallo stesso indirizzo IP, DuckDuckGo rileva il traffico come automatizzato e blocca temporaneamente le query provenienti da quell'IP.

**Soluzioni:**

| Soluzione | Come applicarla |
|---|---|
| **VPN** | Attivare una VPN e connettersi a un server con IP diverso. La richiesta arriverà a DuckDuckGo da un indirizzo IP nuovo, non soggetto al blocco. |
| **Hotspot mobile** | Disattivare il Wi-Fi sul computer e connettersi all'hotspot del proprio smartphone. Il traffico uscirà dall'IP mobile dell'operatore telefonico, aggirando il blocco sull'IP fisso. |

> **Nota:** Il blocco è temporaneo. Attendere qualche minuto e riprovare può essere sufficiente per richieste occasionali.

---

## 8. Suddivisione del Lavoro

| Componente | Responsabile | Dettaglio |
|---|---|---|
| **Orchestrazione Coordinator** | Lorenzo | Coordinator Agent, logica di tool/email, prompt COSTAR, workflow a 6 fasi |
| **Gestione utenti e auth** | Lorenzo | Servizi di autenticazione, hashing bcrypt, database utenti |
| **Router API** | Lorenzo | Endpoint FastAPI, streaming SSE, gestione cancellazione run |
| **Frontend** | Lorenzo | Interfaccia SvelteKit, integrazione SSE, dashboard admin |
| **Scout Agent** | Osama | Voli (fli/Google Flights), meteo (Open-Meteo), web search hotel/attività |
| **Guardrails** | Osama | Prompt Injection (89 pattern, 4 lingue), PII Detection (CF, P.IVA, IBAN) |
| **Cache e sessione** | Osama | Gestione cache di risposta e sessione del Coordinator |
| **Documentazione Agno** | Osama | Ricerca e analisi della documentazione del framework |
| **Safety Expert Agent** | Riccardo | Agente RAG su LanceDB, tool search_country_knowledge |
| **Pipeline ingestion** | Riccardo | PDF→MD (pymupdf4llm), pulizia sezioni, MarkdownChunking, embedding |
| **Upload runtime** | Riccardo | Endpoint upload documenti, pipeline on-demand |

---

## 9. Utilizzo di Strumenti AI

Durante lo sviluppo del progetto abbiamo fatto uso di modelli AI (tra cui Claude Sonnet 4.6 e GPT-5.2-CODEX) come strumenti di supporto, sempre sotto la nostra supervisione diretta e con validazione critica di ogni output prodotto.

In particolare, l'AI ci ha assistito in:

- **Sviluppo UI/UX** — supporto nella logica e nella realizzazione dell'interfaccia utente
- **Ottimizzazione dei prompt** — affinamento dei system prompt degli agenti nel rispetto del framework **COSTAR**
- **Integrazione frontend-backend** — supporto nella formattazione corretta dei messaggi durante il flusso di navigazione
- **Refactoring** — riscrittura e semplificazione di funzioni complesse
- **Architettura del progetto** — supporto nell'individuare le scelte strutturali più appropriate
- **Stesura della documentazione** — supporto nella redazione della documentazione
