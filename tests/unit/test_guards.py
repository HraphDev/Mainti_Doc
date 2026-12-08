from maintidoc.answering.citations import Citation
from maintidoc.generation.guards import (indicator_without_code, prioritize_exact_codes,
                                         verify_identifiers)
from maintidoc.generation.schemas import Answer


def hit(eid, text):
    return {"document_id": "D", "page": 5, "element_id": eid, "text": text}


def test_voyant_sans_code():
    assert indicator_without_code("Le voyant orange est allumé : quelle est la cause ?")


def test_voyant_avec_code():
    assert not indicator_without_code("Le voyant orange affiche AL-02")


def test_code_exact_en_premier():
    hits = [hit("r2", "Code : AL-02 ; Etat : Orange"), hit("r1", "Code : AL-01 ; Etat : Orange")]
    assert prioritize_exact_codes("Que signifie AL-01 ?", hits)[0]["element_id"] == "r1"


def test_identifiant_absent_des_sources_citees_bloque():
    ev = {"E1": hit("r2", "Code : AL-02")}
    ans = Answer(status="answered", answer="AL-01 signifie X",
                 citations=[Citation(document_id="D", page=5, element_id="r2")])
    assert verify_identifiers(ans, ev).status == "abstained"