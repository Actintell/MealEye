"""Загрузка русских рецептов с КБЖУ из датасета d0rj/povarenok_recipes_detail.

Датасет собран с povarenok.ru: название, ингредиенты с количеством, порции,
КБЖУ на 100 г / на порцию / на всё блюдо. Скачиваем через datasets-server
(прямой parquet с CDN Hugging Face блокируется сетью).

Каждая страница по 100 строк сохраняется отдельным файлом
`data/raw/ru_parts/<offset>.jsonl` — загрузку можно прервать и продолжить.
"""

from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
PARTS = ROOT / "data" / "raw" / "ru_parts"
DATASET = "d0rj/povarenok_recipes_detail"
BASE = "https://datasets-server.huggingface.co/rows"
PAGE = 100
TOTAL_ROWS = 154_158
WORKERS = 8
RETRIES = 3


def parse_int(value: object) -> int | None:
    if value is None:
        return None
    match = re.search(r"\d+", str(value))
    return int(match.group()) if match else None


def compact(row: dict) -> dict | None:
    """Оставляем только нужные поля и сразу считаем вес блюда."""
    nae = row.get("nae_value") or {}
    per100 = nae.get("100 г блюда") or {}
    total = nae.get("Готового блюда") or {}
    serving = nae.get("Порции") or {}

    kcal100 = per100.get("kcal")
    kcal_total = total.get("kcal")
    if not kcal100 or not kcal_total:
        return None

    weight = round(kcal_total / kcal100 * 100, 1) if kcal100 else None
    return {
        "title": (row.get("title") or "").strip(),
        "url": row.get("page_url"),
        "kcal100": round(float(kcal100), 1),
        "protein100": round(float(per100.get("protein") or 0), 1),
        "fat100": round(float(per100.get("fats") or 0), 1),
        "carb100": round(float(per100.get("carb") or 0), 1),
        "kcal_total": round(float(kcal_total), 1),
        "kcal_serving": round(float(serving.get("kcal") or 0), 1),
        "protein_serving": round(float(serving.get("protein") or 0), 1),
        "fat_serving": round(float(serving.get("fats") or 0), 1),
        "carb_serving": round(float(serving.get("carb") or 0), 1),
        "servings": parse_int(row.get("portions_count")),
        "weight_g": weight,
        "ingredients": [
            {"name": (i.get("name") or "").strip(), "count": i.get("count")}
            for i in (row.get("ingredients") or [])
            if i.get("name")
        ],
        "kroshki": row.get("kroshki") or [],
        "tags": row.get("tags") or [],
        "purposes": row.get("purposes") or [],
    }


def fetch_page(session: requests.Session, offset: int) -> list[dict]:
    url = (
        f"{BASE}?dataset={DATASET}&config=default&split=train"
        f"&offset={offset}&length={PAGE}"
    )
    for attempt in range(1, RETRIES + 1):
        try:
            response = session.get(url, timeout=60)
            response.raise_for_status()
            rows = response.json().get("rows") or []
            return [c for c in (compact(item["row"]) for item in rows) if c]
        except Exception as exc:  # noqa: BLE001
            if attempt == RETRIES:
                raise
            print(f"  offset {offset}: попытка {attempt} не удалась ({exc})", flush=True)
    return []


def main() -> int:
    PARTS.mkdir(parents=True, exist_ok=True)
    offsets = list(range(0, TOTAL_ROWS, PAGE))
    todo = [o for o in offsets if not (PARTS / f"{o}.jsonl").exists()]
    print(f"всего страниц: {len(offsets)}, осталось: {len(todo)}", flush=True)
    if not todo:
        return 0

    session = requests.Session()
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(fetch_page, session, o): o for o in todo}
        for future in as_completed(futures):
            offset = futures[future]
            try:
                rows = future.result()
            except Exception as exc:  # noqa: BLE001
                print(f"  страница {offset} пропущена: {exc}", flush=True)
                continue
            with (PARTS / f"{offset}.jsonl").open("w", encoding="utf-8") as fh:
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            done += 1
            if done % 50 == 0:
                print(f"  страниц: {done}/{len(todo)}", flush=True)

    print(f"готово: скачано {done} страниц в {PARTS}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
