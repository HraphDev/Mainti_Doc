"""Client MCP minimal (JSON-RPC 2.0 sur HTTP).

- call_tool : outils en lecture seule, seule fonction utilisée par le graphe.
- request_approval / create_approved_ticket : réservés au bot, appelés après un clic humain.
"""
from __future__ import annotations

import os

import httpx

MCP_URL = os.environ.get("MCP_URL", "http://localhost:8001/mcp")
APPROVALS_URL = MCP_URL.rsplit("/", 1)[0] + "/approvals"
TIMEOUT_S = float(os.environ.get("MCP_TIMEOUT_S", "5"))
READ_TOOLS = {"get_equipment_history", "get_open_tickets"}  # create_ticket n'y figure volontairement pas


class McpError(Exception):
    """Erreur MCP. Le message ne contient jamais de texte venant du serveur (donnée non fiable)."""


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _rpc(name: str, arguments: dict, token: str) -> dict:
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": name, "arguments": arguments}}
    try:
        r = httpx.post(MCP_URL, json=payload, headers=_headers(token), timeout=TIMEOUT_S)
        r.raise_for_status()
        body = r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise McpError(type(e).__name__) from e
    result = body.get("result")
    if "error" in body or not result or result.get("isError"):
        raise McpError("tool_error")
    return result.get("structuredContent") or {}


def call_tool(name: str, arguments: dict, token: str) -> dict:
    if name not in READ_TOOLS:
        raise McpError("tool_not_allowed")
    return _rpc(name, arguments, token)


def request_approval(equipment_id: str, title: str, description: str, token: str) -> str:
    """Jeton d'approbation lié à l'utilisateur et au contenu exact. Appelé par le bot après un clic."""
    try:
        r = httpx.post(APPROVALS_URL, headers=_headers(token), timeout=TIMEOUT_S,
                       json={"equipment_id": equipment_id, "title": title, "description": description})
        r.raise_for_status()
        return r.json()["approval_token"]
    except (httpx.HTTPError, ValueError, KeyError) as e:
        raise McpError(type(e).__name__) from e


def create_approved_ticket(equipment_id: str, title: str, description: str,
                           approval_token: str, token: str) -> dict:
    return _rpc("create_ticket", {"equipment_id": equipment_id, "title": title,
                                  "description": description, "approval_token": approval_token}, token)