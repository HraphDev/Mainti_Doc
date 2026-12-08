"""Citations : schéma Pydantic et validation contre les preuves réellement récupérées."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Citation(BaseModel):
    model_config = ConfigDict(frozen=True)
    document_id: str
    page: int | None = Field(default=None, ge=1)  # None pour une preuve venant du MCP
    element_id: str
    source: Literal["document", "mcp"] = "document"


def citation_of(hit: dict) -> Citation:
    if hit.get("source") == "mcp":
        return Citation(document_id=hit["document_id"], element_id=hit["element_id"], source="mcp")
    eid = hit.get("element_id") or f"text-p{hit['page']}-c{hit.get('chunk_index') or 0}"
    return Citation(document_id=hit["document_id"], page=hit["page"], element_id=eid)


def validate_citations(citations: list[Citation], retrieved: list[dict]):
    """Valide uniquement les citations qui pointent vers un élément réellement récupéré
    (donc déjà filtré par les droits d'accès). Retourne (valides, invalides)."""
    allowed = {citation_of(h) for h in retrieved}
    valid = [c for c in citations if c in allowed]
    return valid, [c for c in citations if c not in allowed]