"""Импорт отобранных рецептов в Supabase.

1. Переводит названия блюд (кэш общий с build_glossary.py).
2. Собирает строки: канонические ингредиенты + детализацию в граммах.
3. Пишет data/recipes_ru.csv и заливает в таблицу recipes.

Нужен секретный ключ (обходит RLS), только локально:

    [admin]
    SUPABASE_SECRET_KEY = "sb_secret_..."

Запуск:

    .venv\\Scripts\\python.exe scripts\\import_recipes.py --dry-run   # только CSV
    .venv\\Scripts\\python.exe scripts\\import_recipes.py            # CSV + Supabase
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tomllib
from pathlib import Path

from supabase import create_client

from build_glossary import translate

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "recipes_seed.csv"
GLOSSARY = ROOT / "data" / "glossary_en_ru.csv"
PRODUCTS = ROOT / "data" / "products.csv"
OUT = ROOT / "data" / "recipes_ru.csv"
SECRETS = ROOT / ".streamlit" / "secrets.toml"

SOURCE = "datahiveai/recipes-with-nutrition"


def admin_credentials() -> tuple[str, str]:
    data = tomllib.loads(SECRETS.read_text(encoding="utf-8"))
    url = data.get("connections", {}).get("supabase", {}).get("SUPABASE_URL", "")
    key = data.get("admin", {}).get("SUPABASE_SECRET_KEY", "")
    if not url or not key:
        sys.exit(
            "Нужен секретный ключ для импорта.\n"
            "Добавь в .streamlit/secrets.toml:\n\n"
            '[admin]\nSUPABASE_SECRET_KEY = "sb_secret_..."\n'
        )
    return url, key


def clean_name(text: str) -> str:
    """Нормализует регистр переведённого названия."""
    text = text.strip()
    return text[:1].upper() + text[1:]


EN_PREFIX = re.compile(
    r"^(recipe for|recipe:|recipes for|recipes:|easy|best|simple|homemade|"
    r"quick|classic|the best|our best|ultimate)\s+",
    re.IGNORECASE,
)


EN_SUFFIX = re.compile(r"\s+(recipe|recipes)$", re.IGNORECASE)


def clean_en_name(text: str) -> str:
    """Убирает служебные префиксы и суффиксы до перевода (падеж остаётся именительным)."""
    previous = None
    while previous != text:
        previous = text
        text = EN_PREFIX.sub("", text).strip()
        text = EN_SUFFIX.sub("", text).strip()
    return text


def build_rows() -> list[dict]:
    seed = list(csv.DictReader(SEED.open(encoding="utf-8")))
    glossary = {
        row["raw_en"].lower().strip(): row["canonical_id"]
        for row in csv.DictReader(GLOSSARY.open(encoding="utf-8"))
    }
    products = {
        row["canonical_id"]: row["display_ru"]
        for row in csv.DictReader(PRODUCTS.open(encoding="utf-8"))
    }

    names_src = {row["name_en"]: clean_en_name(row["name_en"]) for row in seed}
    names = translate(sorted(set(names_src.values())))

    rows = []
    for row in seed:
        canonical: list[str] = []
        detail = []
        for item in json.loads(row["ingredients_json"]):
            raw = item["food"].lower().strip()
            cid = glossary.get(raw, raw)
            if cid not in canonical:
                canonical.append(cid)
            detail.append(
                {
                    "canonical": cid,
                    "display_ru": products.get(cid, raw),
                    "amount_g": round(float(item["weight"]), 1),
                    "raw_en": item["food"],
                }
            )

        rows.append(
            {
                "name": clean_name(names.get(names_src[row["name_en"]], row["name_en"])),
                "name_en": row["name_en"],
                "category": row["category"],
                "ingredients": canonical,
                "ingredients_detail": detail,
                "calories": float(row["calories"]),
                "protein": float(row["protein"]),
                "fat": float(row["fat"]),
                "carbs": float(row["carbs"]),
                "servings": float(row["servings"]),
                "total_weight_g": float(row["total_weight_g"]),
                "kcal_per_100g": float(row["kcal_per_100g"]),
                "source": SOURCE,
                "source_url": row["source_url"],
            }
        )
    return rows


def write_csv(rows: list[dict]) -> None:
    fields = ["name", "name_en", "category", "calories", "protein", "fat", "carbs",
              "servings", "total_weight_g", "kcal_per_100g", "source", "source_url"]
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="только CSV, без Supabase")
    args = parser.parse_args()

    rows = build_rows()
    write_csv(rows)
    print(f"Подготовлено рецептов: {len(rows)} -> {OUT.name}")

    if args.dry_run:
        for row in rows[:5]:
            print(f"  {row['name']} | {row['calories']} ккал/порция | "
                  f"{row['kcal_per_100g']} ккал/100 г | {row['category']}")
        return 0

    url, key = admin_credentials()
    client = create_client(url, key)

    for start in range(0, len(rows), 200):
        chunk = rows[start:start + 200]
        client.table("recipes").upsert(chunk, on_conflict="name_en,source").execute()
        print(f"  загружено {min(start + 200, len(rows))}/{len(rows)}")

    print("Импорт завершён.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
