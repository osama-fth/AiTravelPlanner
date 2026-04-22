# Documento Tecnico di Progetto: AiTravelPlanner (Agno Multi-Agent System)

## 1. Informazioni Generali
* **Corso:** Programmazione di Applicazioni Intelligenti
* **Docente:** Prof. Daniele Mantovani
* **Team di Sviluppo:**
    * Osama Foutih (Matricola: 20054809)
    * Lorenzo Bellotti (Matricola: 20054630)
    * Riccardo Negrini (Matricola: 20054675)

## 2. Obiettivo del Progetto
Realizzazione di un sistema multi-agente avanzato per la pianificazione di viaggi "end-to-end". Il sistema integra ricerca di dati reali (voli, hotel, meteo), gestione persistente delle sessioni utente e un modulo RAG per la sicurezza basato su documenti ministeriali ufficiali.

## 3. Vincoli Ingegneristici e "Zero-Config"
Per massimizzare la riproducibilità e la valutazione, il progetto segue rigorosamente i seguenti criteri:
* **Portabilità Totale:** L'unica configurazione richiesta è la `GROQ_API_KEY` nel file `.env`.
* **Inizializzazione Automatica:** Al primo avvio, l'applicazione deve creare autonomamente:
    * Database relazionale SQLite (`data/travel_planner.db`).
    * Database vettoriale locale (`data/vector_db`).
    * Indicizzazione dei file Markdown presenti nella cartella `knowledge/`.
* **Indipendenza da API Key Terze:** Per la ricerca web e il meteo vengono utilizzati esclusivamente servizi gratuiti e senza necessità di registrazione (DuckDuckGo e Open-Meteo).

---

## 4. Stack Tecnologico
* **LLM Engine:** Groq (per garantire velocità estrema e bassa latenza).
* **Orchestrazione Agentica:** Framework **Agno** (ex Phidata).
* **Frontend:** Streamlit (implementazione di "Agentic UI").
* **Storage Relazionale:** SQLite (gestione utenti, ruoli e sessioni).
* **Storage Vettoriale (RAG):** ChromaDB o Qdrant (Persistent Local Mode).
* **Dati RAG:** Documenti di "Viaggiare Sicuri" convertiti in formato Markdown (`.md`) per ottimizzare il chunking e la precisione del recupero.

---

## 5. Architettura del Software e Moduli
L'applicazione è suddivisa in moduli per garantire la separazione delle responsabilità:

```text
AiTravel_planner/
├── .env                  # Variabili d'ambiente (GROQ_API_KEY)
├── requirements.txt      # Dipendenze (agno, groq, streamlit, requests, etc.)
├── main.py               # Entry point e interfaccia Streamlit
├── auth.py               # Gestione DB SQLite, hashing password e sessioni
├── agents.py             # Definizione degli agenti Agno e dei Tool custom
├── knowledge_base.py     # Pipeline RAG: caricamento .md e gestione Vector DB
├── knowledge/            # Repository locale dei file Markdown ministeriali
└── data/                 # Folder per la persistenza dei database locali
```

---

## 6. Sistema di Autenticazione e Pannello Superadmin
Il sistema implementa una gestione dei permessi (RBAC - Role Based Access Control):

### Ruolo: User
* Accesso tramite Login/Registrazione.
* Interazione con il Travel Planner.
* Visualizzazione dello storico dei propri itinerari salvati.

### Ruolo: Superadmin
* Accesso a una **Dashboard Admin** dedicata nella sidebar di Streamlit.
* **Gestione Dinamica della Conoscenza:** Possibilità di caricare nuovi file `.md` direttamente dall'interfaccia.
* **Update RAG:** Al caricamento, il sistema salva il file in `/knowledge` e triggera l'aggiornamento automatico del Vector DB senza necessità di riavviare il server.

---

## 7. Il Team di Agenti (Orchestrazione Agno)

### A. Travel Coordinator (L'Orchestratore)
* **Ruolo:** Gestore del dialogo e della UX.
* **Logica:** Conduce l'intervista iniziale (budget, destinazione, passeggeri, scopo del viaggio).
* **Memoria:** Recupera lo stato della sessione e le preferenze dell'utente dal database SQLite.

### B. Booking & Service Scout (L'Operativo)
* **Voli e Hotel:** Utilizza il tool nativo `DuckDuckGo()` di Agno per scansionare il web alla ricerca di prezzi reali. Deve estrarre i dati e presentarli in formato tabellare.
* **Meteo:** Utilizza un Tool Python custom che interroga l'API di **Open-Meteo**. Converte la destinazione in coordinate (lat/lon) e restituisce le previsioni per le date scelte.
* **Web Search:** Agisce come fallback se le informazioni richieste non sono presenti nel RAG locale.

### C. Safety Guardian (Esperto RAG)
* **Conoscenza:** Collegato esclusivamente alla Knowledge Base locale (file `.md`).
* **Compiti:** Analizza la meta proposta e fornisce un report di sicurezza (visti, vaccini, zone a rischio).
* **Integrità:** Deve citare obbligatoriamente il documento sorgente per ogni informazione fornita.

---

## 8. Requisiti di Valutazione (Ingegneria del Software)
* **Sicurezza:** Password memorizzate tramite hash. API Key mai cablate nel codice.
* **Robustezza:** Gestione degli errori per le chiamate API esterne (Meteo/Search) con messaggi di errore chiari (degradazione graziosa).
* **UX Avanzata:** Utilizzo di spinner e log di "pensiero" degli agenti per rendere trasparente il processo di orchestrazione al docente.
* **Scalabilità:** L'architettura deve permettere l'aggiunta di nuovi agenti o tool con modifiche minime al `main.py`.

---

**Nota per lo sviluppo:** Tutte le funzioni che richiedono tempo (ricerca web, embedding di nuovi file) devono essere gestite con feedback visivi in tempo reale su Streamlit per rispettare il requisito di "Maturità Ingegneristica".
