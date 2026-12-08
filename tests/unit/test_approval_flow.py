from maintidoc.approval.flow import PendingStore
from maintidoc.generation.schemas import TicketDraft

DRAFT = TicketDraft(equipment_id="SAN-LAB-2000", title="Alerte AL-01", description="Chemin FC dégradé")


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_usage_unique():
    store = PendingStore()
    pid = store.add(1, DRAFT)
    assert store.take(pid, 1) is not None
    assert store.take(pid, 1) is None  # un second clic ne recrée rien


def test_un_autre_utilisateur_ne_consomme_pas_le_brouillon():
    store = PendingStore()
    pid = store.add(1, DRAFT)
    assert store.take(pid, 2) is None
    assert store.take(pid, 1) is not None


def test_expiration():
    clock = Clock()
    store = PendingStore(ttl=600, clock=clock)
    pid = store.add(1, DRAFT)
    clock.t = 601
    assert store.take(pid, 1) is None