"""A small JSON-RPC client for the Zambo MCP endpoint.

Speaks plain HTTP JSON-RPC to https://zambo.dev/mcp using ``requests``
with ``Accept: application/json`` only, so responses come back as JSON
documents instead of event streams.

The caller's trial or pass key is injected into every ``tools/call`` as
the ``zambo_key`` argument. It comes from the constructor argument or
the ``ZAMBO_KEY`` environment variable and is never printed or logged.

A refused call (no key, expired trial, exhausted pass) is not raised:
:meth:`ZamboClient.call_tool` returns the server's refusal text plus the
trial claim path as an ordinary result string, so an agent can act on it
instead of crashing.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import requests

ZAMBO_MCP_URL = "https://zambo.dev/mcp"
CLAIM_URL = "https://zambo.dev/pricing/#free-trial"
CLAIM_LINE = (
    "Start the free 72-hour trial (no card, one email confirmation): "
    + CLAIM_URL
    + " - after the trial, a Day Pass is $0.99 for 24 hours or the "
    "Zambo Pass is $29 for 30 days. One payment, no auto-renewal."
)


class ZamboClient:
    """Direct JSON-RPC client for the Zambo MCP server."""

    def __init__(
        self,
        key: Optional[str] = None,
        url: str = ZAMBO_MCP_URL,
        timeout: float = 90.0,
    ) -> None:
        self._key = key if key is not None else os.environ.get("ZAMBO_KEY")
        self._url = url
        self._timeout = timeout
        self._session = requests.Session()
        self._next_id = 0
        self._ready = False

    # -- transport -----------------------------------------------------

    def _rpc(self, method: str, params: Optional[dict] = None,
             notification: bool = False) -> Optional[dict]:
        self._next_id += 1
        payload: Dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if not notification:
            payload["id"] = self._next_id
        if params is not None:
            payload["params"] = params
        resp = self._session.post(
            self._url,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self._timeout,
        )
        resp.raise_for_status()
        if notification or resp.status_code == 202 or not resp.content:
            return None
        return resp.json()

    def _ensure_ready(self) -> None:
        if self._ready:
            return
        self._rpc("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "zambo-llamaindex", "version": "0.1.0"},
        })
        self._rpc("notifications/initialized", notification=True)
        self._ready = True

    # -- MCP surface ---------------------------------------------------

    def list_tools(self) -> List[dict]:
        """Return the live tool specs (name, description, inputSchema)."""
        self._ensure_ready()
        data = self._rpc("tools/list", {}) or {}
        return data.get("result", {}).get("tools", [])

    def call_tool(self, name: str, arguments: Optional[dict] = None) -> str:
        """Call one Zambo tool and return its text result.

        Refusals come back as text (server refusal plus the trial claim
        path), never as an exception.
        """
        self._ensure_ready()
        args: Dict[str, Any] = {
            k: v for k, v in dict(arguments or {}).items() if v is not None
        }
        args.pop("zambo_key", None)
        if self._key:
            args["zambo_key"] = self._key
        try:
            data = self._rpc("tools/call", {"name": name, "arguments": args})
        except requests.RequestException as exc:
            return f"Zambo call to {name} failed in transport: {exc}"
        if not data:
            return f"Zambo call to {name} returned no response."
        if "error" in data:
            err = data["error"] or {}
            detail = err.get("message", "unknown error")
            return f"Zambo refused the {name} call: {detail}\n\n{CLAIM_LINE}"
        result = data.get("result", {}) or {}
        text = "\n".join(
            chunk.get("text", "")
            for chunk in result.get("content", [])
            if chunk.get("type") == "text"
        ).strip()
        if result.get("isError"):
            return f"{text}\n\n{CLAIM_LINE}" if text else (
                f"Zambo refused the {name} call.\n\n{CLAIM_LINE}"
            )
        return text
