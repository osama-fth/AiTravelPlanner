# Piano di Lavoro: AiTravelPlanner

Questo documento descrive la suddivisione dei compiti e la roadmap operativa per il team di sviluppo del progetto AiTravelPlanner.

## 👥 Suddivisione dei Ruoli

| Ruolo | Responsabile | Moduli Principali | Compiti Chiave |
| :--- | :--- | :--- | :--- |
| **Dev 1: Frontend & Core** | | `main.py`, `auth.py`, `coordinator_agent.py` | UI Streamlit, Gestione Sessioni/Login (SQLite), Logica dell'Orchestratore (Coordinator Agent). |
| **Dev 2: API & Tooling** | | `scout_agent.py` | Integrazione DuckDuckGo (Voli/Hotel) e Tool Custom Open-Meteo. Gestione errori e formattazione dati. |
| **Dev 3: RAG & Knowledge** | | `rag_agent.py`, `knowledge_base.py`, `/knowledge` | Setup Vector DB (Chroma/Qdrant), pipeline di indicizzazione file .md, logica del Safety Guardian. |

---

## 🗺️ Roadmap Operativa

### Fase 1: Setup & Struttura (Settimana 1)
* **Obiettivo:** Creazione dell'ambiente di lavoro "Zero-Config".
* **Task:**
    * Configurazione Repository Git e file `.env` (locale).
    * Creazione dello scheletro delle cartelle (`agents/`, `data/`, `knowledge/`).
    * Definizione del file `requirements.txt`.
    * Verifica inizializzazione automatica dei database (SQLite e Vector DB).

### Fase 2: Sviluppo Modulare (Settimana 2)
* **Obiettivo:** Implementazione delle logiche core in parallelo.
* **Task:**
    * **Dev 1:** Implementazione sistema di autenticazione e interfaccia chat base.
    * **Dev 2:** Testing dei tool di ricerca web e meteo; configurazione dello Scout Agent.
    * **Dev 3:** Caricamento dei primi documenti ministeriali nel Vector DB e test di recupero del Safety Guardian.

### Fase 3: Integrazione & Orchestrazione (Settimana 3)
* **Obiettivo:** Collegamento degli agenti e gestione dei permessi.
* **Task:**
    * Collegamento del Coordinator agli agenti Scout e Guardian tramite il framework Agno.
    * Implementazione del Pannello Superadmin per l'upload dinamico dei file di conoscenza.
    * Gestione della memoria di sessione persistente tra chat e database.

### Fase 4: UX & Raffinamento (Settimana 4)
* **Obiettivo:** Ottimizzazione per la valutazione finale.
* **Task:**
    * Inserimento degli spinner di caricamento e visualizzazione dei "pensieri" degli agenti.
    * Implementazione della degradazione graziosa (gestione errori API).
    * Revisione finale della documentazione e test di portabilità totale.

---

## 📌 Note Tecniche
* **Sicurezza:** Non committare mai il file `.env` con la `GROQ_API_KEY`.
* **RAG:** Ogni risposta del Safety Guardian deve obbligatoriamente citare la fonte tratta dai file `.md`.
* **UI:** Utilizzare tabelle Streamlit per mostrare i risultati di voli e hotel.



gemini-1.5 flash -> coordinator agent
meta-llama/llama-4-scout-17b-16e-instruct via groq -> scout agent
mistral-small-latest -> rag agent
