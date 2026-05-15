"""
Servizi di persistenza per le conversazioni.

Note di architettura:
- Lo storage di Agno (SqliteDb) salva le sessioni nella tabella `agent_sessions`.
- In stream mode, quando un guardrail blocca, Agno emette un evento TeamRunError
  e persiste comunque la run nel DB. Il `content` della run salvata è il
  messaggio RAW del guardrail. In `get_chat_history` lo intercettiamo e lo
  sostituiamo con il testo umanizzato in italiano, marcando lo status come 'blocked'.
- Quando un guardrail blocca il PRIMO messaggio di una sessione, Agno non lancia
  l'autogenerazione del session_name. Per evitare titoli vuoti in sidebar usiamo
  come fallback il primo messaggio utente troncato.
"""

from __future__ import annotations

import json
import os
import sqlite3
from typing import Any

from services.humanizer import classify_run_content, looks_like_guardrail

DB_CONVERSATIONS_PATH = os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")

FALLBACK_TITLE = "Nuova conversazione"
FALLBACK_TITLE_MAX_LEN = 60


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_CONVERSATIONS_PATH)


def _parse_json(raw: Any, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, str):
            parsed = json.loads(parsed)
        return parsed if isinstance(parsed, type(fallback)) else fallback
    except (json.JSONDecodeError, TypeError):
        return fallback


def _truncate_title(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return FALLBACK_TITLE
    if len(text) <= FALLBACK_TITLE_MAX_LEN:
        return text
    return text[: FALLBACK_TITLE_MAX_LEN - 3].rstrip() + "..."


def _first_user_message(runs: list) -> str | None:
    """Ritorna il primo input_content (messaggio utente) tra le run del team."""
    for run in sorted(runs, key=lambda r: r.get("created_at") or 0):
        if not run.get("team_id") or run.get("agent_id"):
            continue
        user_text = str(run.get("input", {}).get("input_content") or "").strip()
        if user_text:
            return user_text
    return None


def _extract_title(runs_raw: Any, session_data_raw: Any) -> str:
    """
    Determina il titolo della sessione, in ordine:
      1. session_name autogenerato da Agno (in session_data.session_name / session_state)
      2. primo messaggio utente troncato
      3. fallback statico
    """
    session_data = _parse_json(session_data_raw, {})
    name = (
        session_data.get("session_name")
        or session_data.get("session_state", {}).get("session_name")
    )
    if name:
        return str(name)

    runs = _parse_json(runs_raw, [])
    first_msg = _first_user_message(runs)
    if first_msg:
        return _truncate_title(first_msg)

    return FALLBACK_TITLE


# ---------------------------------------------------------------------------
# Lettura storico
# ---------------------------------------------------------------------------

def _get_reasoning_lookup(session_data: dict) -> dict:
    """Ricostruisce il ragionamento dai reasoning_steps che Agno salva in session_data."""
    lookup: dict[str, str] = {}
    steps_map = session_data.get("session_state", {}).get("reasoning_steps", {})
    for run_id, steps in steps_map.items():
        if not run_id or not isinstance(steps, list):
            continue
        parts: list[str] = []
        for raw_step in steps:
            try:
                step = json.loads(raw_step) if isinstance(raw_step, str) else raw_step
            except (json.JSONDecodeError, TypeError):
                continue
            if not isinstance(step, dict):
                continue
            if step.get("title"):
                parts.append(f"## {step['title'].strip()}")
            for label, key in [
                ("Azione: ", "action"),
                ("Risultato: ", "result"),
                ("Prossima azione: ", "next_action"),
            ]:
                if step.get(key):
                    parts.append(f"{label}{step[key].strip()}")
            if step.get("reasoning"):
                parts.append(step["reasoning"].strip())
        if parts:
            lookup[run_id] = "\n\n".join(parts)
    return lookup


def get_chat_history(session_id: str) -> list:
    """Ricostruisce lo storico dei messaggi di una sessione, propagando lo status."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT runs, session_data FROM agent_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()

    if not row:
        return []

    runs = _parse_json(row[0], [])
    session_data = _parse_json(row[1], {})
    reasoning_lookup = _get_reasoning_lookup(session_data)

    messages: list[dict] = []
    for run in sorted(runs, key=lambda r: r.get("created_at") or 0):
        if not run.get("team_id") or run.get("agent_id"):
            continue

        assistant_text = str(run.get("content") or "").strip()
        if not assistant_text:
            continue

        if looks_like_guardrail(assistant_text):
            user_text = str(run.get("input", {}).get("input_content") or "").strip()
            if user_text:
                messages.append({"role": "user", "content": user_text})
            humanized, status = classify_run_content(assistant_text)
            entry: dict[str, Any] = {
                "role": "assistant",
                "content": humanized,
                "status": status,  # 'blocked'
            }
        else:
            status_raw = str(run.get("status") or "ok").strip().lower()
            if status_raw in {"error", "timeout"}:
                continue
            user_text = str(run.get("input", {}).get("input_content") or "").strip()
            if user_text:
                messages.append({"role": "user", "content": user_text})
            entry = {
                "role": "assistant",
                "content": assistant_text,
                "status": run.get("status") or "ok",
            }
            reasoning = (
                run.get("reasoning_content")
                or reasoning_lookup.get(run.get("run_id"))
            )
            if reasoning:
                entry["reasoning"] = str(reasoning).strip()

        messages.append(entry)

    return messages


# ---------------------------------------------------------------------------
# Gestione sessioni utente
# ---------------------------------------------------------------------------

def get_sessioni_utente(user_id: int) -> list:
    """
    Restituisce l'elenco delle sessioni di un utente con titolo già risolto.
    Niente istanziazione del team: tutto direttamente dal DB (più veloce e
    funziona anche per sessioni create da guardrail bloccati).
    """
    with _connect() as conn:
        if not conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='agent_sessions'"
        ).fetchone():
            return []
        rows = conn.execute(
            """SELECT session_id, runs, session_data, created_at
               FROM agent_sessions
               WHERE user_id = ?
               ORDER BY created_at DESC""",
            (str(user_id),),
        ).fetchall()

    risultati: list[dict] = []
    for session_id, runs_raw, session_data_raw, created_at in rows:
        titolo = _extract_title(runs_raw, session_data_raw)
        risultati.append(
            {"session_id": session_id, "titolo": titolo, "data": str(created_at)}
        )
    return risultati


def get_session_name_only(session_id: str) -> str | None:
    """
    Legge il nome della sessione direttamente dal DB.
    Usa la stessa logica di fallback di `get_sessioni_utente`.
    """
    with _connect() as conn:
        if not conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='agent_sessions'"
        ).fetchone():
            return None
        row = conn.execute(
            "SELECT runs, session_data FROM agent_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()

    if not row:
        return None
    return _extract_title(row[0], row[1])


def delete_session_from_db(session_id: str) -> bool:
    with _connect() as conn:
        conn.execute("DELETE FROM agent_sessions WHERE session_id = ?", (session_id,))
    return True
