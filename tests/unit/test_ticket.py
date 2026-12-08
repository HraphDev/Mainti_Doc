import json

from maintidoc.generation.guards import ticket_without_subject, wants_ticket
from maintidoc.generation.ticket import build_draft_answer

EV = {
    "E1": {"document_id": "SAN-MAN-001", "page": 5, "element_id": "TAB-p5-t1-r1",
           "equipment_id": "SAN-LAB-2000",
           "text": "Code : AL-01 ; Etat : Orange ; Signification pour le simulateur : Chemin FC degrade"},
    "E2": {"document_id": "MCP:SAN-LAB-2000", "page": None, "element_id": "INC-104", "source": "mcp",
           "equipment_id": "SAN-LAB-2000",
           "text": "INC-104 | 2026-09-18 | Fabric A | Perte temporaire de chemin HBA1"},
}


def raw(**kw):
    base = {"status": "draft", "title": "Alerte AL-01 sur fabric A",
            "description": "Chemin FC dégradé, voir INC-104.", "evidence_ids": ["E1", "E2"], "missing": []}
    return json.dumps({**base, **kw})


def test_demandes_de_ticket():
    for q in ["Prépare un ticket pour l'alerte AL-01", "Peux-tu préparer un ticket pour le disque B03 ?",
              "Ouvre un ticket pour AL-04"]:
        assert wants_ticket(q), q


def test_questions_qui_ne_sont_pas_des_demandes():
    for q in ["Que faut-il vérifier avant un ticket ?", "Qui doit approuver la création du ticket ?",
              "Peut-on créer un ticket depuis MaintiDoc ?",
              "Quels éléments retrouve-t-on dans le ticket exemple ?"]:
        assert not wants_ticket(q), q


def test_ticket_sans_sujet():
    assert ticket_without_subject("Prépare un ticket")
    assert not ticket_without_subject("Prépare un ticket pour l'alerte AL-01")
    assert not ticket_without_subject("Prépare un ticket pour le disque B03")


def test_brouillon_valide():
    a = build_draft_answer(raw(), EV)
    d = a.proposed_action
    assert a.status == "answered" and d.status == "draft" and d.requires_approval is True
    assert d.equipment_id == "SAN-LAB-2000" and len(d.evidence) == 2
    assert {c.source for c in a.citations} == {"document", "mcp"}


def test_sortie_non_json():
    a = build_draft_answer("voici le ticket", EV)
    assert a.status == "abstained" and a.proposed_action is None


def test_preuve_inconnue():
    assert build_draft_answer(raw(evidence_ids=["E9"]), EV).status == "abstained"


def test_identifiant_absent_des_sources():
    a = build_draft_answer(raw(description="Voir INC-999."), EV)
    assert a.status == "abstained" and a.uncertainties[0].startswith("Identifiant absent")


def test_sources_insuffisantes():
    a = build_draft_answer(raw(status="insufficient", missing=["code d'alarme"]), EV)
    assert a.status == "needs_clarification" and a.proposed_action is None


def test_identifiant_de_l_equipement_autorise():
    a = build_draft_answer(raw(description="Équipement SAN-LAB-2000 : chemin FC dégradé."), EV)
    assert a.status == "answered"
    
def test_titre_avec_identifiant_de_ticket_existant():
    a = build_draft_answer(raw(title="INC-104 Fabric A"), EV)
    assert a.status == "abstained" and a.uncertainties[0].startswith("Sortie du modèle non conforme")