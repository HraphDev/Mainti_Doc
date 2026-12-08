"""Détection des questions d'historique et conversion des résultats MCP en preuves."""
from __future__ import annotations

import re

MAX_TICKETS = 5
_OPEN = [r"tickets?\s+(?:ouverts?|en\s+cours)", r"incidents?\s+ouverts?"]
_HISTORY = [
    r"ant[ée]c[ée]dents?", r"historiques?", r"d[ée]j[àa]\s+(?:eu|vu|signal[ée]e?s?)",
    r"interventions?\s+(?:pr[ée]c[ée]dentes?|ant[ée]rieures?|r[ée]centes?)",
    r"(?:derni[èe]res?|r[ée]centes?)\s+interventions?", r"INC-\d+",
]
OPEN_RE = re.compile(r"(?<!\w)(?:" + "|".join(_OPEN) + ")", re.IGNORECASE)
HISTORY_RE = re.compile(r"(?<!\w)(?:" + "|".join(_HISTORY + _OPEN) + ")", re.IGNORECASE)


def wants_history(question: str) -> bool:
    return bool(HISTORY_RE.search(question))


def wants_open_tickets(question: str) -> bool:
    return bool(OPEN_RE.search(question))


def _s(value, n: int = 200) -> str:
    return " ".join(str(value).split())[:n]


def tickets_to_hits(tool: str, data: dict, equipment_id: str) -> list[dict]:
    """Chaque ticket devient une preuve. Champs tronqués : ce sont des données non fiables."""
    key, status = ("open_tickets", "ouvert") if tool == "get_open_tickets" else ("history", None)
    hits = []
    for t in (data.get(key) or [])[:MAX_TICKETS]:
        if not t.get("ticket_id"):
            continue
        tid = _s(t["ticket_id"], 40)
        parts = [tid, _s(t.get("date", ""), 20), _s(t.get("asset", ""), 60), _s(t.get("title", ""), 120)]
        st = status or t.get("status")
        if st:
            parts.append(f"statut {_s(st, 20)}")
        if t.get("description"):
            parts.append(_s(t["description"], 200))
        hits.append({"id": f"mcp:{tid}", "type": "mcp_ticket", "source": "mcp",
                     "document_id": f"MCP:{equipment_id}", "page": None, "element_id": tid,
                     "text": " | ".join(parts), "image_path": None, "equipment_id": equipment_id})
    return hits