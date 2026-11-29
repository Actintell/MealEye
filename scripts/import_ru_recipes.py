"""Импорт русских блюд (povarenok) в Supabase.

Читает data/ru_recipes_seed.csv, переводит ингредиенты в canonical_id
по data/ru_glossary.csv и делает upsert в таблицу recipes
(source='povarenok', уникальность по name_en+source).
"""

from __future__ import annotations

import argparse
import csv
import json
import tomllib
from pathlib import Path

from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "ru_recipes_seed.csv"
COMBOS = ROOT / "data" / "ru_combos.csv"
GLOSSARY = ROOT / "data" / "ru_glossary.csv"
PRODUCTS = ROOT / "data" / "products.csv"
SOURCE = "povarenok"

# Уточняем название по составу: на сайте оба салата называются просто «Оливье».
TITLE_OVERRIDES = {
    ('Салат "Оливье"', 101.6): 'Салат "Оливье" с курицей',
    ('Салат "Оливье" по-новому', 96.9): 'Салат "Оливье" с колбасой',
}


def admin_credentials() -> tuple[str, str]:
    secrets = tomllib.loads((ROOT / ".streamlit" / "secrets.toml").read_text(encoding="utf-8"))
    return (
        secrets["connections"]["supabase"]["SUPABASE_URL"],
        secrets["admin"]["SUPABASE_SECRET_KEY"],
    )


def load_products() -> dict[str, str]:
    with PRODUCTS.open(encoding="utf-8") as fh:
        return {r["canonical_id"]: r["display_ru"] for r in csv.DictReader(fh)}


def build_rows() -> tuple[list[dict], list[str]]:
    with GLOSSARY.open(encoding="utf-8") as fh:
        glossary = {r["name"].strip().lower(): r["canonical_id"] for r in csv.DictReader(fh)}
    products = load_products()

    rows: list[dict] = []
    unmapped: set[str] = set()
    with SEED.open(encoding="utf-8") as fh:
        for item in csv.DictReader(fh):
            canonical: list[str] = []
            detail: list[dict] = []
            for ing in json.loads(item["ingredients_json"]):
                raw = (ing.get("name") or "").strip()
                if not raw:
                    continue
                cid = glossary.get(raw.lower())
                if cid is None:
                    unmapped.add(raw.lower())
                    continue
                if cid not in canonical:
                    canonical.append(cid)
                detail.append({
                    "canonical": cid,
                    "display_ru": products.get(cid, raw),
                    "amount_raw": ing.get("count"),
                    "raw_ru": raw,
                })

            if len(canonical) < 2:
                continue
            name = item["name"].strip()
            name = TITLE_OVERRIDES.get((name, float(item["kcal100"])), name)
            rows.append({
                "name": name,
                "name_en": name,
                "category": item["category"],
                "ingredients": canonical,
                "ingredients_detail": detail,
                "calories": float(item["kcal_serving"]),
                "protein": float(item["protein_serving"]),
                "fat": float(item["fat_serving"]),
                "carbs": float(item["carb_serving"]),
                "servings": float(item["servings"] or 1),
                "total_weight_g": float(item["weight_g"] or 0),
                "kcal_per_100g": float(item["kcal100"]),
                "source": SOURCE,
                "source_url": item["source_url"],
            })

    rows.extend(build_combo_rows(products))
    return rows, sorted(unmapped)


def build_combo_rows(products: dict[str, str]) -> list[dict]:
    """Комбо-блюда «основа + гарнир» из data/ru_combos.csv."""
    if not COMBOS.exists():
        return []
    rows: list[dict] = []
    with COMBOS.open(encoding="utf-8") as fh:
        for item in csv.DictReader(fh):
            details = json.loads(item["ingredients_json"])
            canonical = [d["name"] for d in details]
            rows.append({
                "name": item["name"].strip(),
                "name_en": item["name"].strip(),
                "category": item["category"],
                "ingredients": canonical,
                "ingredients_detail": [
                    {"canonical": d["name"], "display_ru": products.get(d["name"], d["name"]),
                     "amount_raw": d.get("count"), "raw_ru": d["name"]}
                    for d in details
                ],
                "calories": float(item["kcal_serving"]),
                "protein": float(item["protein_serving"]),
                "fat": float(item["fat_serving"]),
                "carbs": float(item["carb_serving"]),
                "servings": float(item["servings"] or 1),
                "total_weight_g": float(item["weight_g"] or 0),
                "kcal_per_100g": float(item["kcal100"]),
                "source": "combo",
                "source_url": item.get("source_url") or "",
            })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    rows, unmapped = build_rows()
    print(f"готово рецептов: {len(rows)}")
    if unmapped:
        print(f"не переведено ингредиентов: {len(unmapped)} -> {unmapped[:15]}")

    if args.dry_run:
        for row in rows[:5]:
            print(f"  {row['name']} | {row['category']} | {row['calories']} ккал/порция | "
                  f"{row['kcal_per_100g']} ккал/100 г | {len(row['ingredients'])} ингр.")
        return 0

    url, key = admin_credentials()
    client = create_client(url, key)
    for start in range(0, len(rows), 200):
        chunk = rows[start:start + 200]
        client.table("recipes").upsert(chunk, on_conflict="name_en,source").execute()
        print(f"  загружено {min(start + 200, len(rows))}/{len(rows)}")

    # Убираем из базы устаревшие povarenok-записи, которых нет в новом отборе.
    keep = {row["name_en"] for row in rows}
    existing = client.table("recipes").select("id,name_en").eq("source", SOURCE).limit(1000).execute().data
    stale = [r["id"] for r in existing if r["name_en"] not in keep]
    if stale:
        client.table("recipes").delete().in_("id", stale).execute()
        print(f"  удалено устаревших: {len(stale)}")

    print("Импорт завершён.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
