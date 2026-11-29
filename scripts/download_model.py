"""Скачивание весов CLIP в models/clip-vit-base-patch32.

Нужен интернет к huggingface.co (иногда только через VPN).
Запуск: python scripts/download_model.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "models" / "clip-vit-base-patch32"
REPO = "openai/clip-vit-base-patch32"


def main() -> int:
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("Нет huggingface_hub. Установите: pip install transformers")
        return 1

    TARGET.mkdir(parents=True, exist_ok=True)
    print(f"Скачиваем {REPO} -> {TARGET}")
    try:
        snapshot_download(
            repo_id=REPO,
            local_dir=str(TARGET),
            allow_patterns=[
                "config.json", "preprocessor_config.json", "tokenizer.json",
                "tokenizer_config.json", "special_tokens_map.json", "vocab.json",
                "pytorch_model.bin",
            ],
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Не удалось скачать: {exc}")
        print("Скорее всего нужен VPN (huggingface.co CDN блокируется).")
        return 1
    print("Готово! Перезапустите приложение.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
