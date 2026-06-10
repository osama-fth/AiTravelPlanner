"""
Helper per riassunto asincrono delle sessioni e denominazione.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Optional

from agno.session.summary import SessionSummaryManager
from agno.team import Team
from agno.team._session import get_session, save_session

logger = logging.getLogger(__name__)


@dataclass
class CustomSessionSummaryManager:
    every_n_runs: int = 8

    def schedule_if_needed(self, team: Team, session_id: Optional[str]) -> None:
        if not session_id or self.every_n_runs <= 0:
            return

        session = get_session(team, session_id=session_id)
        if session is None or not session.runs:
            return

        if len(session.runs) % self.every_n_runs != 0 and len(session.runs) != 2 and len(session.runs) != 3:
            return

        # Schedula il background task senza bloccare
        asyncio.get_running_loop().create_task(
            self._run_background_async(team, session)
        )

    async def _run_background_async(self, team: Team, session) -> None:
        try:
            summary_manager = SessionSummaryManager(model=team.model)
            await summary_manager.acreate_session_summary(session=session)
            save_session(team, session)
            await team.aset_session_name(session_id=session.session_id, autogenerate=True)
        except Exception as e:
            logger.debug(f"Background summary/rename failed: {e}")
