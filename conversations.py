import sqlite3
import os
import json

from agno.agent import Agent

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
        SELECT session_id, MIN(created_at) as data
        FROM agent_sessions
        WHERE user_id = ?
        GROUP BY session_id
        ORDER BY data DESC
    """, (str(user_id),))
    rows = cursor.fetchall()
    conn.close()
    return [{"session_id": r[0], "titolo": r[0], "data": r[1]} for r in rows]


def get_chat_history(agent: Agent, session_id: str):
    chat_history = agent.get_chat_history(session_id=session_id)
    messages = []
    for msg in chat_history:
        if msg.role in ("user", "assistant"):
            messages.append({
                "role": msg.role,
                "content": msg.content,
            })
    return messages