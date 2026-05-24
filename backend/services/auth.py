import sqlite3
import bcrypt
import os
import json
import lancedb
from helpers.db import init_db

DB_USER_PATH = os.getenv("DB_USER_PATH", "data/user.db")
VECTOR_DB_PATH = os.getenv("VECTOR_DB_PATH", "data/lancedb")
VECTOR_DB_TABLE = os.getenv("VECTOR_DB_TABLE", "viaggiare_sicuri")


def creazione_utente(ruolo: str, nome: str, cognome: str, email: str, password_hash: str):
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


def elenco_paesi():
    db = lancedb.connect(VECTOR_DB_PATH)
    table = db.open_table(VECTOR_DB_TABLE)
    rows = table.to_arrow().to_pylist()

    conteggi = {}

    for row in rows:
        payload = row.get("payload")
        if not payload:
            continue

        data = json.loads(payload)
        meta = data.get("meta_data") or {}
        paese = meta.get("paese")
        if not paese:
            continue

        conteggi[paese] = conteggi.get(paese, 0) + 1

    return [{"paese": p, "numChunk": conteggi[p]} for p in sorted(conteggi)]
