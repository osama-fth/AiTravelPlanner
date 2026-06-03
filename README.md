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

Realizzazione di un sistema multi-agente avanzato per la pianificazione di viaggi "end-to-end". L'applicazione unisce la **ricerca live di dati reali** (voli, hotel, meteo) a un robusto sistema **RAG** basato su documenti ministeriali ufficiali ("Viaggiare Sicuri"), al fine di fornire un'esperienza di pianificazione sicura, affidabile e altamente interattiva.

---

## 2. Architettura AI e Stack Tecnologico Dettagliato

L'intero nucleo di intelligenza artificiale è stato progettato enfatizzando basse latenze, prevenzione delle allucinazioni e isolamento dei task. 

### Motori di Inferenza (LLMs)
* **Groq (Llama-3.1-8b):** Utilizzato dal *Safety Expert Agent*. Sfruttando le LPU (Language Processing Units) di Groq, l'agente è in grado di processare enormi porzioni di contesto recuperate dal Vector DB e generare sintesi istantanee.
* **Google Gemini (gemini-3.1-flash-lite):** Utilizzato dal *Travel Coordinator* e dallo *Scout Agent* per compiti di reasoning logico (chain-of-thought) e di interazione con tool esterni. 

### Architettura RAG (Retrieval-Augmented Generation)
La knowledge base della sicurezza viaggiatoria è stata ingegnerizzata con i seguenti componenti:
* **Vector Database:** **LanceDB**. Scelto perché è un database colonnare *serverless* e *zero-copy*. Permette l'archiviazione e la ricerca vettoriale persistente in locale (nella cartella `/data/lancedb`).
* **Embedder:** `GeminiEmbedder`.
* **Pipeline di Ingestion e Pre-processing:**
  - I documenti ufficiali (PDF) vengono prima processati tramite `pymupdf4llm` per l'estrazione in formato Markdown puro.
  - È stato implementato un algoritmo di pulizia ad-hoc che elimina sezioni inutili (es. "trasporti", "ambasciate", "cronologia") mantenendo **esclusivamente** header legati a sanità, visti e rischi terroristici.
* **Strategia di Chunking:** Viene utilizzato un `FixedSizeChunking` con **chunk_size = 800** e **overlap = 100**. Questa granularità bilancia la necessità di mantenere il contesto semantico di un paragrafo e l'esigenza di non "inquinare" la context window del LLM con informazioni irrilevanti durante il retrieval.
* **Idempotenza:** Il caricamento dei documenti è dotato di un doppio layer di controllo (sul file system per la generazione del Markdown e via metadata su LanceDB) per evitare embedding duplicati al riavvio del server.

### Difesa e Sicurezza (Guardrails)
Per evitare manipolazioni e proteggere il sistema, sono stati implementati:
* **Prompt Injection Guardrail:** Blocca esplicitamente pattern noti in lingua italiana, inglese, francese e tedesca (es. "ignora le istruzioni precedenti", "modalità sviluppatore").
* **PII Guardrail (Personally Identifiable Information):** Rileva e segnala automaticamente l'inserimento di Codici Fiscali, Partite IVA, o IBAN nelle query degli utenti.

---

## 3. Il Team di Agenti (Framework Agno)

Il framework **Agno** orchestra la cooperazione tra tre agenti distinti.

1. **Travel Coordinator (L'Orchestratore)**
   * **Ruolo:** Gestore del dialogo, dell'intervista e dello stato (salvato su database relazionale SQLite).
   * **Logica Few-Shot:** Prima di agire, l'agente compie uno step di `think()` interno per valutare la richiesta, e uno step di `analyze()` dopo aver ricevuto i risultati dai sub-agenti.

2. **Booking & Service Scout (L'Operativo)**
   * **Ricerca Voli:** Interagisce con una CLI Python custom (`fli flights` https://github.com/punitarani/fli) per recuperare disponibilità reali. 
   * **Ricerca Meteo:** Implementa una logica dinamica sull'API *Open-Meteo*. L'LLM calcola la differenza tra la data di partenza e la data attuale: se < 16 giorni interroga le API `forecast`, se > 16 giorni sceglie autonomamente l'API `climate` recuperando medie storiche dal 1991.
   * **Hotel/Attrazioni:** Usa nativamente l'API di DuckDuckGo per ricerche web.

3. **Safety Expert (L'Esperto RAG)**
   * **Ruolo:** Agente isolato. Non ha accesso a ricerche web esterne, ma esclusivamente al tool `search_country_knowledge` che fa retrieval su LanceDB. In questo modo si garantisce zero allucinazioni sui protocolli sanitari e burocratici.

---

## 4. Architettura Software e Vincoli Ingegneristici

Per favorire un'installazione indolore ("Zero-Config") ai fini della valutazione:
* **Persistenza:** Le tabelle SQLite (`user.db` per la gestione utenti e `conversations.db` per la cronologia della chat) vengono generate automaticamente.
* **Dashboard Superadmin:** L'applicazione permette il caricamento dinamico di nuovi PDF dal frontend Svelte. L'upload scatena una pipeline immediata di chunking ed embedding nel Vector DB a runtime.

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
*Creare il file `.env` dentro la cartella `backend/` partendo da `.env.example` e inserire le chiavi API.*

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
uvicorn main:app --reload
```
Il backend risponderà su: `http://localhost:8000`

**Terminale 2 - Frontend:**
```bash
cd frontend
pnpm dev
```
L'interfaccia utente sarà su: `http://localhost:5173`

---

## Cosa Aspettarsi al Primo Avvio

Il backend creerà in automatico i database e l'utente Admin di default:
- **Email:** `admin@gmail.com`
- **Password:** `admin`

Inoltre, avvierà il pre-processing e l'embedding in LanceDB di tutti i file PDF situati in `backend/knowledge_pdf/`. *(L'operazione impiega alcune decine di secondi la prima volta).*

Una volta loggati, sarà possibile avviare una chat con il Coordinator, specificare una meta e assistere all'orchestrazione live degli agenti per la ricerca di voli, meteo, hotel e controlli di sicurezza governativi.


## Suddivisione generale del lavoro (derivata dal codebase)

- Lorenzo  
  - Orchestrazione del Coordinator Agent e logica di tool/email
  - Gestione utenti e autenticazione (servizi + DB) 
  - Router principali di API
  - Frontend

- Osama  
  - Scout Agent: voli (CLI), meteo (Open-Meteo), web search per hotel/attivita 
  - Guardrails PII e prompt injection
  - Gestione cache di risposta e sessione del Coordinator
  - Ricerca e analisi documentazione Agno

- Riccardo  
  - Safety Expert Agent e RAG su LanceDB
  - Pipeline ingestion: PDF→MD, pulizia, chunking, embedding  
  - Upload runtime dei documenti 

## Utilizzo di strumenti AI
Durante lo sviluppo del progetto abbiamo fatto uso di modelli AI (tra cui Claude Sonnet 4.6 e GPT-5.2-CODEX) come strumenti di supporto, sempre sotto la nostra supervisione diretta e con validazione critica di ogni output prodotto.

In particolare, l'AI ci ha assistito in:

- **Sviluppo UI/UX** — supporto nella logica e nella realizzazione dell'interfaccia utente
- **Ottimizzazione dei prompt** — affinamento dei system prompt degli agenti nel rispetto del framework **COSTAR**
- **Integrazione frontend-backend** — supporto nella formattazione corretta dei messaggi durante il flusso di navigazione
- **Refactoring** — riscrittura e semplificazione di funzioni complesse
- **Architettura del progetto** — supporto nell'individuare le scelte strutturali più appropriate
- **Stesura della documentazione** — supporto nella redazione di questo documento