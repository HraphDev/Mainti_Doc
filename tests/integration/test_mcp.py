"""Tests du serveur MCP de démonstration (étape 4.1)."""
from fastapi.testclient import TestClient

from mcp_server.server import app

c = TestClient(app)
H = {"Authorization": "Bearer tok-tech-alice"}
TICKET = {"equipment_id": "SAN-LAB-2000", "title": "Alerte AL-01 sur fabric A",
          "description": "Chemin FC dégradé sur HBA1, récurrence à vérifier"}


def call(name, args, headers=H):
    r = c.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                              "params": {"name": name, "arguments": args}})
    return r.json()["result"]


def test_history_and_open():
    hist = call("get_equipment_history", {"equipment_id": "SAN-LAB-2000"})
    assert len(hist["structuredContent"]["history"]) >= 4
    assert call("get_open_tickets", {"equipment_id": "SAN-LAB-2000"})["isError"] is False


def test_create_requires_valid_token():
    assert call("create_ticket", {**TICKET, "approval_token": "x" * 30})["isError"] is True


def test_create_with_approval_idempotent_and_tamper():
    tok = c.post("/approvals", headers=H, json=TICKET).json()["approval_token"]
    r1 = call("create_ticket", {**TICKET, "approval_token": tok})
    r2 = call("create_ticket", {**TICKET, "approval_token": tok})
    assert r1["structuredContent"]["status"] == "created"
    assert r2["structuredContent"]["status"] == "already_created"
    assert r1["structuredContent"]["ticket_id"] == r2["structuredContent"]["ticket_id"]
    # contenu modifié après approbation : refusé
    tok2 = c.post("/approvals", headers=H, json=TICKET).json()["approval_token"]
    assert call("create_ticket", {**TICKET, "title": "Modifié", "approval_token": tok2})["isError"]


def test_forbidden_user():
    bob = {"Authorization": "Bearer tok-lecteur-bob"}
    assert call("create_ticket", {**TICKET, "approval_token": "x" * 30}, bob)["isError"] is True