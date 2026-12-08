"""Test du VLM (étape 3.1) : texte seul, schéma, puis image ambiguë."""
import argparse
import time

import torch

from maintidoc.generation.vlm import ask, load

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="Qwen/Qwen2.5-VL-3B-Instruct")
ap.add_argument("--no-4bit", action="store_true")
a = ap.parse_args()

t0 = time.perf_counter()
model, processor = load(a.model, load_4bit=not a.no_4bit)
print(f"Modèle chargé en {time.perf_counter() - t0:.0f} s")

TESTS = [
    ("1. Texte seul", "Que signifie MPIO dans un SAN ? Réponds en une phrase.", None),
    ("2. Schéma FIG-02", "Décris ce schéma : quels éléments et quelles connexions vois-tu ?",
     "data/processed/images/SAN-MAN-001_p3_img1.png"),
    ("3. Image ambiguë (FIG-04)", "Le voyant orange est allumé : quelle est la cause ?",
     "data/processed/images/SAN-MAN-001_p5_img1.png"),
]
for name, question, image in TESTS:
    torch.cuda.reset_peak_memory_stats()
    t = time.perf_counter()
    answer = ask(model, processor, question, image)
    print(f"\n=== {name} ({time.perf_counter() - t:.1f} s, "
          f"VRAM max {torch.cuda.max_memory_allocated() / 1e9:.1f} Go) ===\n{answer}")