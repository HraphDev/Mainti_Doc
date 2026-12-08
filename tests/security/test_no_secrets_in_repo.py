"""Aucun secret dans les fichiers du dépôt ; .gitignore et .env.example corrects."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TELEGRAM_TOKEN = re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")
HEX64 = re.compile(r"\b[0-9a-f]{64}\b")
SUFFIXES = {".py", ".yaml", ".yml", ".md", ".toml", ".json", ".txt"}


def tracked_like_files():
    for d in ["src", "app", "mcp_server", "scripts", "tests", "prompts", "configs"]:
        for p in (ROOT / d).rglob("*"):
            if p.is_file() and p.suffix in SUFFIXES and "__pycache__" not in p.parts:
                yield p
    for name in [".env.example", "pyproject.toml"]:
        if (ROOT / name).exists():
            yield ROOT / name


def test_aucun_secret_dans_le_code():
    found = []
    for p in tracked_like_files():
        text = p.read_text(encoding="utf-8", errors="ignore")
        if TELEGRAM_TOKEN.search(text) or HEX64.search(text):
            found.append(p.relative_to(ROOT).as_posix())
    assert not found, f"secret probable dans : {found}"


def test_gitignore():
    lines = {l.strip() for l in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    assert ".env" in lines
    assert "configs/users.yaml" in lines


def test_env_example_sans_valeurs():
    path = ROOT / ".env.example"
    if not path.exists():
        pytest.skip(".env.example absent")
    for line in path.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        if key.strip() in {"APPROVAL_SECRET", "TELEGRAM_BOT_TOKEN"}:
            assert value.strip() == "", f"{key} ne doit pas avoir de valeur dans .env.example"