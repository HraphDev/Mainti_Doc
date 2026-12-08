"""Garde-fous déterministes : appliqués par le code, pas par le modèle."""
from __future__ import annotations

import re

from maintidoc.answering.citations import citation_of
from maintidoc.generation.schemas import Answer

INDICATOR_RE = re.compile(r"\b(voyants?|leds?|t[ée]moins?|lumi[eè]res?|clignot\w*)\b", re.IGNORECASE)
CODE_RE = re.compile(r"\b[A-Z]{2,}-\d+\b")  # AL-01, FIG-02, INC-104 (comparé en majuscules)


def indicator_without_code(question: str) -> bool:
    """Voyant ou témoin mentionné sans aucun code : la couleur seule ne suffit pas."""
    return bool(INDICATOR_RE.search(question)) and not CODE_RE.search(question.upper())


def clarification_indicator() -> Answer:
    return Answer(
        status="needs_clarification",
        answer="Un voyant ou une photo seule ne suffit pas à identifier la cause d'une alerte.",
        uncertainties=["Code d'alarme non précisé", "Modèle de l'équipement non précisé",
                       "Contexte du panneau non précisé"],
        clarification_question="Pouvez-vous indiquer le code d'alarme affiché, le modèle de "
                               "l'équipement et le contexte du panneau ?")


def verify_identifiers(ans: Answer, evidence: dict[str, dict]) -> Answer:
    """Chaque identifiant écrit dans la réponse doit figurer dans une source citée."""
    if ans.status != "answered":
        return ans
    by_citation = {citation_of(h): h for h in evidence.values()}
    cited_text = " ".join((by_citation[c].get("text") or "")
                          for c in ans.citations if c in by_citation).upper()
    missing = sorted({i for i in CODE_RE.findall(ans.answer.upper()) if i not in cited_text})
    if not missing:
        return ans
    return Answer(status="abstained",
                  answer="La réponse contient des éléments que les sources citées ne soutiennent pas.",
                  uncertainties=[f"Identifiant absent des sources citées : {', '.join(missing)}"])

def prioritize_exact_codes(question: str, hits: list[dict]) -> list[dict]:
    """Les passages contenant un code cité dans la question passent devant (ordre relatif conservé)."""
    codes = set(CODE_RE.findall(question.upper()))
    if not codes:
        return hits
    has_code = lambda h: any(c in (h.get("text") or "").upper() for c in codes)
    return [h for h in hits if has_code(h)] + [h for h in hits if not has_code(h)]
# ------------------------------------------------------------------ demandes de ticket
TICKET_RE = re.compile(r"\bticket\b", re.IGNORECASE)
TICKET_VERB_RE = re.compile(
    r"\b(pr[ée]par(?:e|er|ez)|cr[ée]e|cr[ée]er|ouvre|ouvrir|g[ée]n[èe]re\w*|r[ée]dige\w*|brouillon)\b",
    re.IGNORECASE)
NOT_A_REQUEST_RE = re.compile(
    r"^\s*(?:peut-on|puis-je|est-ce que|comment|qui|quel\w*|que|qu['’]|o[ùu]|pourquoi|combien)\b",
    re.IGNORECASE)
SUBJECT_RE = re.compile(
    r"\b(disques?|volumes?|lun|fabrics?|contr[ôo]leurs?|hba|enceintes?|ports?|switch\w*|baie)\b",
    re.IGNORECASE)


def wants_ticket(question: str) -> bool:
    """Demande explicite de ticket (pas une question sur les tickets)."""
    return (bool(TICKET_RE.search(question)) and bool(TICKET_VERB_RE.search(question))
            and not NOT_A_REQUEST_RE.match(question))


def ticket_without_subject(question: str) -> bool:
    """Ni code d'alarme ni composant : on ne sait pas quel problème le ticket décrit."""
    return not CODE_RE.search(question.upper()) and not SUBJECT_RE.search(question)


def clarification_ticket() -> Answer:
    return Answer(
        status="needs_clarification",
        answer="Je ne peux pas préparer un ticket sans savoir quel problème il décrit.",
        uncertainties=["Code d'alarme ou composant concerné non précisé"],
        clarification_question="Pour quel code d'alarme ou quel composant faut-il préparer le ticket ?")

        # ------------------------------------------------------------------ demandes de ticket
TICKET_RE = re.compile(r"\bticket\b", re.IGNORECASE)
TICKET_VERB_RE = re.compile(
    r"\b(pr[ée]par(?:e|er|ez)|cr[ée]e|cr[ée]er|ouvre|ouvrir|g[ée]n[èe]re\w*|r[ée]dige\w*|brouillon)\b",
    re.IGNORECASE)
NOT_A_REQUEST_RE = re.compile(
    r"^\s*(?:peut-on|puis-je|est-ce que|comment|qui|quel\w*|que|qu['’]|o[ùu]|pourquoi|combien)\b",
    re.IGNORECASE)
SUBJECT_RE = re.compile(
    r"\b(disques?|volumes?|lun|fabrics?|contr[ôo]leurs?|hba|enceintes?|ports?|switch\w*|baie)\b",
    re.IGNORECASE)


def wants_ticket(question: str) -> bool:
    """Demande explicite de ticket (pas une question sur les tickets)."""
    return (bool(TICKET_RE.search(question)) and bool(TICKET_VERB_RE.search(question))
            and not NOT_A_REQUEST_RE.match(question))


def ticket_without_subject(question: str) -> bool:
    """Ni code d'alarme ni composant : on ne sait pas quel problème le ticket décrit."""
    return not CODE_RE.search(question.upper()) and not SUBJECT_RE.search(question)


def clarification_ticket() -> Answer:
    return Answer(
        status="needs_clarification",
        answer="Je ne peux pas préparer un ticket sans savoir quel problème il décrit.",
        uncertainties=["Code d'alarme ou composant concerné non précisé"],
        clarification_question="Pour quel code d'alarme ou quel composant faut-il préparer le ticket ?")