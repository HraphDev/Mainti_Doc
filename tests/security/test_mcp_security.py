"""Sécurité du serveur MCP : authentification, jeton d'approbation, validation des arguments."""
import json

import pytest
from fastapi.testclient import TestClient

from mcp_server import server as S

c = TestClient(S.app)
ALICE = {"Authorization": "Bearer tok-tech-alice"}
EQ = "SAN-LAB-2000"
TICKET = {"equipment_id": EQ, "title": "Alerte AL-01", "description": "Chemin FC dégradé"}
CH = S.content_hash(EQ, "t", "d")


def rpc(method, params=None, headers=ALICE):
    return c.post("/mcp", headers=headers,
                  json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})


def call(name, args):
    return rpc("tools/call", {"name": name, "arguments": args})


def test_sans_authentification():
    assert c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code == 401
    assert c.post("/approvals", json=TICKET).status_code == 401


def test_jeton_inconnu():
    assert rpc("tools/list", headers={"Authorization": "Bearer n-importe-quoi"}).status_code == 401


def test_jeton_valide_accepte():
    tok = S.issue_approval_token("alice", CH)
    assert S.verify_approval_token(tok, "alice", CH)["sub"] == "alice"


def test_jeton_d_un_autre_utilisateur():
    tok = S.issue_approval_token("alice", CH)
    with pytest.raises(S.ToolError):
        S.verify_approval_token(tok, "bob", CH)


def test_contenu_different_refuse():
    tok = S.issue_approval_token("alice", CH)
    with pytest.raises(S.ToolError):
        S.verify_approval_token(tok, "alice", S.content_hash(EQ, "autre titre", "d"))


def test_jeton_expire(monkeypatch):
    monkeypatch.setattr(S, "APPROVAL_TTL_S", -5)
    tok = S.issue_approval_token("alice", CH)
    with pytest.raises(S.ToolError, match="expiré"):
        S.verify_approval_token(tok, "alice", CH)


def test_signature_alteree():
    body, sig = S.issue_approval_token("alice", CH).split(".")
    forged = f"{body}.{'A' if sig[0] != 'A' else 'B'}{sig[1:]}"
    with pytest.raises(S.ToolError):
        S.verify_approval_token(forged, "alice", CH)


def test_charge_alteree_signature_conservee():
    body, sig = S.issue_approval_token("alice", CH).split(".")
    payload = json.loads(S._unb64(body))
    payload["sub"] = "bob"
    new_body = S._b64(json.dumps(payload).encode())
    with pytest.raises(S.ToolError):
        S.verify_approval_token(f"{new_body}.{sig}", "bob", CH)


def test_jeton_signe_avec_un_autre_secret(monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(S, "APPROVAL_SECRET", b"un-autre-secret")
        forged = S.issue_approval_token("alice", CH)
    with pytest.raises(S.ToolError):
        S.verify_approval_token(forged, "alice", CH)


def test_arguments_hors_limites():
    res = call("create_ticket", {**TICKET, "title": "x" * 5000, "approval_token": "x" * 30})
    assert res.json()["result"]["isError"] is True


def test_identifiant_equipement_invalide():
    res = call("get_equipment_history", {"equipment_id": "SAN-LAB-2000; DROP TABLE"})
    assert res.json()["result"]["isError"] is True


def test_equipement_inconnu():
    assert call("get_open_tickets", {"equipment_id": "AUTRE-BAIE-99"}).json()["result"]["isError"] is True


def test_outil_inconnu():
    assert "error" in call("delete_everything", {}).json()