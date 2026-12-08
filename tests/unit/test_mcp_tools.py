import pytest

from maintidoc.mcp_client.client import McpError, call_tool
from maintidoc.mcp_client.tools import wants_history, wants_open_tickets


def test_questions_d_historique():
    for q in ["Le disque B03 a-t-il un antécédent ?", "Quelles sont les dernières interventions ?",
              "Que s'est-il passé sur INC-117 ?", "Quels sont les tickets ouverts ?"]:
        assert wants_history(q), q


def test_questions_documentaires_ne_declenchent_pas_le_mcp():
    for q in ["Que signifie MPIO ?", "Que faut-il vérifier avant un ticket ?",
              "Quels éléments retrouve-t-on dans le ticket exemple ?",
              "Quelle alerte touche la capacité ?"]:
        assert not wants_history(q), q


def test_tickets_ouverts():
    assert wants_open_tickets("Quels sont les tickets ouverts ?")
    assert not wants_open_tickets("Le disque B03 a-t-il un antécédent ?")


def test_le_client_refuse_create_ticket():
    with pytest.raises(McpError):
        call_tool("create_ticket", {}, "tok")