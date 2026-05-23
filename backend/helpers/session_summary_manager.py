"""
Helper for async session summaries and session naming.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import threading
from typing import Optional

from agno.session.summary import SessionSummaryManager
from agno.team import Team
from agno.team._session import get_session, save_session


@dataclass
class CustomSessionSummaryManager:
    every_n_runs: int = 5

    def schedule_if_needed(self, team: Team, session_id: Optional[str]) -> None:
        if not session_id or self.every_n_runs <= 0:
            return

        session = get_session(team, session_id=session_id)
        if session is None or not session.runs:
            return

        if len(session.runs) % self.every_n_runs != 0 and (len(session.runs) != 1 or len(session.runs) != 2) :
            return

        thread = threading.Thread(
            target=self._run_background,
            args=(team, session_id),
            daemon=True,
        )
        thread.start()

    def _run_background(self, team: Team, session_id: str) -> None:
        try:
            session = get_session(team, session_id=session_id)
            if session is None:
                return

            summary_manager = SessionSummaryManager(model=team.model)
            summary = asyncio.run(summary_manager.acreate_session_summary(session=session))
            if summary is not None:
                save_session(team, session)

            team.set_session_name(session_id=session_id, autogenerate=True)
        except Exception:
            return
