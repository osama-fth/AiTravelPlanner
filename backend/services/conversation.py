import sqlite3
import os
import json
import time
import uuid
from agno.team import Team

DB_CONVERSATIONS_PATH = os.getenv("DB_CONVERSATIONS_PATH", "data/conversations.db")


def _parse_runs(raw_runs: str | None) -> list[dict]:
    if not raw_runs:
        return []
    try:
        parsed = json.loads(raw_runs)
        if isinstance(parsed, str):
            parsed = json.loads(parsed)
        if isinstance(parsed, list):
            return [run for run in parsed if isinstance(run, dict)]
    except (json.JSONDecodeError, TypeError):
        return []
    return []


def _parse_session_data(raw_session_data: str | None) -> dict:
    if not raw_session_data:
        return {}
    try:
        parsed = json.loads(raw_session_data)
        if isinstance(parsed, str):
            parsed = json.loads(parsed)
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, TypeError):
        return {}
    return {}


def _build_reasoning_lookup(session_data: dict) -> dict[str, str]:
    lookup: dict[str, str] = {}
    steps_map = session_data.get("session_state", {}).get("reasoning_steps", {})
    if not isinstance(steps_map, dict):
        return lookup

    for run_id, steps in steps_map.items():
        if not run_id or not isinstance(steps, list):
            continue
        parts: list[str] = []
        for raw_step in steps:
            step = raw_step
            if isinstance(raw_step, str):
                try:
                    step = json.loads(raw_step)
                except (json.JSONDecodeError, TypeError):
                    step = None
            if not isinstance(step, dict):
                continue

            title = step.get("title")
            if isinstance(title, str) and title.strip():
                parts.append(f"## {title.strip()}")
            reasoning = step.get("reasoning")
            if isinstance(reasoning, str) and reasoning.strip():
                parts.append(reasoning.strip())
            action = step.get("action")
            if isinstance(action, str) and action.strip():
                parts.append(f"Azione: {action.strip()}")
            result = step.get("result")
            if isinstance(result, str) and result.strip():
                parts.append(f"Risultato: {result.strip()}")
            next_action = step.get("next_action")
            if isinstance(next_action, str) and next_action.strip():
                parts.append(f"Prossima azione: {next_action.strip()}")

        if parts:
            lookup[run_id] = "\n\n".join(parts)

    return lookup


def _serialize_json(value: object) -> str:
    return json.dumps(json.dumps(value, ensure_ascii=False))


def _format_error_message(text: str) -> str | None:
    if not text or not isinstance(text, str):
        return None
    if "429" in text or "RESOURCE_EXHAUSTED" in text:
        return "Hai inviato troppe richieste. Riprova tra poco."
    if "503" in text or "UNAVAILABLE" in text:
        return (
            "Il servizio e' momentaneamente non disponibile. "
            "Riprova piu tardi."
        )
    if "error" in text and "{" in text:
        return "Si e' verificato un errore. Riprova tra poco."
    return None


def _normalize_error_payload(text: str) -> str:
    if not text or not isinstance(text, str):
        return text
    trimmed = text.strip()
    if not trimmed.startswith("{"):
        return text
    try:
        payload = json.loads(trimmed)
    except json.JSONDecodeError:
        return text

    if not isinstance(payload, dict):
        return text
    error = payload.get("error")
    if not isinstance(error, dict):
        return text

    code = error.get("code")
    status = error.get("status")
    message = _format_error_message(str(code) if code is not None else "")
    if message:
        return message
    message = _format_error_message(str(status) if status is not None else "")
    if message:
        return message
    return "Si e' verificato un errore. Riprova tra poco."


def _build_history_from_runs(
    runs: list[dict],
    include_timestamps: bool = False,
    reasoning_lookup: dict[str, str] | None = None,
) -> list[dict]:
    messages: list[dict] = []
    runs_sorted = sorted(runs, key=lambda run: run.get("created_at") or 0)
    for run in runs_sorted:
        if not run.get("team_id"):
            continue
        if run.get("agent_id"):
            continue
        created_at = run.get("created_at") or 0
        input_content = run.get("input", {}).get("input_content")
        if isinstance(input_content, str) and input_content.strip():
            entry = {"role": "user", "content": input_content}
            if include_timestamps:
                entry["created_at"] = created_at
            messages.append(entry)
        elif input_content is not None:
            input_text = str(input_content).strip()
            if input_text:
                entry = {"role": "user", "content": input_text}
                if include_timestamps:
                    entry["created_at"] = created_at
                messages.append(entry)

        assistant_content = run.get("content")
        assistant_text = ""
        if isinstance(assistant_content, str):
            assistant_text = assistant_content
        elif assistant_content is not None:
            assistant_text = str(assistant_content)

        if assistant_text.strip():
            assistant_text = _normalize_error_payload(assistant_text)
            reasoning = None
            reasoning_content = run.get("reasoning_content")
            if isinstance(reasoning_content, str) and reasoning_content.strip():
                reasoning = _normalize_error_payload(reasoning_content)
            elif reasoning_lookup is not None:
                lookup_value = reasoning_lookup.get(run.get("run_id"))
                if isinstance(lookup_value, str) and lookup_value.strip():
                    reasoning = lookup_value

            entry = {
                "role": "assistant",
                "content": assistant_text,
            }
            if reasoning is not None:
                entry["reasoning"] = reasoning
            if include_timestamps:
                entry["created_at"] = created_at
            messages.append(entry)
    return messages

def add_error_run(
    session_id: str,
    user_id: int,
    user_message: str,
    assistant_message: str,
    reasoning_message: str,
) -> None:
    if not user_message or not str(user_message).strip():
        return
    if not assistant_message or not str(assistant_message).strip():
        return

    created_at = int(time.time())
    run_id = str(uuid.uuid4())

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
    runs = _parse_runs(raw_runs)
    session_data = _parse_session_data(raw_session_data)

    run_entry = {
        "run_id": run_id,
        "session_id": session_id,
        "team_id": team_id,
        "team_name": None,
        "agent_id": None,
        "user_id": stored_user_id or str(user_id),
        "input": {"input_content": str(user_message)},
        "content": str(assistant_message),
        "reasoning_content": str(reasoning_message),
        "created_at": created_at,
    }
    if team_data:
        try:
            parsed_team = json.loads(team_data)
            if isinstance(parsed_team, str):
                parsed_team = json.loads(parsed_team)
            if isinstance(parsed_team, dict):
                run_entry["team_name"] = parsed_team.get("name")
        except (json.JSONDecodeError, TypeError):
            pass

    runs.append(run_entry)

    session_state = session_data.setdefault("session_state", {})
    steps_map = session_state.setdefault("reasoning_steps", {})
    step = {
        "title": "Errore temporaneo",
        "action": "Suggerire di riprovare piu tardi.",
        "result": None,
        "reasoning": str(reasoning_message),
        "next_action": "continue",
        "confidence": 0.0,
    }
    steps_map[str(run_id)] = [json.dumps(step, ensure_ascii=False)]

    cursor.execute(
        "UPDATE agent_sessions SET runs = ?, session_data = ?, updated_at = ? WHERE session_id = ?",
        (
            _serialize_json(runs),
            _serialize_json(session_data),
            created_at,
            session_id,
        ),
    )
    conn.commit()
    conn.close()


def _get_history_from_db(session_id: str) -> list[dict]:
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT runs, session_data FROM agent_sessions WHERE session_id = ?",
        (session_id,),
    )
    row = cursor.fetchone()
    conn.close()

    runs = _parse_runs(row[0]) if row and row[0] else []
    session_data = _parse_session_data(row[1]) if row and row[1] else {}
    reasoning_lookup = _build_reasoning_lookup(session_data) if session_data else {}

    run_history = (
        _build_history_from_runs(
            runs,
            include_timestamps=True,
            reasoning_lookup=reasoning_lookup,
        )
        if runs
        else []
    )
    if not run_history:
        return []

    run_history.sort(key=lambda item: item.get("created_at") or 0)
    for entry in run_history:
        entry.pop("created_at", None)
    return run_history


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
    history = _get_history_from_db(session_id)
    if history:
        return history

    messages = []
    for msg in team.get_chat_history(session_id=session_id):
        if msg.role in ("user", "assistant"):
            content = msg.content or ""
            if isinstance(content, str) and not content.strip():
                continue
            messages.append({"role": msg.role, "content": msg.content})
    return messages


def delete_session_from_db(session_id: str) -> bool:
    conn = sqlite3.connect(DB_CONVERSATIONS_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM agent_sessions WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()
    return True
