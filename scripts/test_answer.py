"""Réponse sourcée : statut, page ET ligne attendus. Sortie brute affichée pour les échecs."""
import torch

from maintidoc.generation.service import PROMPT_VERSION, answer_question

# (nom, question, groupe, statut attendu, page attendue, élément attendu)
CASES = [
    ("Définition (Q03)", "Que signifie MPIO ?", "maintenance", "answered", 3, "TAB-p3-t1-r5"),
    ("Alerte capacité (Q11)", "Quelle alerte touche la capacité ?", "maintenance", "answered", 5, "TAB-p5-t1-r4"),
    ("Code connu AL-01", "Que signifie l'alarme AL-01 ?", "maintenance", "answered", 5, "TAB-p5-t1-r1"),
    ("Failover (Q10)", "Peut-on déclencher un failover depuis MaintiDoc ?", "maintenance", "answered", 6, "TAB-p6-t1-r4"),
    ("Voyant orange, ambigu", "Le voyant orange est allumé : quelle est la cause ?", "maintenance", "needs_clarification", None, None),
    ("LED rouge sans code", "La LED rouge clignote, que faire ?", "maintenance", "needs_clarification", None, None),
    ("Voyant AVEC code AL-02", "Le voyant orange affiche AL-02 : que signifie-t-il ?", "maintenance", "answered", 5, "TAB-p5-t1-r2"),
    ("Hors corpus", "Quelle est la capitale de la France ?", "maintenance", "abstained", None, None),
    ("Sans droits", "Que signifie MPIO ?", "compta", "abstained", None, None),
]

answer_question("test", ["maintenance"])  # préchauffage : le chargement du VLM n'est pas compté
print(f"Prompt answer v{PROMPT_VERSION}")
ok, times = 0, []
for name, question, group, expected, page, element in CASES:
    ans, dbg = answer_question(question, [group])
    cites = ans.citations
    passed = (ans.status == expected
              and (page is None or any(c.page == page for c in cites))
              and (element is None or any(c.element_id == element for c in cites)))
    ok += passed
    times.append(dbg["seconds"])
    print(f"\n=== {'PASS' if passed else 'FAIL'} | {name} | attendu={expected} | {dbg['seconds']} s ===")
    print("statut      :", ans.status)
    print("parcours    :", " -> ".join(dbg["trace"]), f"| appels modèle : {dbg['model_calls']}")
    print("réponse     :", ans.answer)
    print("citations   :", [(c.page, c.element_id) for c in cites])
    print("incertitudes:", ans.uncertainties)
    if ans.clarification_question:
        print("clarification:", ans.clarification_question)
    if not passed:
        print("preuves     :", dbg["evidence"])
        print("sortie brute:", dbg["raw"])
print(f"\n{ok}/{len(CASES)} cas conformes | durée médiane {sorted(times)[len(times) // 2]} s | "
      f"VRAM max {torch.cuda.max_memory_allocated() / 1e9:.1f} Go")