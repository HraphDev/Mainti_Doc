"""Brouillon de ticket : sortie du modèle -> TicketDraft validé. Aucune création ici (étape 4.4)."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from maintidoc.answering.citations import citation_of
from maintidoc.generation.guards import CODE_RE
from maintidoc.generation.schemas import Answer, TicketDraft, extract_json

INC_RE = re.compile(r"\bINC-\d+\b", re.IGNORECASE)


class DraftOutput(BaseModel):
    status: Literal["draft", "insufficient"]
    title: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=1500)
    evidence_ids: list[str] = []
    missing: list[str] = []


def _abstain(reason: str) -> Answer:  # les motifs commencent par un préfixe « relançable » du graphe
    return Answer(status="abstained", answer="Le brouillon de ticket n'a pas pu être validé.",
                  uncertainties=[reason])


def build_draft_answer(raw: str, evidence: dict[str, dict]) -> Answer:
    try:
        out = DraftOutput(**extract_json(raw))
    except (ValueError, ValidationError):
        return _abstain("Sortie du modèle non conforme au format attendu.")

    if out.status == "insufficient":
        return Answer(status="needs_clarification",
                      answer="Les sources ne suffisent pas pour préparer un ticket.",
                      uncertainties=out.missing or ["Informations insuffisantes pour décrire le problème"],
                      clarification_question="Quel code d'alarme ou quel composant est concerné ?")

    cited = [evidence[e] for e in dict.fromkeys(out.evidence_ids) if e in evidence]
    title, description = out.title.strip(), out.description.strip()
    if not cited:
        return _abstain("Citations absentes ou inconnues.")
    if len(title) < 3 or len(description) < 3:
        return _abstain("Sortie du modèle non conforme : titre ou description vide.")
    if INC_RE.search(title):  # les antécédents vont dans la description, pas dans le titre
        return _abstain("Sortie du modèle non conforme : le titre ne doit pas contenir "
                        "d'identifiant de ticket existant.")

    equipment_id = next((h["equipment_id"] for h in cited if h.get("equipment_id")), None)
    if not equipment_id:
        return Answer(status="needs_clarification", answer="L'équipement concerné n'est pas identifié.",
                      uncertainties=["Équipement non identifié dans les sources citées"],
                      clarification_question="Quel est l'identifiant de l'équipement concerné ?")

    sources = " ".join([(h.get("text") or "") for h in cited] + [equipment_id]).upper()
    missing = sorted({i for i in CODE_RE.findall(f"{title} {description}".upper()) if i not in sources})
    if missing:
        return _abstain(f"Identifiant absent des sources citées : {', '.join(missing)}")

    citations = [citation_of(h) for h in cited]
    draft = TicketDraft(equipment_id=equipment_id, title=title, description=description,
                        evidence=citations)
    return Answer(status="answered",
                  answer="Brouillon de ticket prêt. Il n'est pas créé : votre approbation est requise.",
                  citations=citations, proposed_action=draft)