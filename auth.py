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
            email TEXT UNIQUE,
            nome TEXT,
            cognome TEXT,
            password TEXT
        );
    ''')
    conn.commit()
    conn.close()


def creazione_utente(nome, cognome, email, password_hash: str):
    init_db()
    conn = sqlite3.connect(DB_USER_PATH)
    cursor = conn.cursor()

    try:
        cursor.execute(
            "INSERT INTO utenti (nome, cognome, email, password) VALUES (?, ?, ?, ?)",
            (nome, cognome, email, password_hash)
        )
        conn.commit()
        return True, "Registrazione SQL completata!"
    except sqlite3.IntegrityError:
        return False, "Email già esistente nel DB."
    finally:
        conn.close()


def login_utente(email, password_in_chiaro):
    init_db()
    conn = sqlite3.connect(DB_USER_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM utenti WHERE email = ?", (email,))
    user = cursor.fetchone()
    conn.close()

    if not user:
        return False, "Credenziali errate."

    password_salvata = user[4]  
    if bcrypt.checkpw(password_in_chiaro.encode("utf-8"), password_salvata.encode("utf-8")):
        return True, {"id_utente": user[0], "email": user[1], "nome": user[2], "cognome": user[3]}

    return False, "Credenziali errate."

def cancellazione_utente(email):
    init_db()
    conn = sqlite3.connect(DB_USER_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM utenti WHERE email = ?", (email,))
    eliminato = conn.total_changes
    conn.commit()
    conn.close()

    if eliminato > 0:
        return True, "Account rimosso dal DB."
    return False, "Utente non trovato."