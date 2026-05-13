import sqlite3
import os
import json
import time
import uuid

DB_CONVERSATIONS_PATH = os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")


def _parse_json(raw: str | None, fallback):
    if not raw:
        return fallback
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, str):
            parsed = json.loads(parsed)
        return parsed if isinstance(parsed, type(fallback)) else fallback
    except (json.JSONDecodeError, TypeError):
        return fallback


def _serialize(value) -> str:
    return json.dumps(json.dumps(value, ensure_ascii=False))


def _format_error(text: str) -> str | None:
    if not text:
        return None
    if "429" in text or "RESOURCE_EXHAUSTED" in text:
        return "Hai inviato troppe richieste. Riprova tra poco."
    if "503" in text or "UNAVAILABLE" in text:
        return "Il servizio e' momentaneamente non disponibile. Riprova piu tardi."
    if "error" in text and "{" in text:
        return "Si e' verificato un errore. Riprova tra poco."
    return None


def _normalize_error(text: str) -> str:
    if not text or not text.strip().startswith("{"):
        return text
    try:
        payload = json.loads(text.strip())
        error = payload.get("error", {})
        msg = _format_error(str(error.get("code", ""))) or _format_error(str(error.get("status", "")))
        return msg or "Si e' verificato un errore. Riprova tra poco."
    except (json.JSONDecodeError, TypeError):
        return text


def _get_reasoning_lookup(session_data: dict) -> dict[str, str]:
    lookup = {}
    steps_map = session_data.get("session_state", {}).get("reasoning_steps", {})

    for run_id, steps in steps_map.items():
        if not run_id or not isinstance(steps, list):
            continue
        parts = []
        for raw_step in steps:
            try:
                step = json.loads(raw_step) if isinstance(raw_step, str) else raw_step
            except (json.JSONDecodeError, TypeError):
                continue
            if not isinstance(step, dict):
                continue
            if step.get("title"):
                parts.append(f"## {step['title'].strip()}")
            if step.get("reasoning"):
                parts.append(step["reasoning"].strip())
            if step.get("action"):
                parts.append(f"Azione: {step['action'].strip()}")
            if step.get("result"):
                parts.append(f"Risultato: {step['result'].strip()}")
            if step.get("next_action"):
                parts.append(f"Prossima azione: {step['next_action'].strip()}")
        if parts:
            lookup[run_id] = "\n\n".join(parts)

    return lookup


def _build_messages(runs: list[dict], reasoning_lookup: dict[str, str] = None) -> list[dict]:
    messages = []
    for run in sorted(runs, key=lambda r: r.get("created_at") or 0):
        if not run.get("team_id") or run.get("agent_id"):
            continue

        user_text = str(run.get("input", {}).get("input_content") or "").strip()
        if user_text:
            messages.append({"role": "user", "content": user_text, "created_at": run.get("created_at") or 0})

        assistant_text = _normalize_error(str(run.get("content") or "").strip())
        if assistant_text:
            entry = {"role": "assistant", "content": assistant_text, "created_at": run.get("created_at") or 0}
            reasoning = run.get("reasoning_content") or (reasoning_lookup or {}).get(run.get("run_id"))
            if reasoning:
                entry["reasoning"] = _normalize_error(str(reasoning).strip())
            messages.append(entry)

    return messages


def _get_history_from_db(session_id: str) -> list[dict]:
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT runs, session_data FROM agent_sessions WHERE session_id = ?", (session_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return []

    runs = _parse_json(row[0], [])
    session_data = _parse_json(row[1], {})
    reasoning_lookup = _get_reasoning_lookup(session_data)

    messages = _build_messages(runs, reasoning_lookup)
    messages.sort(key=lambda m: m.get("created_at") or 0)
    for m in messages:
        m.pop("created_at", None)
    return messages


def get_chat_history(session_id: str) -> list[dict]:
    return _get_history_from_db(session_id)


def get_sessioni_utente(user_id: int) -> list[dict]:
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='agent_sessions'")
    if not cursor.fetchone():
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
    for session_id, data, metadata_raw in rows:
        titolo = session_id
        if metadata_raw:
            try:
                titolo = json.loads(json.loads(metadata_raw)).get("titolo", session_id)
            except (json.JSONDecodeError, TypeError):
                pass
        risultati.append({"session_id": session_id, "titolo": titolo, "data": str(data)})
    return risultati


def set_titolo_sessione(session_id: str, titolo: str) -> None:
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE agent_sessions SET metadata = ? WHERE session_id = ?",
        (_serialize({"titolo": titolo[:60]}), session_id),
    )
    conn.commit()
    conn.close()


def add_error_run(session_id: str, user_id: int, user_message: str, assistant_message: str, reasoning_message: str) -> None:
    if not str(user_message).strip() or not str(assistant_message).strip():
        return

    run_id = str(uuid.uuid4())
    created_at = int(time.time())

    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT runs, session_data, team_id, team_data, user_id FROM agent_sessions WHERE session_id = ?",
        (session_id,),
    )
    row = cursor.fetchone()
    if not row:
        conn.close()
        return

    raw_runs, raw_session_data, team_id, team_data, stored_user_id = row
    runs = _parse_json(raw_runs, [])
    session_data = _parse_json(raw_session_data, {})

    team_name = None
    if team_data:
        try:
            team_name = _parse_json(team_data, {}).get("name")
        except Exception:
            pass

    runs.append({
        "run_id": run_id,
        "session_id": session_id,
        "team_id": team_id,
        "team_name": team_name,
        "agent_id": None,
        "user_id": stored_user_id or str(user_id),
        "input": {"input_content": str(user_message)},
        "content": str(assistant_message),
        "reasoning_content": str(reasoning_message),
        "created_at": created_at,
    })

    steps_map = session_data.setdefault("session_state", {}).setdefault("reasoning_steps", {})
    steps_map[run_id] = [json.dumps({
        "title": "Errore temporaneo",
        "action": "Suggerire di riprovare piu tardi.",
        "result": None,
        "reasoning": str(reasoning_message),
        "next_action": "continue",
        "confidence": 0.0,
    }, ensure_ascii=False)]

    cursor.execute(
        "UPDATE agent_sessions SET runs = ?, session_data = ?, updated_at = ? WHERE session_id = ?",
        (_serialize(runs), _serialize(session_data), created_at, session_id),
    )
    conn.commit()
    conn.close()


def delete_session_from_db(session_id: str) -> bool:
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM agent_sessions WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()
    return True