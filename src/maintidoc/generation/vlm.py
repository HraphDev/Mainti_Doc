"""Chargement et appel du modèle vision-langage Qwen2.5-VL (4 bits)."""
from __future__ import annotations

import torch
from PIL import Image
from qwen_vl_utils import process_vision_info
from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration

MAX_PIXELS = 768 * 28 * 28  # borne la taille des images (et donc la mémoire GPU)


def load(model_id: str, load_4bit: bool = True):
    quant = BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True,
    ) if load_4bit else None
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        model_id, torch_dtype=torch.bfloat16, quantization_config=quant, device_map="auto")
    processor = AutoProcessor.from_pretrained(model_id, min_pixels=64 * 28 * 28, max_pixels=MAX_PIXELS)
    return model, processor


def ask(model, processor, question: str, image_path: str | None = None,
        system: str | None = None, max_new_tokens: int = 300) -> str:
    """Appel déterministe (pas d'échantillonnage) : même entrée, même sortie."""
    content = []
    if image_path:
        content.append({"type": "image", "image": Image.open(image_path).convert("RGB")})
    content.append({"type": "text", "text": question})
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": content}]

    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    images, videos = process_vision_info(messages)
    inputs = processor(text=[text], images=images, videos=videos, padding=True,
                       return_tensors="pt").to(model.device)
    with torch.no_grad():
        out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
    return processor.batch_decode(out[:, inputs.input_ids.shape[1]:], skip_special_tokens=True)[0].strip()