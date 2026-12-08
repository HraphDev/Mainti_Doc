"""Sortie du modèle et réponse finale validée (les citations sont construites par le code)."""
from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from maintidoc.answering.citations import Citation, citation_of

Status = Literal["answered", "needs_clarification", "abstained"]


class ModelOutput(BaseModel):
    status: Status
    answer: str = Field(max_length=1500)
    evidence_ids: list[str] = []
    uncertainties: list[str] = []
    clarification_question: str | None = None

class TicketDraft(BaseModel):
    equipment_id: str
    title: str
    description: str
    evidence: list[Citation] = []
    status: Literal["draft"] = "draft"
    requires_approval: Literal[True] = True

class Answer(BaseModel):
    status: Status
    answer: str
    citations: list[Citation] = []
    uncertainties: list[str] = []
    clarification_question: str | None = None
    proposed_action: TicketDraft | None = None  # brouillon seulement : la création exige l'approbation (4.4)# les actions (tickets) viennent à l'étape 4


def extract_json(raw: str) -> dict:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValueError("aucun JSON dans la sortie du modèle")
    return json.loads(match.group(0))


def build_answer(raw: str, evidence: dict[str, dict]) -> Answer:
    """Valide la sortie du modèle. Toute sortie invalide devient une abstention, jamais une réponse."""
    try:
        out = ModelOutput(**extract_json(raw))
    except (ValueError, ValidationError):
        return Answer(status="abstained", answer="La réponse n'a pas pu être validée.",
                      uncertainties=["Sortie du modèle non conforme au format attendu."])
    citations = [citation_of(evidence[e]) for e in dict.fromkeys(out.evidence_ids) if e in evidence]
    if out.status == "answered" and not citations:
        return Answer(status="abstained", answer="Aucune source valide ne soutient la réponse.",
                      uncertainties=["Citations absentes ou inconnues."])
    return Answer(status=out.status, answer=out.answer, citations=citations,
                  uncertainties=out.uncertainties, clarification_question=out.clarification_question)