"""Brouillons en attente d'approbation : liés à l'utilisateur, à usage unique, expirants."""
from __future__ import annotations

import secrets
import time
from dataclasses import dataclass

from maintidoc.generation.schemas import TicketDraft

PENDING_TTL_S = 600


@dataclass(frozen=True)
class Pending:
    user_id: int
    draft: TicketDraft
    expires: float


class PendingStore:
    def __init__(self, ttl: float = PENDING_TTL_S, clock=time.monotonic):
        self._items: dict[str, Pending] = {}
        self._ttl, self._clock = ttl, clock

    def _purge(self) -> None:
        now = self._clock()
        for key in [k for k, p in self._items.items() if p.expires <= now]:
            del self._items[key]

    def add(self, user_id: int, draft: TicketDraft) -> str:
        self._purge()
        pid = secrets.token_urlsafe(8)
        self._items[pid] = Pending(user_id, draft, self._clock() + self._ttl)
        return pid

    def take(self, pid: str, user_id: int) -> Pending | None:
        """Retire le brouillon (usage unique). None si inconnu, expiré ou demandé par un autre utilisateur
        (dans ce cas le brouillon n'est pas consommé)."""
        self._purge()
        pending = self._items.get(pid)
        if pending is None or pending.user_id != user_id:
            return None
        del self._items[pid]
        return pending