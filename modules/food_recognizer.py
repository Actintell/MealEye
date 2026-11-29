"""Zero-shot распознавание блюда по фото (CLIP).

Модель: openai/clip-vit-base-patch32, локальная папка models/clip-vit-base-patch32
(скачивается один раз scripts/download_model.py). Каталог блюд —
data/food_catalog.csv (названия RU + EN-промпты, ккал и БЖУ на 100 г).

Если модели нет — ModelNotAvailable, интерфейс показывает инструкцию
и ручной поиск по каталогу.
"""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "models" / "clip-vit-base-patch32"
CATALOG_CSV = ROOT / "data" / "food_catalog.csv"
EMBEDDINGS_NPZ = ROOT / "data" / "catalog_embeddings.npz"


class ModelNotAvailable(RuntimeError):
    """Веса CLIP не скачаны."""


def load_catalog() -> list[dict]:
    with CATALOG_CSV.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def model_ready() -> bool:
    return (MODEL_DIR / "config.json").exists()


def prompt_for(row: dict) -> str:
    return f"a photo of {row['name_en']}, a Russian dish"


@lru_cache(maxsize=1)
def _load_model():
    if not model_ready():
        raise ModelNotAvailable(
            "Модель CLIP не найдена. Скачайте её: python scripts/download_model.py"
        )
    from transformers import CLIPModel, CLIPProcessor

    model = CLIPModel.from_pretrained(str(MODEL_DIR), local_files_only=True)
    processor = CLIPProcessor.from_pretrained(str(MODEL_DIR), local_files_only=True)
    model.eval()
    return model, processor


def _normalize(array: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(array, axis=-1, keepdims=True)
    return array / np.clip(norms, 1e-9, None)


def _text_vectors(model, inputs) -> np.ndarray:
    """Текстовые эмбеддинги; поддержка transformers 4.x и 5.x."""
    if hasattr(model, "text_model") and hasattr(model, "text_projection"):
        out = model.text_model(**inputs)
        pooled = getattr(out, "pooler_output", None)
        if pooled is None:
            pooled = out.last_hidden_state[:, -1]
        return model.text_projection(pooled).cpu().numpy()
    features = model.get_text_features(**inputs)
    if hasattr(features, "cpu"):
        return features.cpu().numpy()
    raise RuntimeError("Не удалось получить текстовые эмбеддинги")


def _image_vector(model, inputs) -> np.ndarray:
    """Эмбеддинг картинки; поддержка transformers 4.x и 5.x."""
    if hasattr(model, "vision_model") and hasattr(model, "visual_projection"):
        out = model.vision_model(pixel_values=inputs["pixel_values"])
        pooled = getattr(out, "pooler_output", None)
        if pooled is None:
            pooled = out.last_hidden_state[:, 0]
        return model.visual_projection(pooled).cpu().numpy()
    features = model.get_image_features(**inputs)
    if hasattr(features, "cpu"):
        return features.cpu().numpy()
    raise RuntimeError("Не удалось получить эмбеддинг изображения")


@lru_cache(maxsize=1)
def _text_embeddings(catalog_mtime: float) -> np.ndarray:
    """Текстовые эмбеддинги каталога; кэш в npz, пересчёт при изменении CSV."""
    if EMBEDDINGS_NPZ.exists():
        data = np.load(EMBEDDINGS_NPZ)
        if str(data.get("mtime")) == str(catalog_mtime):
            return data["embeddings"]

    import torch

    model, processor = _load_model()
    catalog = load_catalog()
    prompts = [prompt_for(row) for row in catalog]
    vectors: list[np.ndarray] = []
    with torch.no_grad():
        for start in range(0, len(prompts), 64):
            batch = prompts[start:start + 64]
            inputs = processor(text=batch, return_tensors="pt", padding=True, truncation=True)
            vectors.append(_text_vectors(model, inputs))
    embeddings = _normalize(np.vstack(vectors).astype(np.float32))
    np.savez(EMBEDDINGS_NPZ, embeddings=embeddings, mtime=str(catalog_mtime))
    return embeddings


def recognize(image: Image.Image, top_k: int = 5) -> list[dict]:
    """Возвращает top-k блюд: name_ru, name_en, kcal100, score."""
    import torch

    model, processor = _load_model()
    catalog = load_catalog()
    embeddings = _text_embeddings(CATALOG_CSV.stat().st_mtime)

    with torch.no_grad():
        inputs = processor(images=image.convert("RGB"), return_tensors="pt")
        feature = _image_vector(model, inputs).astype(np.float32)
    feature = _normalize(feature)[0]

    scores = embeddings @ feature
    logits = scores * 100.0
    probabilities = np.exp(logits - logits.max())
    probabilities /= probabilities.sum()
    best = np.argsort(-scores)[:top_k]
    return [
        {
            "name_ru": catalog[i]["name_ru"],
            "name_en": catalog[i]["name_en"],
            "kcal100": float(catalog[i]["kcal100"]),
            "protein100": float(catalog[i]["protein100"]),
            "fat100": float(catalog[i]["fat100"]),
            "carbs100": float(catalog[i]["carbs100"]),
            "score": float(scores[i]),
            "confidence": float(probabilities[i]),
        }
        for i in best
    ]
