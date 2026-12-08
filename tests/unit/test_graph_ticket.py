import json

import pytest

from maintidoc.agent import graph as G

DOC_HIT = {"id": "1", "document_id": "SAN-MAN-001", "page": 4, "element_id": "TAB-p4-t1-r3",
           "type": "table_row", "equipment_id": "SAN-LAB-2000",
           "text": "Element : Disque Bxx ; Symptome possible : Defaut ou pre-alerte"}
HISTORY = {"equipment_id": "SAN-LAB-2000", "history": [
    {"ticket_id": "INC-117", "date": "2026-10-02", "asset": "Disque B03",
     "title": "Pré-alerte disque B03", "status": "open",
     "description": "Pré-alerte ; examen du groupe de protection."}]}
DRAFT = json.dumps({"status": "draft", "title": "Pré-alerte disque B03",
                    "description": "Antécédent : INC-117, pré-alerte.",
                    "evidence_ids": ["E1", "E2"], "missing": []})


@pytest.fixture
def mcp_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(G, "_model", lambda: (None, None))
    monkeypatch.setattr(G.S, "search_text", lambda q, g, k=10: [DOC_HIT])
    monkeypatch.setattr(G.S, "search", lambda q, g, use_reranker=True, top_n=5, candidates=10: [DOC_HIT])
    monkeypatch.setattr(G, "call_tool", lambda name, args, token: calls.append(name) or HISTORY)
    monkeypatch.setattr(G.vlm, "ask", lambda *a, **k: DRAFT)
    return calls


def test_brouillon_via_le_graphe(mcp_calls):
    ans, dbg = G.run_graph("Prépare un ticket pour le disque B03", ["maintenance"], mcp_token="tok")
    assert ans.proposed_action.status == "draft" and ans.proposed_action.equipment_id == "SAN-LAB-2000"
    assert mcp_calls == ["get_equipment_history"] and "draft" in dbg["trace"]


def test_ticket_sans_sujet_demande_une_precision(mcp_calls):
    ans, dbg = G.run_graph("Prépare un ticket", ["maintenance"], mcp_token="tok")
    assert ans.status == "needs_clarification" and dbg["trace"] == ["guard"] and mcp_calls == []