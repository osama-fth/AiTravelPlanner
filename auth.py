import sqlite3

DB_PATH = "data/database.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS utenti (
            email TEXT PRIMARY KEY,
            nome TEXT,
            cognome TEXT,
            password TEXT
        )
    ''')
    conn.commit()
    conn.close()

def creazione_utente(nome, cognome, email, password):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        cursor.execute(
            "INSERT INTO utenti (nome, cognome, email, password) VALUES (?, ?, ?, ?)",
            (nome, cognome, email, password)
        )
        conn.commit()
        return True, "Registrazione SQL completata!"
    except sqlite3.IntegrityError:
        return False, "Email già esistente nel DB."
    finally:
        conn.close()

def login_utente(email, password):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM utenti WHERE email = ? AND password = ?", (email, password))
    user = cursor.fetchone()
    conn.close()
    
    if user:
        return True, {"email": user[0], "nome": user[1], "cognome": user[2]}
    return False, "Credenziali errate."

def cancellazione_utente(email):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM utenti WHERE email = ?", (email,))
    eliminato = conn.total_changes
    conn.commit()
    conn.close()
    
    if eliminato > 0:
        return True, "Account rimosso dal DB."
    return False, "Utente non trovato."