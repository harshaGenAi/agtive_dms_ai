"""Proactive alerts, pull model: rules over the existing read tools, evaluated when the user's app asks.

Scheduled reports and WhatsApp or e-mail delivery need a background credential for the user, which the backend does
not give us, so they are out of scope here.
"""
from .service import evaluate_alerts

__all__ = ["evaluate_alerts"]
