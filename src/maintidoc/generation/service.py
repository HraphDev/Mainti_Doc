"""Point d'entrée unique de la réponse sourcée : le bot et les scripts appellent cette fonction."""
from __future__ import annotations

from maintidoc.agent.graph import PROMPT_VERSION, run_graph  # noqa: F401 (PROMPT_VERSION réexporté)
from maintidoc.generation.schemas import Answer


def answer_question(question: str, groups: list[str], image_path: str | None = None,
                    top_n: int = 5, max_new_tokens: int = 250,
                    mcp_token: str | None = None) -> tuple[Answer, dict]:
    return run_graph(question, groups, image_path, top_n, max_new_tokens, mcp_token)