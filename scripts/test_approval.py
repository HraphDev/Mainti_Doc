"""4.4 : approbation et création, sans Telegram. Nécessite le serveur MCP lancé.
Crée un vrai ticket dans le serveur de démonstration (en mémoire) : relance-le ensuite pour le remettre à zéro."""
from maintidoc.mcp_client.client import McpError, call_tool, create_approved_ticket, request_approval

ALICE, BOB = "tok-tech-alice", "tok-lecteur-bob"
EQ, TITLE, DESC = "SAN-LAB-2000", "Test approbation AL-01", "Brouillon de test de l'étape 4.4"


def refused(fn) -> bool:
    try:
        fn()
    except McpError:
        return True
    return False


results = []


def check(name: str, condition: bool) -> None:
    results.append(condition)
    print("PASS" if condition else "FAIL", "|", name)


approval = request_approval(EQ, TITLE, DESC, ALICE)
first = create_approved_ticket(EQ, TITLE, DESC, approval, ALICE)
check("création après approbation", first["status"] == "created")

again = create_approved_ticket(EQ, TITLE, DESC, approval, ALICE)
check("rejeu du même jeton : même ticket, pas de doublon",
      again["status"] == "already_created" and again["ticket_id"] == first["ticket_id"])

approval2 = request_approval(EQ, TITLE, DESC, ALICE)
check("contenu modifié après approbation : refusé",
      refused(lambda: create_approved_ticket(EQ, TITLE + " (modifié)", DESC, approval2, ALICE)))
check("jeton d'approbation invalide : refusé",
      refused(lambda: create_approved_ticket(EQ, TITLE, DESC, "x" * 30, ALICE)))
check("lecteur sans droit : approbation refusée",
      refused(lambda: request_approval(EQ, TITLE, DESC, BOB)))

opened = call_tool("get_open_tickets", {"equipment_id": EQ}, ALICE)
check("le ticket créé apparaît dans les tickets ouverts",
      any(t["ticket_id"] == first["ticket_id"] for t in opened["open_tickets"]))

print(f"\n{sum(results)}/{len(results)} cas conformes | ticket de test : {first['ticket_id']}")