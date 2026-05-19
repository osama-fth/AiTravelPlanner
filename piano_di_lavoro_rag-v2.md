# Piano di Lavoro: Implementazione Modulo RAG "Safety & Docs Expert" (Agno v2) - V2

Questo documento delinea il piano di lavoro completo e dettagliato per l'integrazione del sistema RAG (Retrieval-Augmented Generation) all'interno dell'applicazione **AiTravelPlanner**. L'architettura è aggiornata agli standard di **Agno v2** (Maggio 2026) e integra una strategia di ottimizzazione e "idempotenza" per garantire che lo spegnimento e la riaccensione del server non comportino sprechi di risorse o duplicazioni dei dati.

---

## 1. Stack Tecnologico e Scelte Architetturali (Con Riferimenti Ufficiali)

Per implementare una pipeline robusta, performante e integrata nell'ecosistema, sono state effettuate le seguenti scelte ingegneristiche:

* **Conversione e Parsing PDF:** `pymupdf4llm`
    * *Scelta:* Conversione locale da PDF a Markdown. Preserva nativamente la struttura semantica del documento originario (tabelle, elenchi puntati, gerarchia dei titoli), eliminando il rumore visivo tipico dei vecchi parser di testo. Avviene interamente in locale senza consumare crediti LLM o saturare i tier gratuiti di servizi cloud.
* **Chunking Semantico:** Classe nativa `SemanticChunking` di Agno v2
    * *Documentazione:* https://docs.agno.com/knowledge/concepts/chunking/semantic-chunking
    * *Scelta:* Invece di spezzare il testo a un numero fisso di token (rischiando di tagliare a metà un'avvertenza medica o un requisito di visto), la classe nativa divide il testo basandosi sulle variazioni semantiche e sulla struttura dei paragrafi/header, mantenendo intatto il contesto logico di ogni sezione.
* **Modello di Embedding:** `GeminiEmbedder` (`gemini-embedding-2-preview` o v2)
    * *Documentazione:* https://docs.agno.com/knowledge/concepts/embedder/gemini/gemini-embedder
    * *Scelta:* Generazione di vettori ad alta dimensionalità in grado di mappare accuratamente le relazioni semantiche dei testi ministeriali.
* **Database Vettoriale:** `LanceDb` (Persistent Local Store)
    * *Documentazione:* https://docs.agno.com/knowledge/vector-stores/lancedb/usage/lance-db
    * *Scelta:* Database serverless e locale basato sul formato dati colonnare *Lance* (compatibile con Apache Arrow). Consente letture *zero-copy* direttamente dal disco, mantenendo l'utilizzo della memoria RAM estremamente basso rispetto a ChromaDB o soluzioni in-memory, ideale per rispettare il vincolo del Free Tier.
* **Modello LLM (Generazione RAG):** Groq `llama-3.1-8b-instant`
    * *Scelta:* Latenza di generazione quasi istantanea (basso Time-To-First-Token). Un modello da 8B è perfetto per compiti di pura sintesi e text extraction in italiano a partire da un contesto blindato (RAG puro), riducendo a zero il rischio di allucinazioni se opportunamente istruito.

---

## 2. Il Core Riutilizzabile: `backend/helpers/document_processor.py`

Per evitare la duplicazione del codice (Principio DRY - Don't Repeat Yourself), tutta la logica di elaborazione viene centralizzata in un modulo helper condiviso. Sia il processo di boot iniziale (Fase 1) sia l'endpoint del pannello admin (Fase 4) invocheranno la stessa identica funzione: `process_and_embed_document(file_path: str)`.

### Flusso interno del modulo condiviso:
1.  **Ricezione File:** Prende in input il percorso assoluto del PDF appena rilevato o caricato (es. `backend/documentazione_pdf/SOM.pdf`).
2.  **Esecuzione Filtri di Idempotenza:** Controlla preventivamente lo stato del File System e di LanceDB (vedi Sezione 3) per decidere se procedere o interrompersi.
3.  **Conversione:** Se necessario, invoca `pymupdf4llm` per generare la controparte in Markdown e la salva nella cartella di destinazione `backend/knowledge/`.
4.  **Estrazione dei Metadati:** Isola il nome del paese direttamente dal nome del file (es. `SOM.pdf` -> `paese: "somalia"`). Questo metadato fisso è fondamentale per garantire un retrieving mirato ed efficiente, isolando programmaticamente le ricerche nel DB vettoriale.
5.  **Chunking nativo di Agno:** Applica la classe `SemanticChunking` sul testo Markdown per produrre i frammenti logici.
6.  **Embedding e Ingestion:** Associa i metadati estratti (`paese`, `fonte: "Viaggiare Sicuri"`) a ciascun chunk, genera i vettori tramite `GeminiEmbedder` ed esegue l'operazione di `upsert` all'interno della tabella preposta in `LanceDb`.

---

## 3. Gestione dell'Idempotenza e Prevenzione Duplicati al Riavvio

Per far sì che lo spegnimento e la riaccensione dell'applicazione non comportino un inutile spreco di risorse (chiamate API ripetute a Google ed elaborazione CPU locale), la funzione `process_and_embed_document` implementa due blocchi di controllo sequenziali prima di procedere con l'elaborazione di un file:

* **Blocco 1: Verifica a livello di File System (Evitare la Conversione CPU)**
    * Prima di avviare il parsing pesante con `pymupdf4llm`, il sistema verifica se nella cartella `backend/knowledge/` esiste già la versione convertita in Markdown del documento corrente (es. se analizza `SOM.pdf`, controlla la presenza di `SOM.md`). 
    * Se il file `.md` esiste già, lo step di conversione viene completamente **saltato**, risparmiando cicli CPU del server.
* **Blocco 2: Verifica a livello di Vector DB via Metadati (Evitare chiamate API di Embedding)**
    * Una volta identificato o generato il file Markdown, prima di inviare qualsiasi testo a `GeminiEmbedder`, il sistema esegue una query di controllo istantanea (SQL-like) su LanceDB filtrando per il metadato del paese (es. `paese == "somalia"`).
    * Se LanceDB restituisce già dei vettori associati a quel determinato paese, il sistema deduce che l'indicizzazione semantica è già avvenuta in passato con successo. L'intera pipeline per quel documento si interrompe immediatamente, **azzerando il consumo di token API di embedding** e garantendo un boot istantaneo del backend al riavvio.

---

## 4. Le 4 Fasi del Piano di Lavoro

### Fase 1: Pipeline di Ingestion e Boot Iniziale (Backend Startup)
**Obiettivo:** Allineare la base di conoscenza vettoriale ad ogni avvio dell'applicazione senza bloccare il server.

* **File coinvolti:** `backend/main.py`, `backend/helpers/document_processor.py`, `backend/vector_db_load.py`.
* **Attività:**
    1.  Agganciare all'evento di `startup` (o all'interno del context manager `lifespan`) di FastAPI una funzione asincrona di controllo della cartella `backend/documentazione_pdf/`.
    2.  Implementare una coda di lavoro (es. tramite `ProcessPoolExecutor` o task concorrenti in locale per le operazioni CPU-bound) che rilevi i PDF presenti.
    3.  Per ogni file identificato, chiamare la funzione condivisa del `document_processor.py` che, grazie ai controlli di idempotenza della Sezione 3, elaborerà *solo* i documenti effettivamente nuovi o modificati.

### Fase 2: Configurazione dell'Agente RAG (Safety Expert)
**Obiettivo:** Creare l'agente specializzato nella consultazione documentale.

* **File coinvolti:** `backend/agents/rag_agent.py`, `backend/routers/rt_rag.py`.
* **Attività:**
    1.  Istituire l'agente "Safety Guardian" configurando il modello Groq `llama-3.1-8b-instant`.
    2.  Collegare l'istanza globale di `LanceDb` come `knowledge_base` dell'agente e abilitare il parametro `search_knowledge=True`.
    3.  Scrivere le direttive di sistema (System Instructions) per blindare l'agente: deve rispondere esclusivamente basandosi sui documenti recuperati dal database e deve applicare un filtro stringente sui metadati usando il paese estratto dalla richiesta. Se rileva situazioni ad alto rischio (guerre, epidemie, frontiere chiuse), deve contrassegnare il report con una stringa identificativa (es. `ALLERTA CRITICA`).

### Fase 3: Orchestrazione Sincrona e Flusso "Fail Fast" (Coordinator)
**Obiettivo:** Implementare il controllo di sicurezza obbligatorio e l'intervista condizionata all'interno della chat.

* **File coinvolti:** `backend/agents/coordinator_agent.py`.
* **Attività:**
    1.  **Integrazione Sincrona:** Quando l'utente inserisce una destinazione nella chat (es. *"Voglio andare in Somalia"*), il Coordinator interrompe temporaneamente la normale intervista e interroga immediatamente e in modo sincrono il Safety Expert.
    2.  **Generazione del Report Informativo per l'Utente:** Il Coordinator riceve la risposta dal Safety Expert e formula un resoconto chiaro, strutturato in paragrafi e liste puntate, indicando esplicitamente all'utente:
        * **Visti:** Necessità di visti d'ingresso, visti elettronici o particolari restrizioni sui passaporti.
        * **Condizioni di Salute e Vaccini:** Eventuali obblighi sanitari, profilassi consigliate o pericoli endemici.
        * **Sicurezza e Politica:** Indicazioni precise su conflitti in corso, rischi legati alla criminalità o instabilità politica (es. lo stato di guerra in Somalia).
        * **Nota Ufficiale Viaggiare Sicuri:** Al termine del report, il Coordinator deve inserire tassativamente una frase standard che raccomanda caldamente all'utente di visitare il sito ufficiale di *Viaggiare Sicuri* per raccogliere ulteriori informazioni e aggiornamenti dell'ultimo minuto.
    3.  **Logica di Controllo (Decision Node):**
        * *Caso Destinazione Sicura (Luce Verde):* Il Coordinator risponde con entusiasmo (*"Ottima destinazione!"*) e prosegue fluidamente l'intervista chiedendo le date di viaggio e l'aeroporto di partenza per attivare successivamente lo Scout Agent.
        * *Caso Destinazione a Rischio (Luce Rossa - Es. Somalia):* Il Coordinator espone le criticità rilevate dal RAG, interrompe la catena di pianificazione automatica (lo Scout Agent dei voli/hotel **non** viene invocato, bloccando preventivamente il consumo di token ed evitando timeout) e chiede esplicitamente conferma all'utente: *"Date le condizioni attuali, sei sicuro di voler procedere con la pianificazione per questa destinazione o preferisci valutare un'alternativa?"*. Il sistema avanzerà solo dietro esplicito input affermativo dell'utente.

### Fase 4: Pannello Admin e Caricamento Dinamico ("A Caldo")
**Obiettivo:** Consentire ai Superadmin di espandere la conoscenza del sistema direttamente dalla Dashboard web senza riavviare il backend.

* **File coinvolti:** `backend/routers/rt_rag.py`, `frontend/src/lib/components/AdminDashboard.svelte`.
* **Attività:**
    1.  **Endpoint di Upload:** Sviluppare in `rt_rag.py` un endpoint POST (es. `/api/admin/upload_document`) abilitato per ricevere file binari (PDF).
    2.  **Innesco Pipeline:** Una volta ricevuto il file, l'endpoint lo salva fisicamente in `backend/documentazione_pdf/` e invoca immediatamente (on-demand) la stessa funzione condivisa `process_and_embed_document(file_path)`. I nuovi chunk vettoriali con i rispettivi metadati vengono inseriti istantaneamente in LanceDB.
    3.  **Integrazione UI:** In `AdminDashboard.svelte`, mappare il componente di upload file per interfacciarsi con il nuovo endpoint del backend. Aggiungere indicatori visivi di caricamento (spinner) per gestire i secondi necessari alla conversione e all'embedding, mostrando infine un messaggio di successo a indicizzazione ultimata.

---

## 5. Tabella di Marcia Suggerita per lo Sviluppo

1.  **Step 1:** Implementare il modulo condiviso `document_processor.py` comprensivo dei due blocchi di controllo per l'idempotenza (File System e LanceDB). Testarlo isolatamente passandogli un file PDF per due volte consecutive e verificando dai log che la seconda volta l'esecuzione si interrompa immediatamente senza chiamare le API di Google.
2.  **Step 2:** Integrare il processor nel ciclo di `startup` del `main.py` per gestire il boot iniziale concorrente dei file pre-caricati (come `SOM.pdf`).
3.  **Step 3:** Configurare l'agente in `rag_agent.py` ed effettuare query di test dirette (es. sulla Somalia) per validare l'estrazione mirata via metadati su LanceDB.
4.  **Step 4:** Modificare l'orchestrazione gerarchica in `coordinator_agent.py` per inserire la chiamata sincrona al Safety Expert, la redazione del report formattato (Visti, Salute, Sicurezza + nota Viaggiare Sicuri) e la logica condizionale di interruzione del dialogo.
5.  **Step 5:** Finalizzare l'endpoint di upload in `rt_rag.py` e agganciarlo alla dashboard Svelte per permettere i caricamenti dinamici ad opera dell'amministratore.
