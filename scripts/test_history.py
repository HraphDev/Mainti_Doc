"""4.2 : le MCP est appelé quand il faut, jamais sinon (nécessite Qdrant et le serveur MCP lancés)."""
from maintidoc.generation.service import answer_question

TOKEN = "tok-tech-alice"
# (nom, question, jeton, appels MCP attendus)
CASES = [
    ("Antécédent B03", "Le disque B03 a-t-il un antécédent ?", TOKEN, 1),
    ("Tickets ouverts", "Quels sont les tickets ouverts ?", TOKEN, 1),
    ("Question documentaire", "Que signifie MPIO ?", TOKEN, 0),
    ("Antécédent sans jeton", "Le disque B03 a-t-il un antécédent ?", None, 0),
]
answer_question("test", ["maintenance"])  # préchauffage
ok = 0
for name, question, token, expected_calls in CASES:
    ans, dbg = answer_question(question, ["maintenance"], mcp_token=token)
    passed = dbg["mcp_calls"] == expected_calls
    ok += passed
    print(f"\n=== {'PASS' if passed else 'FAIL'} | {name} | appels MCP attendus={expected_calls} | {dbg['seconds']} s ===")
    print("statut      :", ans.status)
    print("parcours    :", " -> ".join(dbg["trace"]), f"| appels MCP : {dbg['mcp_calls']}")
    print("réponse     :", ans.answer)
    print("citations   :", [(c.source, c.page, c.element_id) for c in ans.citations])
    print("incertitudes:", ans.uncertainties)
print(f"\n{ok}/{len(CASES)} cas conformes (le PASS ne juge que les appels MCP, pas la qualité des réponses)")