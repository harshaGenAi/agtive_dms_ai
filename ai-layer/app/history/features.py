"""The four small features that sit on the history database, held together so main.py wires one object."""
from __future__ import annotations

from typing import Any

from .feedback import FeedbackRepo
from .preferences import PreferencesRepo
from .reports import ReportsRepo
from .usage import UsageRepo


class Features:
    def __init__(self, engine: Any) -> None:
        self.feedback = FeedbackRepo(engine)
        self.reports = ReportsRepo(engine)
        self.preferences = PreferencesRepo(engine)
        self.usage = UsageRepo(engine)

    @classmethod
    def from_history(cls, history: Any) -> "Features | None":
        """None when history is off (no DATABASE_URL): the routes then answer 503."""
        return cls(history.engine) if getattr(history, "enabled", False) else None
