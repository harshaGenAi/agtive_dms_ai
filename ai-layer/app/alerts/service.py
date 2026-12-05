"""Evaluate the alert rules for one user, with the user's own token and the same tool locks the chat uses.

Pull model: nothing runs in the background. A push (WhatsApp, e-mail, scheduled reports) would need a long-lived
credential for the user, which the backend does not give us, so alerts are worked out when the user's app asks.

A rule runs only when its tool is offered to this user (tools_for: portal, menu and role locks). A rule that fails or
times out is skipped and logged; nothing here raises.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from tools import tools_for

from .rules import RULES_BY_ID, SEVERITY_RANK, Rule, rules_for

logger = logging.getLogger(__name__)

MAX_CONCURRENT = 4      # rules in flight at once; some tools read twenty pages of the backend
RULE_TIMEOUT_SECONDS = 25
MAX_ALERTS = 20
_CONTACT_KEYS = {"mobile", "phone", "email", "contact", "address", "name"}  # defence in depth: figures are numbers


def applicable_rules(ctx: Any) -> list[Rule]:
    """The rules whose tool this user may use."""
    offered = {t.name for t in tools_for(ctx.org_type, ctx.allowed_modules, ctx.role)}
    return [r for r in rules_for(ctx.org_type) if r.tool in offered]


def rule_applies(ctx: Any, rule_id: str) -> bool:
    rule = RULES_BY_ID.get(rule_id)
    return rule is not None and rule in applicable_rules(ctx)


def _clean(alert: dict[str, Any]) -> dict[str, Any]:
    alert["figures"] = {k: v for k, v in alert["figures"].items() if k not in _CONTACT_KEYS}
    return alert


async def _run(rule: Rule, tool: Any, config: dict[str, Any], gate: Any, sem: asyncio.Semaphore) -> dict[str, Any] | None:
    call = {"name": rule.tool, "args": dict(rule.args), "id": f"alert-{rule.id}", "type": "tool_call"}
    async with sem:
        try:
            async def invoke():
                return await tool.ainvoke(call, config)
            if gate is not None:
                async with gate:
                    msg = await asyncio.wait_for(invoke(), RULE_TIMEOUT_SECONDS)
            else:
                msg = await asyncio.wait_for(invoke(), RULE_TIMEOUT_SECONDS)
            parsed = json.loads(msg.content if isinstance(msg.content, str) else "{}")
            alert = rule.evaluate(parsed) if isinstance(parsed, dict) else None
            return _clean(alert) if alert else None
        except Exception:  # one broken rule must not take the list down
            logger.warning("alert_rule_failed", extra={"rule_id": rule.id}, exc_info=True)
            return _FAILED


_FAILED: dict[str, Any] = {"_failed": True}


async def evaluate_alerts(ctx: Any, http: Any, cache: Any = None, gate: Any = None, state: Any = None,
                          with_stats: bool = False) -> Any:
    """The alerts that apply to this user now, strongest first.

    `gate` is an optional async context manager (for example an asyncio.Semaphore shared with the chat) held while a
    tool runs. `state` is an AlertState: rules the user snoozed or dismissed are left out and not even evaluated.
    With `with_stats` the result is (alerts, {"checked", "failed"}).
    """
    rules = applicable_rules(ctx)
    hidden = await state.hidden(ctx.user_id) if state is not None else set()
    rules = [r for r in rules if r.id not in hidden]
    by_name = {t.name: t for t in tools_for(ctx.org_type, ctx.allowed_modules, ctx.role)}
    config = {"configurable": {"user_ctx": ctx, "http": http, "cache": cache}}
    sem = asyncio.Semaphore(MAX_CONCURRENT)
    results = await asyncio.gather(*(_run(r, by_name[r.tool], config, gate, sem) for r in rules))
    failed = sum(1 for x in results if x is _FAILED)
    alerts = [a for a in results if a and a is not _FAILED]
    alerts.sort(key=lambda a: (SEVERITY_RANK.get(a["severity"], 9), -a["count"], a["rule_id"]))
    alerts = alerts[:MAX_ALERTS]
    return (alerts, {"checked": len(rules), "failed": failed}) if with_stats else alerts
