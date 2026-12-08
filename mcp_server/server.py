# mcp_server/server.py
"""
Serveur MCP simulé (FastAPI) pour MaintiDoc, en JSON-RPC 2.0 (initialize, tools/list, tools/call).
Outils : get_equipment_history, get_open_tickets, create_ticket (approval_token obligatoire).

Lancer : uv run uvicorn mcp_server.server:app --port 8001
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
import uuid
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field, ValidationError, field_validator

load_dotenv()

# --------------------------------------------------------------------------
# Configuration (secrets injectés à l'exécution, jamais dans Git)
# --------------------------------------------------------------------------
APPROVAL_SECRET = os.environ.get("APPROVAL_SECRET") or secrets.token_hex(32)
APPROVAL_SECRET = APPROVAL_SECRET.encode()
APPROVAL_TTL_S = int(os.environ.get("APPROVAL_TTL_S", "300"))
PROTOCOL_VERSION = "2025-03-26"

# Journalisation : métadonnées uniquement, jamais le contenu brut
log = logging.getLogger("maintidoc.mcp")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# --------------------------------------------------------------------------
# Données fictives (manuel SAN-MAN-001, section 6)
# --------------------------------------------------------------------------
EQUIPMENTS = {"SAN-LAB-2000": {"groups": {"stockage", "maintenance"}}}

TICKETS: dict[str, dict[str, Any]] = {
    "INC-104": dict(equipment_id="SAN-LAB-2000", date="2026-09-18", asset="Fabric A",
                    title="Perte temporaire de chemin HBA1", status="closed",
                    description="Perte temporaire de chemin HBA1 ; surveillance."),
    "INC-117": dict(equipment_id="SAN-LAB-2000", date="2026-10-02", asset="Disque B03",
                    title="Pré-alerte disque B03", status="open",
                    description="Pré-alerte ; examen du groupe de protection."),
    "INC-125": dict(equipment_id="SAN-LAB-2000", date="2026-10-20", asset="Volume VOL-DB",
                    title="Capacité VOL-DB à 88 %", status="open",
                    description="Capacité à 88 % ; analyse de tendance."),
    "INC-130": dict(equipment_id="SAN-LAB-2000", date="2026-10-25", asset="Contrôleur B",
                    title="Événement non reproductible", status="open",
                    description="Événement non reproductible ; suivi."),
}
_lock = threading.Lock()
_used_approvals: dict[str, str] = {}   # jti -> ticket_id (anti-rejeu + idempotence)
_next_id = 131

# Utilisateurs / permissions (simulation d'un IdP) : token Bearer -> identité
USERS = {
    "tok-tech-alice": {"id": "alice", "groups": {"maintenance", "stockage"},
                       "perms": {"history:read", "tickets:read", "tickets:create"}},
    "tok-lecteur-bob": {"id": "bob", "groups": {"maintenance"},
                        "perms": {"history:read", "tickets:read"}},
}


class ToolError(Exception):
    pass


# --------------------------------------------------------------------------
# Authentification / autorisation (vérifiées à CHAQUE appel d'outil)
# --------------------------------------------------------------------------
def current_user(authorization: str = Header(default="")) -> dict[str, Any]:
    token = authorization.removeprefix("Bearer ").strip()
    user = USERS.get(token)
    if not user:
        raise HTTPException(401, "Authentification requise")
    return user


def authorize(user: dict, perm: str, equipment_id: str) -> None:
    eq = EQUIPMENTS.get(equipment_id)
    if eq is None:
        raise ToolError("Équipement inconnu")
    if perm not in user["perms"] or not (user["groups"] & eq["groups"]):
        log.warning("access_denied user=%s perm=%s equipment=%s", user["id"], perm, equipment_id)
        raise ToolError("Accès refusé")


# --------------------------------------------------------------------------
# approval_token : HMAC lié à (utilisateur, contenu exact), expirant, usage unique
# --------------------------------------------------------------------------
def content_hash(equipment_id: str, title: str, description: str) -> str:
    blob = json.dumps([equipment_id, title, description], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue_approval_token(user_id: str, chash: str) -> str:
    payload = {"sub": user_id, "ch": chash, "exp": int(time.time()) + APPROVAL_TTL_S,
               "jti": uuid.uuid4().hex}
    body = _b64(json.dumps(payload).encode())
    sig = _b64(hmac.new(APPROVAL_SECRET, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_approval_token(token: str, user_id: str, chash: str) -> dict[str, Any]:
    try:
        body, sig = token.split(".")
        expected = _b64(hmac.new(APPROVAL_SECRET, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            raise ValueError
        payload = json.loads(_unb64(body))
    except Exception:
        raise ToolError("approval_token invalide")
    if payload["exp"] < time.time():
        raise ToolError("approval_token expiré : nouvelle validation requise")
    if payload["sub"] != user_id:
        raise ToolError("approval_token non lié à cet utilisateur")
    if not hmac.compare_digest(payload["ch"], chash):
        raise ToolError("Contenu modifié depuis l'approbation : nouvelle validation requise")
    return payload


# --------------------------------------------------------------------------
# Schémas d'entrée des outils
# --------------------------------------------------------------------------
class EquipmentArgs(BaseModel):
    equipment_id: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9\-_]+$")


class CreateTicketArgs(EquipmentArgs):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=4000)
    approval_token: str = Field(min_length=20, max_length=2048)

    @field_validator("title", "description")
    @classmethod
    def strip(cls, v: str) -> str:
        return v.strip()


# --------------------------------------------------------------------------
# Implémentation des outils
# --------------------------------------------------------------------------
def get_equipment_history(args: dict, user: dict) -> dict:
    a = EquipmentArgs(**args)
    authorize(user, "history:read", a.equipment_id)
    items = [{"ticket_id": k, **{f: v[f] for f in ("date", "asset", "title", "status", "description")}}
             for k, v in TICKETS.items() if v["equipment_id"] == a.equipment_id]
    return {"equipment_id": a.equipment_id, "history": sorted(items, key=lambda x: x["date"])}


def get_open_tickets(args: dict, user: dict) -> dict:
    a = EquipmentArgs(**args)
    authorize(user, "tickets:read", a.equipment_id)
    items = [{"ticket_id": k, "title": v["title"], "date": v["date"], "asset": v["asset"]}
             for k, v in TICKETS.items()
             if v["equipment_id"] == a.equipment_id and v["status"] == "open"]
    return {"equipment_id": a.equipment_id, "open_tickets": items}


def create_ticket(args: dict, user: dict) -> dict:
    global _next_id
    a = CreateTicketArgs(**args)
    authorize(user, "tickets:create", a.equipment_id)
    payload = verify_approval_token(
        a.approval_token, user["id"], content_hash(a.equipment_id, a.title, a.description))
    with _lock:
        jti = payload["jti"]
        if jti in _used_approvals:                      # idempotence : pas de doublon
            tid = _used_approvals[jti]
            log.info("ticket_idempotent_replay user=%s ticket=%s", user["id"], tid)
            return {"ticket_id": tid, "status": "already_created"}
        tid = f"INC-{_next_id}"
        _next_id += 1
        TICKETS[tid] = dict(equipment_id=a.equipment_id, date=time.strftime("%Y-%m-%d"),
                            asset="-", title=a.title, description=a.description,
                            status="open", created_by=user["id"])
        _used_approvals[jti] = tid
    log.info("ticket_created user=%s ticket=%s equipment=%s", user["id"], tid, a.equipment_id)
    return {"ticket_id": tid, "status": "created"}


TOOLS: dict[str, dict[str, Any]] = {
    "get_equipment_history": {
        "fn": get_equipment_history,
        "description": "Retourne l'historique des interventions d'un équipement (lecture seule).",
        "schema": EquipmentArgs.model_json_schema(),
    },
    "get_open_tickets": {
        "fn": get_open_tickets,
        "description": "Retourne les tickets ouverts d'un équipement (lecture seule).",
        "schema": EquipmentArgs.model_json_schema(),
    },
    "create_ticket": {
        "fn": create_ticket,
        "description": ("Crée un ticket. Nécessite un approval_token délivré après approbation "
                        "humaine du contenu exact (titre + description)."),
        "schema": CreateTicketArgs.model_json_schema(),
    },
}

# --------------------------------------------------------------------------
# Application FastAPI
# --------------------------------------------------------------------------
app = FastAPI(title="MaintiDoc MCP Server (simulé)")


def rpc_ok(id_: Any, result: Any) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def rpc_err(id_: Any, code: int, msg: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": msg}}


@app.post("/mcp")
async def mcp_endpoint(request: dict, user: dict = Depends(current_user)):
    id_, method = request.get("id"), request.get("method")
    params = request.get("params") or {}

    if method == "initialize":
        return rpc_ok(id_, {"protocolVersion": PROTOCOL_VERSION,
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "maintidoc-mcp", "version": "1.0.0"}})
    if method == "notifications/initialized":
        return {}
    if method == "ping":
        return rpc_ok(id_, {})
    if method == "tools/list":
        return rpc_ok(id_, {"tools": [
            {"name": n, "description": t["description"], "inputSchema": t["schema"]}
            for n, t in TOOLS.items()]})
    if method == "tools/call":
        name = params.get("name")
        tool = TOOLS.get(name)
        if not tool:
            return rpc_err(id_, -32602, "Outil inconnu")
        try:
            result = tool["fn"](params.get("arguments") or {}, user)
            return rpc_ok(id_, {"content": [{"type": "text",
                                             "text": json.dumps(result, ensure_ascii=False)}],
                                "structuredContent": result, "isError": False})
        except (ToolError, ValidationError) as e:
            msg = str(e) if isinstance(e, ToolError) else "Arguments invalides"
            return rpc_ok(id_, {"content": [{"type": "text", "text": msg}], "isError": True})
    return rpc_err(id_, -32601, "Méthode inconnue")


# --------------------------------------------------------------------------
# Étape d'approbation humaine : appelée par l'INTERFACE (jamais exposée comme
# outil MCP, donc inaccessible à l'agent). L'UI affiche le ticket exact, puis
# l'utilisateur clique « Approuver » pour obtenir le token.
# --------------------------------------------------------------------------
class ApprovalRequest(BaseModel):
    equipment_id: str
    title: str
    description: str


@app.post("/approvals")
def approve(req: ApprovalRequest, user: dict = Depends(current_user)):
    try:
        authorize(user, "tickets:create", req.equipment_id)
    except ToolError as e:
        raise HTTPException(403, str(e))
    token = issue_approval_token(
        user["id"], content_hash(req.equipment_id, req.title.strip(), req.description.strip()))
    log.info("approval_issued user=%s equipment=%s", user["id"], req.equipment_id)
    return {"approval_token": token, "expires_in": APPROVAL_TTL_S}