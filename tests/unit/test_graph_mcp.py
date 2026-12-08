import json

import pytest

from maintidoc.agent import graph as G
from maintidoc.mcp_client.client import McpError

DOC_HIT = {"id": "1", "document_id": "SAN-MAN-001", "page": 3, "element_id": "TAB-p3-t1-r5",
           "type": "table_row", "equipment_id": "SAN-LAB-2000",
           "text": "MPIO : gestion des chemins multiples"}
HISTORY = {"equipment_id": "SAN-LAB-2000", "history": [
    {"ticket_id": "INC-117", "date": "2026-10-02", "asset": "Disque B03",
     "title": "Pré-alerte disque B03", "status": "open",
     "description": "Pré-alerte ; examen du groupe de protection."}]}


def answer_json(text, *ids):
    return json.dumps({"status": "answered", "answer": text, "evidence_ids": list(ids),
                       "uncertainties": [], "clarification_question": None})


@pytest.fixture
def mcp_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(G, "_model", lambda: (None, None))
    monkeypatch.setattr(G.S, "search_text", lambda q, g, k=10: [DOC_HIT])
    monkeypatch.setattr(G.S, "search", lambda q, g, use_reranker=True, top_n=5, candidates=10: [DOC_HIT])

    def fake_call(name, arguments, token):
        calls.append((name, arguments["equipment_id"], token))
        return HISTORY

    monkeypatch.setattr(G, "call_tool", fake_call)
    return calls


def set_ask(monkeypatch, output):
    monkeypatch.setattr(G.vlm, "ask", lambda *a, **k: output)


def test_historique_appelle_le_mcp_en_lecture_seule(monkeypatch, mcp_calls):
    set_ask(monkeypatch, answer_json("Le disque B03 a un antécédent : INC-117.", "E2"))
    ans, dbg = G.run_graph("Le disque B03 a-t-il un antécédent ?", ["maintenance"], mcp_token="tok")
    assert mcp_calls == [("get_equipment_history", "SAN-LAB-2000", "tok")]
    assert dbg["mcp_calls"] == 1 and "history" in dbg["trace"]
    assert ans.status == "answered" and ans.citations[0].source == "mcp"


def test_question_documentaire_n_appelle_pas_le_mcp(monkeypatch, mcp_calls):
    set_ask(monkeypatch, answer_json("MPIO gère les chemins multiples.", "E1"))
    ans, dbg = G.run_graph("Que signifie MPIO ?", ["maintenance"], mcp_token="tok")
    assert mcp_calls == [] and dbg["mcp_calls"] == 0 and "history" not in dbg["trace"]


def test_sans_jeton_le_mcp_n_est_pas_appele_et_la_limite_est_signalee(monkeypatch, mcp_calls):
    set_ask(monkeypatch, answer_json("Voir le manuel.", "E1"))
    ans, _ = G.run_graph("Le disque B03 a-t-il un antécédent ?", ["maintenance"], mcp_token=None)
    assert mcp_calls == [] and any("Historique" in u for u in ans.uncertainties)


def test_panne_du_mcp_n_empeche_pas_la_reponse(monkeypatch, mcp_calls):
    def boom(name, arguments, token):
        raise McpError("ConnectError")

    monkeypatch.setattr(G, "call_tool", boom)
    set_ask(monkeypatch, answer_json("Voir le manuel.", "E1"))
    ans, dbg = G.run_graph("Le disque B03 a-t-il un antécédent ?", ["maintenance"], mcp_token="tok")
    assert ans.status == "answered" and any("indisponible" in u for u in ans.uncertainties)