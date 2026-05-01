import sqlite3
import os
import json

from agno.team import Team

DB_CONVERSATIONS_PATH = os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")


def get_sessioni_utente(user_id: int) -> list[dict]:
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT name FROM sqlite_master 
        WHERE type='table' AND name='agent_sessions'
    """)
    if cursor.fetchone() is None:
        conn.close()
        return []  
    
    cursor.execute("""
        SELECT session_id, MIN(created_at) as data, metadata
        FROM agent_sessions
        WHERE user_id = ?
        GROUP BY session_id
        ORDER BY data DESC
    """, (str(user_id),))
    rows = cursor.fetchall()
    conn.close()

    # prima di aggiungere titolo in metadata
    # return [{"session_id": r[0], "titolo": r[0], "data": r[1]} for r in rows]

    risultati = []
    for r in rows:
        session_id, data, metadata_raw = r
        titolo = session_id
        if metadata_raw:
            try:
                meta = json.loads(json.loads(metadata_raw))
                titolo = meta.get("titolo", session_id)
                # print("metadata", meta)
            except (json.JSONDecodeError, TypeError):
                pass
        risultati.append({"session_id": session_id, "titolo": titolo, "data": data})
    return risultati


def set_titolo_sessione(session_id: str, titolo: str) -> None:
    """Salva il titolo della chat nel campo metadata della sessione."""
    print(f"Salvando titolo '{titolo}' per sessione {session_id}")
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT metadata FROM agent_sessions WHERE session_id = ?", (session_id,))
    row = cursor.fetchone()
    # print(f"Metadata esistente per sessione {session_id}: {row[0] if row else 'Nessuno'}")
    meta = {}
    meta = {}
    if row and row[0]:
        try:
            parsed = json.loads(row[0])
            if isinstance(parsed, dict):
                meta = parsed
        except (json.JSONDecodeError, TypeError):
            pass
    meta["titolo"] = titolo[:60]
    cursor.execute(
        "UPDATE agent_sessions SET metadata = ? WHERE session_id = ?",
        (json.dumps(json.dumps({"titolo": titolo[:60]}, ensure_ascii=False)), session_id),
    )
    cursor.execute("SELECT metadata FROM agent_sessions WHERE session_id = ?", (session_id,))
    # print(f"Metadata esistente per sessione {session_id}: {row[0] if row else 'Nessuno'}")
    conn.commit()
    conn.close()


def get_chat_history(team: Team, session_id: str):
    chat_history = team.get_chat_history(session_id=session_id)
    messages = []
    for msg in chat_history:
        if msg.role in ("user", "assistant"):
            messages.append({
                "role": msg.role,
                "content": msg.content,
            })
    return messages