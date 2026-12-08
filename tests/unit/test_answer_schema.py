import json

from maintidoc.generation.schemas import build_answer

EV = {"E1": {"document_id": "D", "page": 3, "element_id": "TAB-p3-t1-r5"}}


def raw(**kw):
    base = {"status": "answered", "answer": "x", "evidence_ids": ["E1"]}
    return json.dumps({**base, **kw})


def test_citation_construite_par_le_code():
    a = build_answer(raw(), EV)
    assert a.status == "answered" and a.citations[0].page == 3


def test_identifiant_inconnu_donne_abstention():
    assert build_answer(raw(evidence_ids=["E9"]), EV).status == "abstained"


def test_answered_sans_citation_donne_abstention():
    assert build_answer(raw(evidence_ids=[]), EV).status == "abstained"


def test_sortie_non_json_donne_abstention():
    assert build_answer("Voici ma réponse libre", EV).status == "abstained"


def test_json_entoure_de_texte_est_accepte():
    assert build_answer("Ok :\n" + raw() + "\nfin", EV).status == "answered"