from __future__ import annotations

import re
from pathlib import Path

import yaml


def load_prompt(name: str, version: int = 1) -> dict:
    return yaml.safe_load(Path(f"prompts/{name}_v{version}.yaml").read_text(encoding="utf-8"))


def render(template: str, **values: str) -> str:
    """Remplacement en un seul passage : le contenu inséré n'est jamais ré-interprété."""
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), template)


def _neutralize(text: str) -> str:
    return text.replace("<<<", "").replace(">>>", "")  # un document ne peut pas fermer son délimiteur


def format_evidence(hits: list[dict], max_chars: int = 600) -> tuple[str, dict[str, dict]]:
    """Numérote les preuves. Le texte est délimité : c'est une donnée, pas une instruction."""
    mapping, blocks = {}, []
    for i, h in enumerate(hits, start=1):
        eid = f"E{i}"
        mapping[eid] = h
        if h.get("source") == "mcp":
            where = f"historique MCP {_neutralize(str(h.get('element_id')))}"
        else:
            where = f"{h['document_id']} p.{h['page']} {h.get('element_id') or 'texte'}"
        blocks.append(f"[{eid}] ({where})\n<<<\n{_neutralize((h.get('text') or '')[:max_chars])}\n>>>")
    return "\n\n".join(blocks), mapping