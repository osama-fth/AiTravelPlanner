import sqlite3
import bcrypt
import os

DB_USER_PATH = os.getenv("DB_USER_PATH", "data/user.db")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@gmail.com")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin")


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
    admin_email = ADMIN_EMAIL
    admin_password = ADMIN_PASSWORD
    cursor.execute("SELECT 1 FROM utenti WHERE email = ?", (admin_email,))
    if cursor.fetchone() is None:
        password_hash = bcrypt.hashpw(admin_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        cursor.execute(
            "INSERT INTO utenti (ruolo, nome, cognome, email, password) VALUES (?, ?, ?, ?, ?)",
            ("admin", "Admin", "", admin_email, password_hash)
        )
    conn.commit()
    conn.close()
