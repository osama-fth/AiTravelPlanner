import threading
import time

from fastapi import APIRouter, HTTPException

from agents.coordinator_agent import create_coordinator_agent
from models.conversation_model import ChatRequest, ChatResponse, CancelRunRequest, CancelRunResponse
from services.conversation import (
    ensure_session_row,
    error_to_user_message,
    normalize_error_message,
    upsert_run_entry,
)

from agno.exceptions import InputCheckError
from agno.run.agent import RunEvent
from agno.run.base import RunStatus
from agno.run.team import TeamRunEvent

router = APIRouter(prefix="/agent")

RUNS_LOCK = threading.Lock()
ACTIVE_RUNS: dict[str, dict[str, str]] = {}

RUN_TIMEOUT_SECONDS = 120
DEFAULT_TEAM_ID = "travel-team"
DEFAULT_TEAM_NAME = "AiTravelPlanner Team"


def _save_run(session_id, user_id, message, response_text, reasoning, run_id, team, status, error_type=None):
    upsert_run_entry(
        session_id=session_id,
        user_id=user_id,
        user_message=message,
        assistant_message=response_text,
        reasoning_message=reasoning,
        run_id=run_id,
        status=status,
        error_type=error_type,
        team_id=team.id,
        team_name=team.name,
    )


def _stream_team_run(team, message, session_id):    
    content_pieces: list[str] = []
    reasoning: str | None = None
    run_id: str | None = None
    error_text = error_type = error_id = None
    timed_out = False
    started_at = time.monotonic()

    team_run_error = getattr(TeamRunEvent, "run_error", None)
    run_error = getattr(RunEvent, "run_error", None)

    for chunk in team.run(message, stream=True, stream_events=True):
        if run_id is None and chunk.run_id:
            run_id = chunk.run_id
            with RUNS_LOCK:
                ACTIVE_RUNS[session_id] = {"run_id": run_id, "user_message": message}

        if chunk.event == TeamRunEvent.run_content:
            content_pieces.append(chunk.content or "")

        if not error_text:
            error_text = (
                str(getattr(chunk, "error", None) or getattr(chunk, "errors", None) or "")
                or str(getattr(chunk, "exception", None) or "")
                or None
            )

        if (team_run_error or run_error) and chunk.event in (team_run_error, run_error):
            if getattr(chunk, "content", None):
                error_text = str(chunk.content)
            error_type = getattr(chunk, "error_type", None) or error_type
            error_id = getattr(chunk, "error_id", None) or error_id

        if hasattr(chunk, "reasoning_content") and chunk.reasoning_content:
            reasoning = chunk.reasoning_content

        if chunk.event in (TeamRunEvent.run_cancelled, RunEvent.run_cancelled):
            return "".join(content_pieces), reasoning, run_id, False, {"cancelled": True}

        if hasattr(chunk, "status") and chunk.status == RunStatus.completed:
            break

        if (time.monotonic() - started_at) > RUN_TIMEOUT_SECONDS:
            timed_out = True
            break

    if not timed_out:
        with RUNS_LOCK:
            ACTIVE_RUNS.pop(session_id, None)

    error_info = {"text": error_text, "type": error_type, "id": error_id} if error_text else None
    return "".join(content_pieces), reasoning, run_id, timed_out, error_info


def _build_response(raw_content, reasoning, timed_out, error_info):
    if error_info and error_info.get("cancelled"):
        return "Operazione annullata. Se vuoi, puoi riprovare.", "cancelled", "cancelled"

    content = normalize_error_message(raw_content)

    if error_info and not timed_out:
        label = error_info.get("id") or error_info.get("type")
        
        if label:
            text = f"Richiesta bloccata.\nGuardrail: rilevato {label}"
            return text, "error", label
            
        elif not content:
            text = error_to_user_message(error_info["text"])
            return text, "error", "error"
            
    if timed_out:
        suffix = (
            f"{content}\n\n" if content else ""
        ) + "La risposta sta impiegando piu tempo del previsto. Vuoi che riprovi o restringiamo la richiesta?"
        return suffix, "timeout", "timeout"

    if not content:
        return "Nessuna risposta disponibile. Riprova tra poco.", "error", "empty"

    return content, "completed", None


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    run_id: str | None = None
    team = None
    try:
        team = create_coordinator_agent(user_id=req.user_id, session_id=req.session_id)
        ensure_session_row(req.session_id, req.user_id, team.id, team.name)

        raw_content, reasoning, run_id, timed_out, error_info = _stream_team_run(team, req.message, req.session_id)
        response_text, status, error_type = _build_response(raw_content, reasoning, timed_out, error_info)

        _save_run(req.session_id, req.user_id, req.message, response_text, reasoning, run_id, team, status, error_type)

        if status not in ("cancelled", "error", "timeout"):
            try:
                team.set_session_name(session_id=req.session_id, autogenerate=True)
            except Exception:
                pass

        if status == "cancelled":
            return ChatResponse(response=response_text)
        return ChatResponse(response=response_text, reasoning=reasoning)

    except InputCheckError as exc:
        label = getattr(exc, "error_id", None) or getattr(exc, "error_type", None)
        response_text = f"Richiesta bloccata.\nGuardrail: rilevato {label}" if label else "Richiesta bloccata."
        _save_run(req.session_id, req.user_id, req.message, response_text, None, run_id,
                  team or type("T", (), {"id": DEFAULT_TEAM_ID, "name": DEFAULT_TEAM_NAME})(),
                  "blocked", label or "guardrail")
        return ChatResponse(response=response_text)

    except ValueError as exc:
        response_text = error_to_user_message(str(exc))
        _save_run(req.session_id, req.user_id, req.message, response_text, None, run_id,
                  type("T", (), {"id": DEFAULT_TEAM_ID, "name": DEFAULT_TEAM_NAME})(),
                  "error", "validation")
        raise HTTPException(status_code=400, detail=str(exc))

    except Exception as exc:
        response_text = error_to_user_message(str(exc))
        _save_run(req.session_id, req.user_id, req.message, response_text, None, run_id,
                  type("T", (), {"id": DEFAULT_TEAM_ID, "name": DEFAULT_TEAM_NAME})(),
                  "error", "exception")
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/cancel", response_model=CancelRunResponse)
def cancel_run(req: CancelRunRequest):
    try:
        team = create_coordinator_agent(user_id=req.user_id, session_id=req.session_id)

        with RUNS_LOCK:
            info = ACTIVE_RUNS.get(req.session_id)
            run_id = info.get("run_id") if info else None
            user_message = info.get("user_message", "") if info else ""

        if not run_id:
            return CancelRunResponse(success=False, message="Nessuna run attiva da annullare.")

        if team.cancel_run(run_id):
            _save_run(req.session_id, req.user_id, user_message,
                      "Operazione annullata. Se vuoi, puoi riprovare.",
                      None, run_id, team, "cancelled", "cancelled")
            return CancelRunResponse(success=True, message="Run annullata.")

        return CancelRunResponse(success=False, message="Impossibile annullare la run.")

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
