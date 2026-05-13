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


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    run_id: str | None = None
    try:
        team = create_coordinator_agent(
            user_id=req.user_id,
            session_id=req.session_id,
        )
        ensure_session_row(req.session_id, req.user_id, team.id, team.name)

        content_pieces: list[str] = []
        reasoning_content: str | None = None
        timeout_reached = False
        error_text: str | None = None
        error_type: str | None = None
        error_id: str | None = None
        started_at = time.monotonic()
        team_run_error_event = getattr(TeamRunEvent, "run_error", None)
        run_error_event = getattr(RunEvent, "run_error", None)

        for chunk in team.run(req.message, stream=True, stream_events=True):
            if run_id is None and chunk.run_id:
                run_id = chunk.run_id
                with RUNS_LOCK:
                    ACTIVE_RUNS[req.session_id] = {
                        "run_id": run_id,
                        "user_message": req.message,
                    }

            if chunk.event == TeamRunEvent.run_content:
                content_pieces.append(chunk.content or "")
            if not error_text:
                chunk_error = getattr(chunk, "error", None) or getattr(chunk, "errors", None)
                if chunk_error:
                    error_text = str(chunk_error)
                else:
                    chunk_exception = getattr(chunk, "exception", None)
                    if chunk_exception:
                        error_text = str(chunk_exception)
            if (team_run_error_event or run_error_event) and chunk.event in (
                team_run_error_event,
                run_error_event,
            ):
                if getattr(chunk, "content", None):
                    error_text = str(chunk.content)
                error_type = getattr(chunk, "error_type", None) or error_type
                error_id = getattr(chunk, "error_id", None) or error_id
            if hasattr(chunk, "reasoning_content") and chunk.reasoning_content:
                reasoning_content = chunk.reasoning_content
            elif chunk.event in (TeamRunEvent.run_cancelled, RunEvent.run_cancelled):
                with RUNS_LOCK:
                    ACTIVE_RUNS.pop(req.session_id, None)
                upsert_run_entry(
                    session_id=req.session_id,
                    user_id=req.user_id,
                    user_message=req.message,
                    assistant_message="Operazione annullata. Se vuoi, puoi riprovare.",
                    reasoning_message=None,
                    run_id=run_id,
                    status="cancelled",
                    error_type="cancelled",
                    team_id=team.id,
                    team_name=team.name,
                )
                return ChatResponse(response="Operazione annullata. Se vuoi, puoi riprovare.")
            elif hasattr(chunk, "status") and chunk.status == RunStatus.completed:
                break

            if not timeout_reached and (time.monotonic() - started_at) > RUN_TIMEOUT_SECONDS:
                timeout_reached = True
                break

        if not timeout_reached:
            with RUNS_LOCK:
                ACTIVE_RUNS.pop(req.session_id, None)

        response_text = "".join(content_pieces).strip()
        if error_text and not timeout_reached:
            if error_id or error_type:
                guardrail_label = error_id or error_type
                response_text = f"Richiesta bloccata.\nGuardrail: rilevato {guardrail_label}"
            else:
                response_text = error_to_user_message(error_text)
            upsert_run_entry(
                session_id=req.session_id,
                user_id=req.user_id,
                user_message=req.message,
                assistant_message=response_text,
                reasoning_message=reasoning_content,
                run_id=run_id,
                status="error",
                error_type=error_id or error_type or "error",
                team_id=team.id,
                team_name=team.name,
            )
        elif timeout_reached:
            response_text = normalize_error_message(response_text)
            if response_text:
                response_text = (
                    f"{response_text}\n\n"
                    "Nota: la risposta sta impiegando piu tempo del previsto. "
                    "Vuoi che riprovi o restringiamo la richiesta?"
                )
            else:
                response_text = (
                    "La risposta sta impiegando piu tempo del previsto. "
                    "Vuoi che riprovi o restringiamo la richiesta?"
                )
            upsert_run_entry(
                session_id=req.session_id,
                user_id=req.user_id,
                user_message=req.message,
                assistant_message=response_text,
                reasoning_message=reasoning_content,
                run_id=run_id,
                status="timeout",
                error_type="timeout",
                team_id=team.id,
                team_name=team.name,
            )
        elif not response_text:
            response_text = "Nessuna risposta disponibile. Riprova tra poco."
            upsert_run_entry(
                session_id=req.session_id,
                user_id=req.user_id,
                user_message=req.message,
                assistant_message=response_text,
                reasoning_message=reasoning_content,
                run_id=run_id,
                status="error",
                error_type="empty",
                team_id=team.id,
                team_name=team.name,
            )
        else:
            response_text = normalize_error_message(response_text)
            upsert_run_entry(
                session_id=req.session_id,
                user_id=req.user_id,
                user_message=req.message,
                assistant_message=response_text,
                reasoning_message=reasoning_content,
                run_id=run_id,
                status="completed",
                team_id=team.id,
                team_name=team.name,
            )

        return ChatResponse(response=response_text, reasoning=reasoning_content)
    except ValueError as exc:
        response_text = error_to_user_message(str(exc))
        upsert_run_entry(
            session_id=req.session_id,
            user_id=req.user_id,
            user_message=req.message,
            assistant_message=response_text,
            reasoning_message=None,
            run_id=run_id,
            status="error",
            error_type="validation",
            team_id=DEFAULT_TEAM_ID,
            team_name=DEFAULT_TEAM_NAME,
        )
        raise HTTPException(status_code=400, detail=str(exc))
    except InputCheckError as exc:
        guardrail_id = getattr(exc, "error_id", None)
        guardrail_type = getattr(exc, "error_type", None)
        guardrail_label = guardrail_id or guardrail_type
        response_text = "Richiesta bloccata."
        if guardrail_label:
            response_text = f"{response_text}\nGuardrail: rilevato {guardrail_label}"
        upsert_run_entry(
            session_id=req.session_id,
            user_id=req.user_id,
            user_message=req.message,
            assistant_message=response_text,
            reasoning_message=None,
            run_id=run_id,
            status="blocked",
            error_type=guardrail_id or guardrail_type or "guardrail",
            team_id=DEFAULT_TEAM_ID,
            team_name=DEFAULT_TEAM_NAME,
        )
        return ChatResponse(response=response_text, reasoning=None)
    except Exception as exc:
        response_text = error_to_user_message(str(exc))
        upsert_run_entry(
            session_id=req.session_id,
            user_id=req.user_id,
            user_message=req.message,
            assistant_message=response_text,
            reasoning_message=None,
            run_id=run_id,
            status="error",
            error_type="exception",
            team_id=DEFAULT_TEAM_ID,
            team_name=DEFAULT_TEAM_NAME,
        )
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/cancel", response_model=CancelRunResponse)
def cancel_run(req: CancelRunRequest):
    try:
        team = create_coordinator_agent(
            user_id=req.user_id,
            session_id=req.session_id,
        )
        with RUNS_LOCK:
            info = ACTIVE_RUNS.get(req.session_id)
            run_id = info.get("run_id") if info else None
            user_message = info.get("user_message") if info else ""

        if not run_id:
            return CancelRunResponse(success=False, message="Nessuna run attiva da annullare.")

        success = team.cancel_run(run_id)
        if success:
            upsert_run_entry(
                session_id=req.session_id,
                user_id=req.user_id,
                user_message=user_message,
                assistant_message="Operazione annullata. Se vuoi, puoi riprovare.",
                reasoning_message=None,
                run_id=run_id,
                status="cancelled",
                error_type="cancelled",
                team_id=team.id,
                team_name=team.name,
            )
            return CancelRunResponse(success=True, message="Run annullata.")

        return CancelRunResponse(success=False, message="Impossibile annullare la run.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
