# AiTravelPlanner

Applicazione intelligente per la pianificazione di viaggi sicuri con agenti AI specializzati.

## Prerequisiti

- **Node.js** (scaricare da https://nodejs.org se non disponibile)
- **Python**
- **API Keys**: Groq (https://console.groq.com) e Google GenAI (https://ai.google.dev)

## Configurazione

### 1. Backend - Ambiente Python

```bash
# dalla radice del progetto
cd /backend
python -m venv venv
```

Attivare il venv:

**Windows:**

```bash
venv\Scripts\Activate
```

**macOS/Linux:**

```bash
source venv/bin/activate
```

Installare le dipendenze:

```bash
pip install -r requirements.txt
```

### 2. Backend - Variabili d'Ambiente

Creare il file `backend/.env` partendo dal file .env.example:

### 3. Frontend - Dipendenze

Se `npm` non è disponibile, installare Node.js da https://nodejs.org

Installare pnpm (gestore pacchetti veloce):

```bash
npm install -g pnpm
```

Installare le dipendenze frontend:

```bash
cd frontend
pnpm i
```

## Avviare l'Applicazione

Aprire **due terminali** nella cartella radice del progetto:

### Terminal 1 - Backend

```bash
cd backend
uvicorn main:app
```

Backend disponibile su: `http://localhost:8000`

### Terminal 2 - Frontend

```bash
cd frontend
pnpm dev
```

Applicazione web disponibile su: `http://localhost:5173`

## Al Primo Avvio

Il backend crea automaticamente:

- **Database SQLite** (`backend/data/user.db`) con schema utenti
- **Utente admin**: email `admin@gmail.com`, password `admin`
- **Knowledge base vettoriale** (`backend/data/lancedb/`):
  - Elabora i PDF dalla cartella `backend/knowledge_pdf/`
  - Genera embeddings tramite API Google
  - Indicizza tutto in LanceDB per la ricerca semantica

> Per aggiungere nuovi paesi: posizionare i PDF in `backend/knowledge_pdf/` e riavviare il backend,
> oppure utilizzare la funzione di caricamento PDF tramite frontend.

## Cosa Aspettarsi

### Login

Aprire `http://localhost:5173`, effettuare il login con:

- Email: `admin@gmail.com`
- Password: `admin`

### Funzionalità

- Chat intelligente con analisi IA sulla sicurezza dei viaggi e pianificazione
- Ricerca semantica sulla knowledge base di paesi
- Dashboard admin per gestione utenti
- Agenti specializzati: Coordinator, Scout, Security Expert

## Architettura

| Componente                 | Tech                          | Porta                           |
| -------------------------- | ----------------------------- | ------------------------------- |
| **Backend API**            | FastAPI + SQLite + LanceDB    | 8000                            |
| **Frontend**               | SvelteKit + Vite + TypeScript | 5173                            |
| **Database Utenti**        | SQLite                        | `backend/data/user.db`          |
| **Vector DB**              | LanceDB                       | `backend/data/lancedb/`         |
| **Database Conversazioni** | SQLite                        | `backend/data/conversations.db` |
