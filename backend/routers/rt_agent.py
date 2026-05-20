"""
Router FastAPI per la chat con il Coordinator Agent.

Logica di persistenza per status:
- ok        -> persistita da Agno (lo fa lui durante il run)
- blocked   -> persistita da Agno (lo fa lui anche sui run bloccati dai guardrail).
               Il content sul DB è il messaggio raw del guardrail; in lettura
               viene umanizzato da get_chat_history.
- error / timeout / cancelled / empty -> NON persistite, effimere lato client
"""

from __future__ import annotations

import threading
import time

from fastapi import APIRouter, HTTPException

from agents.coordinator_agent import create_coordinator_agent
from helpers.session_summary_manager import CustomSessionSummaryManager
from models.conversation_model import (
    CancelRunRequest,
    CancelRunResponse,
    ChatRequest,
    ChatResponse,
)
from services.humanizer import classify_run_content, GENERIC_ERROR

from agno.run.agent import RunEvent
from agno.run.base import RunStatus
from agno.run.team import TeamRunEvent

router = APIRouter(prefix="/agent")

# ---------------------------------------------------------------------------
# Stato delle run attive (per supporto cancel)
# ---------------------------------------------------------------------------
RUNS_LOCK = threading.Lock()
ACTIVE_RUNS: dict[str, dict] = {}
RUN_TIMEOUT_SECONDS = 120
SESSION_SUMMARY_MANAGER = CustomSessionSummaryManager(every_n_runs=6)


# ---------------------------------------------------------------------------
# Rotte
# ---------------------------------------------------------------------------

@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    # 1. Setup del team
    try:
        team = create_coordinator_agent(user_id=req.user_id, session_id=req.session_id)
    except Exception as exc:
        human, _ = classify_run_content(str(exc))
        return ChatResponse(response=human, status="error")

    # 2. Run streaming
    content_pieces: list[str] = []
    reasoning: str | None = None
    run_id: str | None = None
    timed_out = False
    cancelled = False
    error_text: str | None = None
    started_at = time.monotonic()

    run_error_event = getattr(TeamRunEvent, "run_error", None)

    try:
        for chunk in team.run(req.message, stream=True, stream_events=True):

            # registro la run attiva per consentire il cancel
            chunk_run_id = getattr(chunk, "run_id", None)
            if run_id is None and chunk_run_id:
                run_id = chunk_run_id
                with RUNS_LOCK:
                    ACTIVE_RUNS[req.session_id] = {"run_id": run_id}

            event = getattr(chunk, "event", None)

            if event == TeamRunEvent.run_content:
                content_pieces.append(getattr(chunk, "content", "") or "")

            elif event in (TeamRunEvent.run_cancelled, RunEvent.run_cancelled):
                cancelled = True
                break

            elif run_error_event is not None and event == run_error_event:
                # In stream mode Agno trasforma il blocco guardrail in TeamRunError:
                # il content può essere il messaggio raw del guardrail o un errore tecnico.
                error_text = str(
                    getattr(chunk, "content", "")
                    or getattr(chunk, "error", "")
                    or ""
                )
                break

            chunk_reasoning = getattr(chunk, "reasoning_content", None)
            if chunk_reasoning:
                reasoning = chunk_reasoning

            if getattr(chunk, "status", None) == RunStatus.completed:
                break

            if (time.monotonic() - started_at) > RUN_TIMEOUT_SECONDS:
                timed_out = True
                break

    except Exception as exc:
        human, status = classify_run_content(str(exc))
        return ChatResponse(response=human, status=status)

    finally:
        with RUNS_LOCK:
            ACTIVE_RUNS.pop(req.session_id, None)

    # 3. Esiti non-OK
    if cancelled:
        return ChatResponse(
            response="Operazione annullata. Se vuoi, puoi riprovare.",
            status="cancelled",
        )

    if error_text:
        # qui viene classificato sia il guardrail (-> blocked) sia l'errore tecnico (-> error)
        human, status = classify_run_content(error_text)
        return ChatResponse(response=human, status=status)

    if timed_out:
        partial = "".join(content_pieces).strip()
        prefix = f"{partial}\n\n" if partial else ""
        return ChatResponse(
            response=(
                prefix
                + "La risposta sta impiegando più tempo del previsto. "
                "Riprova o restringi la richiesta."
            ),
            status="timeout",
        )

    response_text = "".join(content_pieces).strip()
    if not response_text:
        return ChatResponse(response=GENERIC_ERROR, status="empty")

    # 4. OK: summary+rename ogni 5 run in background e ritorno
    try:
        SESSION_SUMMARY_MANAGER.schedule_if_needed(team=team, session_id=req.session_id)
    except Exception:
        pass

    return ChatResponse(response=response_text, reasoning=reasoning, status="ok")


@router.post("/cancel", response_model=CancelRunResponse)
def cancel_run(req: CancelRunRequest):
    with RUNS_LOCK:
        info = ACTIVE_RUNS.get(req.session_id)
        run_id = info.get("run_id") if info else None

    if not run_id:
        return CancelRunResponse(success=False, message="Nessuna run attiva da annullare.")

    try:
        team = create_coordinator_agent(user_id=req.user_id, session_id=req.session_id)
        ok = team.cancel_run(run_id)
        return CancelRunResponse(
            success=bool(ok),
            message="Run annullata." if ok else "Impossibile annullare la run.",
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
