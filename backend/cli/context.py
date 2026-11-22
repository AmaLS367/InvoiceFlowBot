"""
Context and dependency management for CLI execution.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, Callable, Concatenate, Coroutine, Optional, ParamSpec, TypeVar

from backend.core.container import AppContainer, create_app_container
from backend.handlers import texts
from backend.storage.db import DB_PATH, init_db
from backend.storage.user_languages import UserLanguageStorage

T = TypeVar("T")
P = ParamSpec("P")


class CLIContext:
    def __init__(
        self,
        user_id: Optional[int] = None,
        lang: Optional[str] = None,
        json_output: bool = False,
        container: Optional[AppContainer] = None,
    ) -> None:
        self.user_id: int = (
            user_id if user_id is not None else int(os.environ.get("INVOICEFLOW_USER_ID", "1"))
        )
        self.lang_override: Optional[str] = lang
        self.json_output: bool = json_output
        self.container: AppContainer = container or create_app_container()
        self.user_lang_storage = UserLanguageStorage(DB_PATH)
        self._active_locale: str = texts.DEFAULT_LOCALE

    def init(self) -> None:
        """Initialize database and resolve user locale."""
        init_db()
        import logging

        logging.getLogger("alembic").setLevel(logging.WARNING)

        async def _resolve_lang() -> str:
            if self.lang_override and self.lang_override in texts.LANGUAGES:
                return self.lang_override
            saved = await self.user_lang_storage.get(self.user_id)
            if saved and saved in texts.LANGUAGES:
                return saved
            return texts.DEFAULT_LOCALE

        self._active_locale = self.run(_resolve_lang())

    @property
    def active_locale(self) -> str:
        return self._active_locale

    async def set_language(self, locale: str) -> None:
        await self.user_lang_storage.set(self.user_id, locale)
        if self.lang_override not in texts.LANGUAGES:
            self._active_locale = locale

    def execute(
        self,
        command: Callable[Concatenate[CLIContext, P], None],
        /,
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> None:
        """Run a command with the selected locale for terminal output."""
        with texts.use_locale(self._active_locale):
            command(self, *args, **kwargs)

    def run(self, coro: Coroutine[Any, Any, T]) -> T:
        """Run an async coroutine synchronously within the active locale context."""
        with texts.use_locale(self._active_locale):
            return asyncio.run(coro)
