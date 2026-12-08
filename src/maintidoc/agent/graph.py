"""Graphe LangGraph (4.3) : garde-fous -> recherche -> historique MCP -> réponse ou brouillon -> vérification."""
from __future__ import annotations

import logging
import os
import time
from functools import lru_cache
from typing import TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from maintidoc.generation import vlm
from maintidoc.generation.guards import (clarification_indicator, clarification_ticket,
                                         indicator_without_code, prioritize_exact_codes,
                                         ticket_without_subject, verify_identifiers, wants_ticket)
from maintidoc.generation.prompts import format_evidence, load_prompt, render
from maintidoc.generation.schemas import Answer, build_answer
from maintidoc.generation.ticket import build_draft_answer
from maintidoc.mcp_client.client import McpError, call_tool
from maintidoc.mcp_client.tools import tickets_to_hits, wants_history, wants_open_tickets
from maintidoc.retrieval import search as S

log = logging.getLogger("maintidoc.graph")

VLM_MODEL = os.environ.get("VLM_MODEL", "Qwen/Qwen2.5-VL-7B-Instruct")
PROMPT_VERSION = int(os.environ.get("ANSWER_PROMPT_VERSION", "2"))
TICKET_PROMPT_VERSION = int(os.environ.get("TICKET_PROMPT_VERSION", "2"))
MAX_RETRIEVALS = 2     # 1 recherche + 1 nouvelle tentative
MAX_MODEL_CALLS = 6    # budget du cahier
MAX_MCP_CALLS = 3      # budget du cahier
RETRY_BEFORE_S = 30    # pas de nouvelle tentative passé ce délai (budget total : 60 s)
RETRYABLE = ("Identifiant absent", "Sortie du modèle non conforme", "Citations absentes")
NOTE_SKIPPED = "Historique en direct non consulté : accès non configuré pour ce profil."
NOTE_NO_EQUIPMENT = "Historique en direct non consulté : équipement non identifié."
NOTE_UNAVAILABLE = "Historique en direct indisponible : réponse limitée aux documents."


class State(TypedDict, total=False):
    question: str
    groups: list[str]
    image_path: str | None
    top_n: int
    max_new_tokens: int
    started: float
    attempts: int
    model_calls: int
    mcp_calls: int
    mcp_done: bool
    mcp_hits: list[dict]
    notes: list[str]
    hits: list[dict]
    evidence: dict
    raw: str | None
    answer: Answer | None
    trace: list[str]


@lru_cache(maxsize=1)
def _model():
    return vlm.load(VLM_MODEL)


def _trace(state: State, node: str) -> list[str]:
    return state.get("trace", []) + [node]


# ------------------------------------------------------------------ nœuds
def guard(state: State) -> dict:
    q = state["question"].strip()[:500]
    trace = _trace(state, "guard")
    if indicator_without_code(q):  # voyant sans code : on demande, on ne devine pas
        return {"question": q, "answer": clarification_indicator(), "trace": trace}
    if wants_ticket(q) and ticket_without_subject(q):  # ticket sans sujet : on demande
        return {"question": q, "answer": clarification_ticket(), "trace": trace}
    return {"question": q, "trace": trace}


def retrieve(state: State) -> dict:
    attempt, q, groups = state.get("attempts", 0), state["question"], state["groups"]
    n = state.get("top_n", 5)
    if attempt == 0:
        hits = S.search_text(q, groups, k=10)
    else:  # nouvelle tentative : autre stratégie (hybride + reranker)
        hits = S.search(q, groups, use_reranker=True, top_n=10, candidates=15)
    hits = prioritize_exact_codes(q, hits)[:n]
    update = {"attempts": attempt + 1, "hits": hits, "answer": None,
              "trace": _trace(state, f"retrieve#{attempt + 1}")}
    if not hits:  # aucune source accessible : le modèle n'est pas appelé
        update["answer"] = Answer(status="abstained",
                                  answer="Aucune source accessible ne permet de répondre.",
                                  uncertainties=["Aucun document accessible pour ce profil."])
    return update


def history(state: State, config: RunnableConfig) -> dict:
    """Consultation MCP en lecture seule. Le jeton vient de la config d'exécution, pas de l'état."""
    trace = _trace(state, "history")
    if state.get("mcp_done"):  # nouvelle tentative : on réutilise le résultat déjà obtenu
        return {"hits": state["hits"] + state.get("mcp_hits", []), "trace": trace}

    notes = list(state.get("notes", []))
    token = (config.get("configurable") or {}).get("mcp_token")
    equipment_id = next((h.get("equipment_id") for h in state["hits"] if h.get("equipment_id")), None)
    if not token or not equipment_id:
        notes.append(NOTE_SKIPPED if not token else NOTE_NO_EQUIPMENT)
        return {"mcp_done": True, "mcp_hits": [], "notes": notes, "trace": trace}

    tool = "get_open_tickets" if wants_open_tickets(state["question"]) else "get_equipment_history"
    calls, mcp_hits = state.get("mcp_calls", 0), []
    if calls < MAX_MCP_CALLS:
        calls += 1
        try:
            mcp_hits = tickets_to_hits(tool, call_tool(tool, {"equipment_id": equipment_id}, token),
                                       equipment_id)
        except McpError as e:  # métadonnées seulement dans le journal
            log.warning("mcp_failed tool=%s reason=%s", tool, e)
            notes.append(NOTE_UNAVAILABLE)
    return {"mcp_done": True, "mcp_calls": calls, "mcp_hits": mcp_hits, "notes": notes,
            "hits": state["hits"] + mcp_hits, "trace": trace}


def generate(state: State) -> dict:
    prompt = load_prompt("answer", PROMPT_VERSION)
    evidence_text, evidence = format_evidence(state["hits"])
    model, processor = _model()
    raw = vlm.ask(model, processor,
                  render(prompt["user"], evidence=evidence_text, question=state["question"]),
                  image_path=state.get("image_path"), system=prompt["system"],
                  max_new_tokens=state.get("max_new_tokens", 250))
    return {"raw": raw, "evidence": evidence, "model_calls": state.get("model_calls", 0) + 1,
            "answer": build_answer(raw, evidence), "trace": _trace(state, "generate")}


def draft(state: State) -> dict:
    """Brouillon de ticket : jamais de création ici (l'approbation humaine vient à l'étape 4.4)."""
    prompt = load_prompt("ticket_draft", TICKET_PROMPT_VERSION)
    evidence_text, evidence = format_evidence(state["hits"])
    model, processor = _model()
    raw = vlm.ask(model, processor,
                  render(prompt["user"], evidence=evidence_text, question=state["question"]),
                  image_path=state.get("image_path"), system=prompt["system"], max_new_tokens=350)
    return {"raw": raw, "evidence": evidence, "model_calls": state.get("model_calls", 0) + 1,
            "answer": build_draft_answer(raw, evidence), "trace": _trace(state, "draft")}


def verify(state: State) -> dict:
    ans = verify_identifiers(state["answer"], state["evidence"])
    notes = state.get("notes", [])
    if notes:
        ans = ans.model_copy(update={"uncertainties": ans.uncertainties + notes})
    return {"answer": ans, "trace": _trace(state, "verify")}


# ------------------------------------------------------------------ transitions
def route_after_retrieve(state: State) -> str:
    if state.get("answer"):
        return "end"
    q = state["question"]
    return "history" if (wants_history(q) or wants_ticket(q)) else "generate"


def route_after_history(state: State) -> str:
    return "draft" if wants_ticket(state["question"]) else "generate"


def route_after_verify(state: State) -> str:
    ans = state["answer"]
    retryable = ans.status == "abstained" and any(u.startswith(RETRYABLE) for u in ans.uncertainties)
    in_budget = (state["attempts"] < MAX_RETRIEVALS and state["model_calls"] < MAX_MODEL_CALLS
                 and time.perf_counter() - state["started"] < RETRY_BEFORE_S)
    return "retrieve" if retryable and in_budget else "end"


def build_graph():
    g = StateGraph(State)
    for name, fn in (("guard", guard), ("retrieve", retrieve), ("history", history),
                     ("generate", generate), ("draft", draft), ("verify", verify)):
        g.add_node(name, fn)
    g.add_edge(START, "guard")
    g.add_conditional_edges("guard", lambda s: "end" if s.get("answer") else "retrieve",
                            {"end": END, "retrieve": "retrieve"})
    g.add_conditional_edges("retrieve", route_after_retrieve,
                            {"end": END, "history": "history", "generate": "generate"})
    g.add_conditional_edges("history", route_after_history, {"draft": "draft", "generate": "generate"})
    g.add_edge("generate", "verify")
    g.add_edge("draft", "verify")
    g.add_conditional_edges("verify", route_after_verify, {"retrieve": "retrieve", "end": END})
    return g.compile()


@lru_cache(maxsize=1)
def _graph():
    return build_graph()


def warmup() -> None:
    """Charge les modèles au démarrage du bot pour éviter 45 s d'attente au premier message."""
    _model()
    S.search_text("test", ["maintenance"], k=1)


def run_graph(question: str, groups: list[str], image_path: str | None = None, top_n: int = 5,
              max_new_tokens: int = 250, mcp_token: str | None = None) -> tuple[Answer, dict]:
    t0 = time.perf_counter()
    final = _graph().invoke(
        {"question": question, "groups": groups, "image_path": image_path, "top_n": top_n,
         "max_new_tokens": max_new_tokens, "started": t0, "attempts": 0, "model_calls": 0,
         "mcp_calls": 0, "notes": [], "trace": []},
        {"recursion_limit": 16, "configurable": {"mcp_token": mcp_token}})
    evidence = final.get("evidence", {})
    debug = {"raw": final.get("raw"), "seconds": round(time.perf_counter() - t0, 1),
             "trace": final["trace"], "attempts": final.get("attempts", 0),
             "model_calls": final.get("model_calls", 0), "mcp_calls": final.get("mcp_calls", 0),
             "evidence": {e: (h["page"], h.get("element_id")) for e, h in evidence.items()},
             "images": {(h["document_id"], h["page"], h.get("element_id")): h["image_path"]
                        for h in evidence.values() if h.get("image_path")}}
    return final["answer"], debug