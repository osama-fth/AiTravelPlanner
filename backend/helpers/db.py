import sqlite3
import bcrypt
import os

DB_USER_PATH = os.getenv("DB_USER_PATH", "data/user.db")
DB_CONVERSATION_PATH = os.getenv("DB_CONVERSATION_PATH", "data/conversations.db")


def init_agno_db():
    """Inizializza il database delle conversazioni con le tabelle Agno."""
    os.makedirs(os.path.dirname(DB_CONVERSATION_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_CONVERSATION_PATH)
    cursor = conn.cursor()
    cursor.executescript('''
        CREATE TABLE IF NOT EXISTS agno_schema_versions (
            table_name VARCHAR NOT NULL, 
            version VARCHAR NOT NULL, 
            created_at VARCHAR NOT NULL, 
            updated_at VARCHAR, 
            PRIMARY KEY (table_name)
        );

        CREATE INDEX IF NOT EXISTS idx_agno_schema_versions_created_at ON agno_schema_versions (created_at);

        CREATE TABLE IF NOT EXISTS agent_sessions (
            session_id VARCHAR NOT NULL, 
            session_type VARCHAR NOT NULL, 
            agent_id VARCHAR, 
            team_id VARCHAR, 
            workflow_id VARCHAR, 
            user_id VARCHAR, 
            session_data JSON, 
            agent_data JSON, 
            team_data JSON, 
            workflow_data JSON, 
            metadata JSON, 
            runs JSON, 
            summary JSON, 
            created_at BIGINT NOT NULL, 
            updated_at BIGINT, 
            PRIMARY KEY (session_id)
        );

        CREATE INDEX IF NOT EXISTS idx_agent_sessions_session_type ON agent_sessions (session_type);
        CREATE INDEX IF NOT EXISTS idx_agent_sessions_created_at ON agent_sessions (created_at);      
    ''')
    conn.commit()
    conn.close()


def init_db():
    """Inizializza il database degli utenti."""
    os.makedirs(os.path.dirname(DB_USER_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_USER_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS utenti (
            id_utente INTEGER PRIMARY KEY AUTOINCREMENT,
            ruolo TEXT DEFAULT 'utente',
            email TEXT UNIQUE,
            nome TEXT,
            cognome TEXT,
            password TEXT
        );        
    ''')
    admin_email = "admin@gmail.com"
    admin_password = "admin"
    cursor.execute("SELECT 1 FROM utenti WHERE email = ?", (admin_email,))
    if cursor.fetchone() is None:
        password_hash = bcrypt.hashpw(admin_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        cursor.execute(
            "INSERT INTO utenti (ruolo, nome, cognome, email, password) VALUES (?, ?, ?, ?, ?)",
            ("admin", "Admin", "", admin_email, password_hash)
        )
    conn.commit()
    conn.close()


def init_all_dbs():
    """Inizializza tutti i database necessari."""
    init_db()
    init_agno_db()
