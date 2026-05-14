import sqlite3
import os
import json
import time
import uuid

DB_CONVERSATIONS_PATH = os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")

# ---------------------------------------------------------------------------
# Helpers JSON
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Normalizzazione errori
# ---------------------------------------------------------------------------

_ERROR_PATTERNS = {
    ("429", "RESOURCE_EXHAUSTED"): "Hai inviato troppe richieste. Riprova tra poco.",
    ("503", "UNAVAILABLE"): "Il servizio e' momentaneamente non disponibile. Riprova piu tardi.",
}

_SYSTEM_ERROR_TOKENS = (
    "MALFORMED_FUNCTION_CALL", "FINISHREASON", "MAX RETRIES",
    "NOT_FOUND", "VALIDATION ERROR", "RESOURCE_EXHAUSTED", "UNAVAILABLE",
)

GENERIC_ERROR = "Si e' verificato un errore. Riprova tra poco."


def _match_error_pattern(text: str) -> str | None:
    for tokens, message in _ERROR_PATTERNS.items():
        if any(t in text for t in tokens):
            return message
    return None


def _normalize_json_error(text: str) -> str:
    try:
        payload = json.loads(text.strip())
        error = payload.get("error", {})
        return (
            _match_error_pattern(str(error.get("code", "")))
            or _match_error_pattern(str(error.get("status", "")))
            or GENERIC_ERROR
        )
    except (json.JSONDecodeError, TypeError):
        return text


def normalize_error_message(text: str | None) -> str:
    if not text:
        return ""
    raw = str(text).strip()

    if raw.startswith("{"):
        return _normalize_json_error(raw)

    match = _match_error_pattern(raw)
    if match:
        return match

    # Prova a estrarre un JSON embedded
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        candidate = raw[start:end + 1]
        normalized = _normalize_json_error(candidate)
        if normalized != candidate:
            return normalized

    if any(t in raw.upper() for t in _SYSTEM_ERROR_TOKENS):
        return GENERIC_ERROR

    return raw


def error_to_user_message(text: str | None) -> str:
    return _match_error_pattern(str(text or "")) or GENERIC_ERROR


# ---------------------------------------------------------------------------
# Sessioni
# ---------------------------------------------------------------------------

def _connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_CONVERSATIONS_PATH)


def ensure_session_row(session_id: str, user_id: int, team_id: str, team_name: str | None) -> None:
    if not session_id:
        return
    with _connect() as conn:
        if conn.execute("SELECT 1 FROM agent_sessions WHERE session_id = ?", (session_id,)).fetchone():
            return
        now = int(time.time())
        conn.execute(
            """INSERT INTO agent_sessions
               (session_id, session_type, team_id, user_id,
                session_data, team_data, metadata, runs, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id, "team", team_id, str(user_id),
                _serialize({}),
                _serialize({"id": team_id, "name": team_name} if team_id else {}),
                _serialize({}), _serialize([]),
                now, now,
            ),
        )


def upsert_run_entry(
    session_id: str,
    user_id: int,
    user_message: str,
    assistant_message: str,
    reasoning_message: str | None = None,
    run_id: str | None = None,
    status: str | None = None,
    error_type: str | None = None,
    team_id: str | None = None,
    team_name: str | None = None,
) -> None:
    if not str(assistant_message).strip():
        return
    if not str(user_message).strip() and not run_id:
        return

    if team_id:
        ensure_session_row(session_id, user_id, team_id, team_name)

    with _connect() as conn:
        row = conn.execute(
            "SELECT runs, session_data, team_id, team_data, user_id FROM agent_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()

    if not row:
        return

    raw_runs, raw_session_data, stored_team_id, raw_team_data, stored_user_id = row
    runs: list[dict] = _parse_json(raw_runs, [])
    session_data: dict = _parse_json(raw_session_data, {})

    resolved_team_id = stored_team_id or team_id or "travel-team"
    resolved_team_name = team_name or (_parse_json(raw_team_data, {}).get("name") if raw_team_data else None)

    def _apply_update(run: dict) -> None:
        run["content"] = str(assistant_message)
        if reasoning_message:
            run["reasoning_content"] = str(reasoning_message)
        if status:
            run["status"] = status
        if error_type:
            run["error_type"] = error_type

    # 1. Aggiorna per run_id
    updated = False
    if run_id:
        for run in runs:
            if run.get("run_id") == run_id:
                _apply_update(run)
                updated = True
                break

    # 2. Aggiorna per messaggio utente (run senza contenuto)
    if not updated and user_message:
        for run in reversed(runs):
            if (
                str(run.get("input", {}).get("input_content") or "") == str(user_message)
                and not str(run.get("content") or "").strip()
            ):
                _apply_update(run)
                updated = True
                break

    # 3. Inserisce una nuova run
    if not updated and user_message:
        runs.append({
            "run_id": run_id or str(uuid.uuid4()),
            "session_id": session_id,
            "team_id": resolved_team_id,
            "team_name": resolved_team_name,
            "agent_id": None,
            "user_id": stored_user_id or str(user_id),
            "input": {"input_content": str(user_message)},
            "content": str(assistant_message),
            "reasoning_content": str(reasoning_message) if reasoning_message else None,
            "created_at": int(time.time()),
            "status": status,
            "error_type": error_type,
        })

    with _connect() as conn:
        conn.execute(
            "UPDATE agent_sessions SET runs = ?, session_data = ?, updated_at = ? WHERE session_id = ?",
            (_serialize(runs), _serialize(session_data), int(time.time()), session_id),
        )


# ---------------------------------------------------------------------------
# Lettura storico
# ---------------------------------------------------------------------------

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
            for label, key in [("", "title"), ("Azione: ", "action"), ("Risultato: ", "result"), ("Prossima azione: ", "next_action")]:
                val = step.get(key, "")
                if val:
                    parts.append(f"## {val.strip()}" if key == "title" else f"{label}{val.strip()}")
            if step.get("reasoning"):
                parts.append(step["reasoning"].strip())
        if parts:
            lookup[run_id] = "\n\n".join(parts)
    return lookup


def _build_messages(runs: list[dict], reasoning_lookup: dict[str, str] | None = None) -> list[dict]:
    messages = []
    for run in sorted(runs, key=lambda r: r.get("created_at") or 0):
        if not run.get("team_id") or run.get("agent_id"):
            continue

        user_text = str(run.get("input", {}).get("input_content") or "").strip()
        if user_text:
            messages.append({"role": "user", "content": user_text, "created_at": run.get("created_at") or 0})

        assistant_text = normalize_error_message(str(run.get("content") or "").strip())
        if assistant_text:
            entry: dict = {
                "role": "assistant",
                "content": assistant_text,
                "created_at": run.get("created_at") or 0,
            }
            if run.get("status"):
                entry["status"] = run["status"]
            reasoning = run.get("reasoning_content") or (reasoning_lookup or {}).get(run.get("run_id"))
            if reasoning:
                entry["reasoning"] = normalize_error_message(str(reasoning).strip())
            messages.append(entry)

    return messages


def get_chat_history(session_id: str) -> list[dict]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT runs, session_data FROM agent_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()

    if not row:
        return []

    runs = _parse_json(row[0], [])
    session_data = _parse_json(row[1], {})
    messages = _build_messages(runs, _get_reasoning_lookup(session_data))
    messages.sort(key=lambda m: m.get("created_at") or 0)
    for m in messages:
        m.pop("created_at", None)
    return messages


# ---------------------------------------------------------------------------
# Gestione sessioni utente
# ---------------------------------------------------------------------------

def get_sessioni_utente(user_id: int) -> list[dict]:
    with _connect() as conn:
        if not conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='agent_sessions'").fetchone():
            return []
        rows = conn.execute(
            """SELECT session_id, MIN(created_at) as data, metadata
               FROM agent_sessions WHERE user_id = ?
               GROUP BY session_id ORDER BY data DESC""",
            (str(user_id),),
        ).fetchall()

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
    with _connect() as conn:
        conn.execute(
            "UPDATE agent_sessions SET metadata = ? WHERE session_id = ?",
            (_serialize({"titolo": titolo[:60]}), session_id),
        )


def delete_session_from_db(session_id: str) -> bool:
    with _connect() as conn:
        conn.execute("DELETE FROM agent_sessions WHERE session_id = ?", (session_id,))
    return True