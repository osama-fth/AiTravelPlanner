import sqlite3
import bcrypt
import os

DB_USER_PATH = os.getenv("DB_USER_PATH", "data/user.db")

def init_db():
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
            ("admin", "Admin", "Default", admin_email, password_hash)
        )
    conn.commit()
    conn.close()

def creazione_utente(ruolo: str,nome: str, cognome: str, email: str, password_hash: str):
    init_db()
    conn = sqlite3.connect(DB_USER_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO utenti (ruolo, nome, cognome, email, password) VALUES (?, ?, ?, ?, ?)",
            (ruolo, nome, cognome, email, password_hash)
        )
        conn.commit()
        return True, "Registrazione completata."
    except sqlite3.IntegrityError:
        return False, "Email già esistente."
    finally:
        conn.close()

def login_utente(email: str, password_in_chiaro: str):
    init_db()
    conn = sqlite3.connect(DB_USER_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM utenti WHERE email = ?", (email,))
    user = cursor.fetchone()
    conn.close()
    if not user:
        return False, "Credenziali errate."
    if bcrypt.checkpw(password_in_chiaro.encode("utf-8"), user[5].encode("utf-8")):
        return True, {"id_utente": user[0], "ruolo": user[1], "email": user[2], "nome": user[3], "cognome": user[4]}
    return False, "Credenziali errate."


def cancellazione_utente(email: str):
    init_db()
    conn = sqlite3.connect(DB_USER_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM utenti WHERE email = ?", (email,))
    eliminato = conn.total_changes
    conn.commit()
    conn.close()
    if eliminato > 0:
        return True, "Account rimosso."
    return False, "Utente non trovato."


def elenco_utenti():
    init_db()
    conn = sqlite3.connect(DB_USER_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id_utente, ruolo, email, nome, cognome FROM utenti")
    rows = cursor.fetchall()
    conn.close()
    return [
        {
            "id_utente": r[0],
            "ruolo": r[1],
            "email": r[2],
            "nome": r[3],
            "cognome": r[4]
        }
        for r in rows
    ]