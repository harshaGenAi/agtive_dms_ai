"""Registers the extra tables on the shared `metadata` (app/history/models.py), so create_history creates them with the rest.
One module per feature, each owned by one feature."""
from . import models_alerts, models_feedback, models_preferences, models_reports, models_usage  # noqa: F401
