import pytest

from maintidoc.agent import graph as G

HIT = {"id": "1", "document_id": "D", "page": 3, "element_id": "TAB-p3-t1-r5",
       "type": "table_row", "text": "MPIO : gestion des chemins multiples"}
GOOD = ('{"status": "answered", "answer": "Gestion des chemins.", "evidence_ids": ["E1"], '
        '"uncertainties": [], "clarification_question": null}')
BAD = "ceci n'est pas du json"


@pytest.fixture
def calls(monkeypatch):
    c = {"ask": 0}
    monkeypatch.setattr(G, "_model", lambda: (None, None))
    monkeypatch.setattr(G.S, "search_text", lambda q, g, k=10: [HIT])
    monkeypatch.setattr(G.S, "search", lambda q, g, use_reranker=True, top_n=5, candidates=10: [HIT])
    return c


def fake_ask(monkeypatch, c, outputs):
    def ask(model, processor, question, image_path=None, system=None, max_new_tokens=250):
        out = outputs[min(c["ask"], len(outputs) - 1)]
        c["ask"] += 1
        return out
    monkeypatch.setattr(G.vlm, "ask", ask)


def test_voyant_sans_code_n_appelle_pas_le_modele(monkeypatch, calls):
    fake_ask(monkeypatch, calls, [GOOD])
    ans, dbg = G.run_graph("Le voyant orange est allumé", ["maintenance"])
    assert ans.status == "needs_clarification" and calls["ask"] == 0 and dbg["trace"] == ["guard"]


def test_aucune_source_n_appelle_pas_le_modele(monkeypatch, calls):
    monkeypatch.setattr(G.S, "search_text", lambda q, g, k=10: [])
    fake_ask(monkeypatch, calls, [GOOD])
    ans, _ = G.run_graph("Que signifie MPIO ?", ["compta"])
    assert ans.status == "abstained" and calls["ask"] == 0


def test_nouvelle_tentative_apres_sortie_invalide(monkeypatch, calls):
    fake_ask(monkeypatch, calls, [BAD, GOOD])
    ans, dbg = G.run_graph("Que signifie MPIO ?", ["maintenance"])
    assert ans.status == "answered" and dbg["attempts"] == 2 and dbg["model_calls"] == 2


def test_la_boucle_est_bornee(monkeypatch, calls):
    fake_ask(monkeypatch, calls, [BAD])
    ans, dbg = G.run_graph("Que signifie MPIO ?", ["maintenance"])
    assert ans.status == "abstained" and dbg["attempts"] == 2 and dbg["model_calls"] == 2