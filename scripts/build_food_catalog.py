"""Каталог блюд для распознавания по фото и ручного поиска.

Берём рецепты из Supabase, переводим названия на английский (для CLIP-промптов)
и сохраняем data/food_catalog.csv: name_ru, name_en, kcal100, Б/Ж/У на 100 г.
"""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import requests
import tomllib
from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "food_catalog.csv"
CACHE = ROOT / "data" / "food_translation_cache.json"
URL = "https://translate.googleapis.com/translate_a/single"


def load_cache() -> dict[str, str]:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


def translate(texts: list[str], cache: dict[str, str]) -> dict[str, str]:
    """ru → en батчами по 20 строк."""
    missing = [t for t in texts if t not in cache]
    for start in range(0, len(missing), 20):
        batch = missing[start:start + 20]
        params = {"client": "gtx", "sl": "ru", "tl": "en", "dt": "t", "q": "\n".join(batch)}
        for attempt in range(4):
            try:
                response = requests.get(URL, params=params, timeout=30)
                response.raise_for_status()
                translated = "".join(seg[0] for seg in response.json()[0]).split("\n")
                if len(translated) == len(batch):
                    for source, target in zip(batch, translated):
                        cache[source] = target.strip()
                    break
            except Exception:  # noqa: BLE001
                time.sleep(2 * (attempt + 1))
        else:
            for source in batch:
                cache.setdefault(source, source)
        time.sleep(0.35)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return {t: cache.get(t, t) for t in texts}


def main() -> int:
    secrets = tomllib.loads((ROOT / ".streamlit" / "secrets.toml").read_text(encoding="utf-8"))
    cfg = secrets["connections"]["supabase"]
    client = create_client(cfg["SUPABASE_URL"], cfg["SUPABASE_PUBLISHABLE_KEY"])

    rows = []
    for start in range(0, 2000, 1000):
        page = client.table("recipes").select(
            "name,category,kcal_per_100g,calories,protein,fat,carbs,servings,total_weight_g"
        ).range(start, start + 999).execute().data
        rows.extend(page)
        if len(page) < 1000:
            break

    catalog = []
    for row in rows:
        name = (row.get("name") or "").strip()
        kcal = float(row.get("kcal_per_100g") or 0)
        weight = float(row.get("total_weight_g") or 0)
        servings = float(row.get("servings") or 1)
        portion = weight / servings if servings else 0
        if not name or not 25 <= kcal <= 650 or portion <= 0:
            continue
        factor = 100 / portion
        catalog.append({
            "name_ru": name,
            "kcal100": round(kcal, 1),
            "protein100": round(float(row.get("protein") or 0) * factor, 1),
            "fat100": round(float(row.get("fat") or 0) * factor, 1),
            "carbs100": round(float(row.get("carbs") or 0) * factor, 1),
            "category": row.get("category"),
        })

    cache = load_cache()
    names = translate([row["name_ru"] for row in catalog], cache)
    for row in catalog:
        row["name_en"] = names[row["name_ru"]]

    fields = ["name_ru", "name_en", "kcal100", "protein100", "fat100", "carbs100", "category"]
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(catalog)

    print(f"готово блюд: {len(catalog)} -> {OUT.name}")
    for row in catalog[:5]:
        print(f"  {row['name_ru']} -> {row['name_en']} | {row['kcal100']} ккал/100 г")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
