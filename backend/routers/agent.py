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

import json
import time
import asyncio

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ai.agents.coordinator_agent import create_coordinator_agent
from chat.session_summary_manager import CustomSessionSummaryManager
from chat.models import (
    CancelRunRequest,
    CancelRunResponse,
    ChatRequest,
)
from chat.humanizer import classify_run_content, GENERIC_ERROR

from agno.run.agent import RunEvent
from agno.run.base import RunStatus
from agno.run.team import TeamRunEvent

router = APIRouter(prefix="/agent")

RUNS_LOCK = asyncio.Lock()
ACTIVE_RUNS: dict[str, dict] = {}
RUN_TIMEOUT_SECONDS = 120

def _sse_event(type_: str, value: str = "") -> str:
    """Helper for generating SSE events."""
    return f"data: {json.dumps({'type': type_, 'value': value})}\n\n"

# ---------------------------------------------------------------------------
# Rotte
# ---------------------------------------------------------------------------
@router.post("/chat")
async def chat(req: ChatRequest, request: Request):
    # 1. Setup del team
    try:
        team = create_coordinator_agent(user_id=req.user_id, session_id=req.session_id)
    except Exception as exc:
        human, _ = classify_run_content(str(exc))
        async def error_stream():
            yield _sse_event("content", human)
            yield _sse_event("status", "error")
        return StreamingResponse(error_stream(), media_type="text/event-stream")

    async def event_generator():
        content_pieces: list[str] = []
        reasoning: str | None = None
        run_id: str | None = None
        timed_out = False
        cancelled = False
        error_text: str | None = None
        started_at = time.monotonic()

        run_error_event = getattr(TeamRunEvent, "run_error", None)

        try:
            async for chunk in team.arun(req.message, stream=True, stream_events=True):
                if await request.is_disconnected():
                    cancelled = True
                    break

                chunk_run_id = getattr(chunk, "run_id", None)
                if run_id is None and chunk_run_id:
                    run_id = chunk_run_id
                    async with RUNS_LOCK:
                        ACTIVE_RUNS[req.session_id] = {"run_id": run_id}

                event = getattr(chunk, "event", None)

                if event == TeamRunEvent.run_content:
                    val = getattr(chunk, "content", "") or ""
                    if val:
                        content_pieces.append(val)
                        yield _sse_event("content", val)

                elif event in (TeamRunEvent.run_cancelled, RunEvent.run_cancelled):
                    cancelled = True
                    break

                elif run_error_event is not None and event == run_error_event:
                    error_text = str(
                        getattr(chunk, "content", "")
                        or getattr(chunk, "error", "")
                        or ""
                    )
                    break

                chunk_reasoning = getattr(chunk, "reasoning_content", None)
                if chunk_reasoning:
                    reasoning = chunk_reasoning
                    yield _sse_event("reasoning", chunk_reasoning)

                if getattr(chunk, "status", None) == RunStatus.completed:
                    break

                if (time.monotonic() - started_at) > RUN_TIMEOUT_SECONDS:
                    timed_out = True
                    break

        except asyncio.CancelledError:
            cancelled = True
        except Exception as exc:
            human, status = classify_run_content(str(exc))
            yield _sse_event("content", f"\n\n{human}")
            yield _sse_event("status", status)
            return

        finally:
            async with RUNS_LOCK:
                ACTIVE_RUNS.pop(req.session_id, None)

        # 3. Esiti non-OK
        if cancelled:
            yield _sse_event("content", "\n\nOperazione annullata. Se vuoi, puoi riprovare.")
            yield _sse_event("status", "cancelled")
            return

        if error_text:
            human, status = classify_run_content(error_text)
            yield _sse_event("content", f"\n\n{human}")
            yield _sse_event("status", status)
            return

        if timed_out:
            yield _sse_event("content", "\n\nLa risposta sta impiegando più tempo del previsto. Riprova o restringi la richiesta.")
            yield _sse_event("status", "timeout")
            return

        response_text = "".join(content_pieces).strip()
        if not response_text:
            yield _sse_event("content", GENERIC_ERROR)
            yield _sse_event("status", "empty")
            return

        # 4. OK: summary+rename ogni tot run in background e ritorno
        try:
            CustomSessionSummaryManager().schedule_if_needed(team=team, session_id=req.session_id)
        except Exception:
            pass

        yield _sse_event("status", "ok")

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/cancel", response_model=CancelRunResponse)
async def cancel_run(req: CancelRunRequest):
    async with RUNS_LOCK:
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
