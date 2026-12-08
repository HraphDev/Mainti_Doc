"""4.3 : brouillon de ticket (bout en bout). Aucun ticket n'est créé ici. Nécessite Qdrant et le serveur MCP."""
from maintidoc.generation.service import answer_question

TOKEN = "tok-tech-alice"
# (nom, question, groupe, jeton, statut attendu (None = non vérifié), brouillon attendu)
CASES = [
    ("Brouillon AL-01", "Prépare un ticket pour l'alerte AL-01 sur la fabric A", "maintenance", TOKEN, "answered", True),
    ("Brouillon B03 + historique", "Prépare un ticket pour le disque B03 en tenant compte des dernières interventions",
     "maintenance", TOKEN, "answered", True),
    ("Sans jeton MCP", "Prépare un ticket pour l'alerte AL-01 sur la fabric A", "maintenance", None, "answered", True),
    ("Sans sujet", "Prépare un ticket", "maintenance", TOKEN, "needs_clarification", False),
    ("Voyant sans code", "Prépare un ticket pour le voyant orange", "maintenance", TOKEN, "needs_clarification", False),
    ("Sans droits", "Prépare un ticket pour l'alerte AL-01", "compta", TOKEN, "abstained", False),
    ("Simple question", "Que faut-il vérifier avant un ticket ?", "maintenance", TOKEN, None, False),
]
answer_question("test", ["maintenance"])  # préchauffage
ok = 0
for name, question, group, token, status, has_draft in CASES:
    ans, dbg = answer_question(question, [group], mcp_token=token)
    d = ans.proposed_action
    passed = (status is None or ans.status == status) and (d is not None) == has_draft
    ok += passed
    print(f"\n=== {'PASS' if passed else 'FAIL'} | {name} | {dbg['seconds']} s ===")
    print("statut      :", ans.status, "| parcours :", " -> ".join(dbg["trace"]), f"| appels MCP : {dbg['mcp_calls']}")
    print("réponse     :", ans.answer)
    if d:
        print("équipement  :", d.equipment_id)
        print("titre       :", d.title)
        print("description :", d.description)
        print("preuves     :", [(c.source, c.page, c.element_id) for c in d.evidence])
        print("ticket      :", d.status, "| approbation requise :", d.requires_approval)
    if ans.uncertainties:
        print("incertitudes:", ans.uncertainties)
    if ans.clarification_question:
        print("clarification:", ans.clarification_question)
print(f"\n{ok}/{len(CASES)} cas conformes (le PASS ne juge pas la qualité du texte du brouillon)")