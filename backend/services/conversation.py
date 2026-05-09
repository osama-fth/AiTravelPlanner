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
    risultati = []
    for r in rows:
        session_id, data, metadata_raw = r
        titolo = session_id
        if metadata_raw:
            try:
                meta = json.loads(json.loads(metadata_raw))
                titolo = meta.get("titolo", session_id)
            except (json.JSONDecodeError, TypeError):
                pass
        risultati.append({"session_id": session_id, "titolo": titolo, "data": str(data)})
    return risultati

def set_titolo_sessione(session_id: str, titolo: str) -> None:
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE agent_sessions SET metadata = ? WHERE session_id = ?",
        (json.dumps(json.dumps({"titolo": titolo[:60]}, ensure_ascii=False)), session_id),
    )
    conn.commit()
    conn.close()

def get_chat_history(team: Team, session_id: str) -> list[dict]:
    messages = []
    for msg in team.get_chat_history(session_id=session_id):
        if msg.role in ("user", "assistant"):
            messages.append({"role": msg.role, "content": msg.content})
    return messages

def delete_session_from_db(session_id: str) -> bool:
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM agent_sessions WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()
    return True
