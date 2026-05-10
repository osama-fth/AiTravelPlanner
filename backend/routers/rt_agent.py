import threading
import time

from fastapi import APIRouter, HTTPException

from agents.coordinator_agent import create_coordinator_agent
from models.conversation_model import ChatRequest, ChatResponse, CancelRunRequest, CancelRunResponse

from agno.exceptions import InputCheckError
from agno.run.agent import RunEvent
from agno.run.base import RunStatus
from agno.run.team import TeamRunEvent

router = APIRouter(prefix="/agent")

RUNS_LOCK = threading.Lock()
ACTIVE_RUNS: dict[str, str] = {}

RUN_TIMEOUT_SECONDS = 120

@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    try:
        team = create_coordinator_agent(
            user_id=req.user_id,
            session_id=req.session_id,
        )
        content_pieces: list[str] = []
        reasoning_content: str | None = None
        run_id: str | None = None
        timeout_reached = False
        started_at = time.monotonic()

        for chunk in team.run(req.message, stream=True, stream_events=True):
            if run_id is None and chunk.run_id:
                run_id = chunk.run_id
                with RUNS_LOCK:
                    ACTIVE_RUNS[req.session_id] = run_id

            if chunk.event == TeamRunEvent.run_content:
                content_pieces.append(chunk.content or "")
            if hasattr(chunk, "reasoning_content") and chunk.reasoning_content:
                reasoning_content = chunk.reasoning_content
            elif chunk.event in (TeamRunEvent.run_cancelled, RunEvent.run_cancelled):
                with RUNS_LOCK:
                    ACTIVE_RUNS.pop(req.session_id, None)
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
        if timeout_reached:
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
        elif not response_text:
            response_text = "Nessuna risposta disponibile. Riprova tra poco."
        return ChatResponse(
            response=response_text,
            reasoning=reasoning_content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except InputCheckError as exc:
        return ChatResponse(response=exc.message, reasoning=None)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/cancel", response_model=CancelRunResponse)
def cancel_run(req: CancelRunRequest):
    try:
        team = create_coordinator_agent(
            user_id=req.user_id,
            session_id=req.session_id,
        )
        with RUNS_LOCK:
            run_id = ACTIVE_RUNS.get(req.session_id)

        if not run_id:
            return CancelRunResponse(success=False, message="Nessuna run attiva da annullare.")

        success = team.cancel_run(run_id)
        if success:
            return CancelRunResponse(success=True, message="Run annullata.")

        return CancelRunResponse(success=False, message="Impossibile annullare la run.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
