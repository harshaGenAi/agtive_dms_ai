"""Talking to the real chat service and the real backend. The token never leaves this process: it is not written to
the report, the results file or the log."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ACCOUNTS = ROOT / "test_accounts.working.json"


@dataclass
class ChatResult:
    http_status: int
    answer: str = ""
    sources: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: int = 0
    followups: list[str] = field(default_factory=list)
    seconds: float = 0.0
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.http_status == 200 and bool(self.answer.strip())


class Chat:
    """The chat service (`POST /chat`) with one signed-in user."""

    def __init__(self, chat_url: str, token: str, http: httpx.AsyncClient, timeout: float = 240.0):
        self.chat_url, self.token, self.http, self.timeout = chat_url.rstrip("/"), token, http, timeout

    async def ask(self, message: str) -> ChatResult:
        """One question in a fresh session, so no question sees another's history."""
        started = time.perf_counter()
        try:
            r = await self.http.post(f"{self.chat_url}/chat", json={"message": message},
                                     headers={"Authorization": f"Bearer {self.token}"}, timeout=self.timeout)
        except httpx.HTTPError as e:
            return ChatResult(0, error=f"{type(e).__name__}: could not reach {self.chat_url}", seconds=time.perf_counter() - started)
        seconds = round(time.perf_counter() - started, 1)
        try:
            body = r.json()
        except ValueError:
            return ChatResult(r.status_code, error=r.text[:200], seconds=seconds)
        if r.status_code != 200:
            return ChatResult(r.status_code, error=str(body.get("detail") or body)[:300], seconds=seconds)
        return ChatResult(200, answer=body.get("answer") or "", sources=body.get("sources") or [],
                          tool_calls=int(body.get("tool_calls") or 0), followups=body.get("followups") or [], seconds=seconds)


def load_account(label: str, path: Path | None = None) -> dict[str, str]:
    """An account from the test accounts file, matched on its label (part of it is enough)."""
    accounts = json.loads((path or DEFAULT_ACCOUNTS).read_text(encoding="utf-8"))
    matches = [a for a in accounts if label.lower() in a["label"].lower()]
    if not matches:
        raise SystemExit(f"No account matching '{label}'. Labels: {[a['label'] for a in accounts]}")
    return matches[0]


async def login(chat_url: str, account: dict[str, str], http: httpx.AsyncClient) -> str:
    """Sign in through the chat service's own /auth/login, which forwards to the backend."""
    r = await http.post(f"{chat_url.rstrip('/')}/auth/login", json={"email": account["email"], "password": account["password"]},
                        timeout=60)
    if r.status_code != 200:
        raise SystemExit(f"Sign-in failed ({r.status_code}): {r.text[:200]}")
    token = r.json().get("access_token")
    if not token:
        raise SystemExit("Sign-in returned no token.")
    return token


class Backend:
    """Reads the backend's own order data, the same routes the tools call, for the truth. GET only."""

    def __init__(self, base_url: str, token: str, http: httpx.AsyncClient, max_pages: int = 50):
        self.base, self.token, self.http, self.max_pages = base_url.rstrip("/"), token, http, max_pages

    async def get(self, path: str, **params: Any) -> dict[str, Any]:
        r = await self.http.get(f"{self.base}{path}", params={k: v for k, v in params.items() if v is not None},
                                headers={"Authorization": f"Bearer {self.token}"}, timeout=60)
        r.raise_for_status()
        return r.json()

    async def all_orders(self, **params: Any) -> list[dict[str, Any]]:
        """Every order, page by page (100 a page), as the backend returns them."""
        rows: list[dict[str, Any]] = []
        for page in range(self.max_pages):
            body = await self.get("/orders/list-orders", skip=page * 100, limit=100, **params)
            rows += body.get("data") or []
            if len(rows) >= int(body.get("total") or 0) or not body.get("data"):
                break
        return rows

    async def summary(self) -> dict[str, Any]:
        """The backend's own order-summary counts, the source the summary tool reads."""
        return (await self.get("/orders/order-summary")).get("data") or {}

    async def tracking(self, order_id: str) -> dict[str, Any]:
        return (await self.get(f"/orders/tracking/{order_id}")).get("data") or {}

    async def audit_logs(self, **params: Any) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for page in range(self.max_pages):
            body = await self.get("/orders/audit-logs", skip=page * 100, limit=100, **params)
            rows += body.get("data") or []
            if len(rows) >= int(body.get("total") or 0) or not body.get("data"):
                break
        return rows
