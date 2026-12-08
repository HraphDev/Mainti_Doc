from pathlib import Path

import pytest

from maintidoc.mcp_client.client import McpError, call_tool

GRAPH = Path(__file__).resolve().parents[2] / "src" / "maintidoc" / "agent" / "graph.py"


def test_le_graphe_n_importe_pas_les_fonctions_de_creation():
    source = GRAPH.read_text(encoding="utf-8")
    assert "create_approved_ticket" not in source and "request_approval" not in source


def test_l_outil_de_lecture_refuse_create_ticket():
    with pytest.raises(McpError):
        call_tool("create_ticket", {}, "tok")