"""Загрузка рецептов из datahiveai/recipes-with-nutrition.

Прямая ссылка на CSV не работает (CDN Hugging Face блокируется сетью),
поэтому тянем данные порциями по 100 строк через публичный API
datasets-server и сохраняем в JSONL.

Запуск (из папки MealEye):

    .venv\\Scripts\\python.exe scripts\\fetch_recipes.py

Результат: data/raw/recipes_pages.jsonl (по одному рецепту на строку).
Скрипт можно запускать повторно — уже скачанные страницы пропускаются.
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import requests

DATASET = "datahiveai/recipes-with-nutrition"
API = "https://datasets-server.huggingface.co/filter"
TOTAL_ROWS = 39_447
PAGE = 100
TARGET_ROWS = 6_000

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "recipes_pages.jsonl"
STATE = ROOT / "data" / "raw" / "fetched_offsets.txt"


def fetch_page(offset: int) -> list[dict]:
    """Одна страница по 100 строк, с повторами при 503 (индекс грузится)."""
    params = {
        "dataset": DATASET,
        "config": "default",
        "split": "train",
        "where": '"calories">0',
        "offset": offset,
        "length": PAGE,
    }
    for attempt in range(6):
        try:
            response = requests.get(API, params=params, timeout=60)
        except requests.RequestException as exc:
            print(f"  сеть: {exc}; повтор {attempt + 1}/6", flush=True)
            time.sleep(5 * (attempt + 1))
            continue

        if response.status_code == 200:
            return [item["row"] for item in response.json()["rows"]]
        if response.status_code == 503:
            print("  индекс грузится, ждём…", flush=True)
            time.sleep(8 * (attempt + 1))
            continue

        response.raise_for_status()

    raise RuntimeError(f"не удалось получить страницу offset={offset}")


def load_done_offsets() -> set[int]:
    if not STATE.exists():
        return set()
    return {int(line) for line in STATE.read_text().split() if line.strip()}


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pages_needed = TARGET_ROWS // PAGE
    page_indexes = random.Random(42).sample(range(TOTAL_ROWS // PAGE), pages_needed)
    offsets = [idx * PAGE for idx in page_indexes]

    done = load_done_offsets()
    print(f"Страниц нужно: {len(offsets)}, уже скачано: {len(done)}", flush=True)

    with OUT.open("a", encoding="utf-8") as out, STATE.open("a", encoding="utf-8") as state:
        for number, offset in enumerate(offsets, start=1):
            if offset in done:
                continue
            try:
                rows = fetch_page(offset)
            except Exception as exc:  # noqa: BLE001
                print(f"[{number}/{len(offsets)}] offset={offset} ОШИБКА: {exc}", flush=True)
                continue

            for row in rows:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            state.write(f"{offset}\n")
            state.flush()

            print(
                f"[{number}/{len(offsets)}] offset={offset}: +{len(rows)} строк",
                flush=True,
            )
            time.sleep(0.3)

    total = sum(1 for _ in OUT.open(encoding="utf-8"))
    print(f"Готово: {total} строк в {OUT}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
