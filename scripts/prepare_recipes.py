"""Отбор рецептов из скачанных страниц в компактный CSV.

Вход:  data/raw/recipes_pages.jsonl
Выход: data/recipes_seed.csv  (английские названия, КБЖУ на порцию)

Критерии отбора:
  * 3–15 ингредиентов, у каждого известен вес в граммах;
  * сумма весов ингредиентов сходится с весом блюда (±30 %);
  * 2–12 порций, 150–900 ккал на порцию;
  * уникальные названия;
  * сбалансированное покрытие завтраков/обедов/ужинов/перекусов.

Запуск:

    .venv\\Scripts\\python.exe scripts\\prepare_recipes.py
"""

from __future__ import annotations

import csv
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "recipes_pages.jsonl"
OUT = ROOT / "data" / "recipes_seed.csv"

QUOTAS = {"breakfast": 180, "lunch": 240, "dinner": 240, "snack": 140}

EXCLUDED_DISH_TYPES = {"beverage", "drink", "cocktail", "sauce", "marinade", "condiment"}


def parse_json(value, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def pick_category(meal_types: list[str], dish_types: list[str], rng: random.Random) -> str | None:
    """Приводит теги датасета к одному из четырёх приёмов пищи."""
    meals = " ".join(meal_types).lower()
    dishes = " ".join(dish_types).lower()

    if "breakfast" in meals:
        return "breakfast"
    if "snack" in meals or "appetizer" in meals or "dessert" in dishes:
        return "snack"
    if "lunch" in meals and "dinner" in meals:
        return rng.choice(["lunch", "dinner"])
    if "lunch" in meals:
        return "lunch"
    if "dinner" in meals:
        return "dinner"
    return None


def is_valid(row: dict, ingredients: list[dict], nutrients: dict) -> bool:
    if not row.get("recipe_name") or not ingredients:
        return False
    if not 3 <= len(ingredients) <= 15:
        return False
    if any(float(item.get("weight") or 0) <= 0 for item in ingredients):
        return False

    total_weight = float(row.get("total_weight_g") or 0)
    if total_weight <= 0:
        return False
    weight_sum = sum(float(item["weight"]) for item in ingredients)
    if not 0.7 <= weight_sum / total_weight <= 1.3:
        return False

    servings = float(row.get("servings") or 0)
    if not 2 <= servings <= 12:
        return False

    calories = float(nutrients.get("ENERC_KCAL", {}).get("quantity") or 0)
    if not 150 <= calories / servings <= 900:
        return False

    dish_types = {t.lower() for t in parse_json(row.get("dish_type"), [])}
    return not dish_types & EXCLUDED_DISH_TYPES


def main() -> int:
    if not RAW.exists():
        raise SystemExit(f"Нет файла {RAW} — сначала запусти scripts/fetch_recipes.py")

    rng = random.Random(42)
    seen_names: set[str] = set()
    pools: dict[str, list[dict]] = {key: [] for key in QUOTAS}

    total = 0
    for line in RAW.open(encoding="utf-8"):
        total += 1
        row = json.loads(line)
        ingredients = parse_json(row.get("ingredients"), [])
        nutrients = parse_json(row.get("total_nutrients"), {})

        if not is_valid(row, ingredients, nutrients):
            continue

        name = " ".join(str(row["recipe_name"]).split())
        key = name.lower()
        if key in seen_names:
            continue

        category = pick_category(
            parse_json(row.get("meal_type"), []),
            parse_json(row.get("dish_type"), []),
            rng,
        )
        if category is None:
            continue

        seen_names.add(key)
        servings = float(row["servings"])
        pools[category].append(
            {
                "name_en": name,
                "category": category,
                "servings": servings,
                "calories": round(float(nutrients["ENERC_KCAL"]["quantity"]) / servings, 1),
                "protein": round(float(nutrients.get("PROCNT", {}).get("quantity") or 0) / servings, 1),
                "fat": round(float(nutrients.get("FAT", {}).get("quantity") or 0) / servings, 1),
                "carbs": round(float(nutrients.get("CHOCDF", {}).get("quantity") or 0) / servings, 1),
                "total_weight_g": round(float(row["total_weight_g"]), 1),
                "kcal_per_100g": round(
                    float(nutrients["ENERC_KCAL"]["quantity"])
                    / float(row["total_weight_g"])
                    * 100,
                    1,
                ),
                "ingredients_json": json.dumps(ingredients, ensure_ascii=False),
                "source": row.get("source") or "datahiveai/recipes-with-nutrition",
                "source_url": row.get("url") or "",
            }
        )

    selected: list[dict] = []
    for category, quota in QUOTAS.items():
        rng.shuffle(pools[category])
        selected.extend(pools[category][:quota])

    # Добираем недостающие категории из остатков других пулов.
    shortage = sum(QUOTAS.values()) - len(selected)
    if shortage > 0:
        leftovers = [item for category in QUOTAS for item in pools[category][QUOTAS[category]:]]
        rng.shuffle(leftovers)
        selected.extend(leftovers[:shortage])

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fields = list(selected[0].keys())
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(selected)

    print(f"Прочитано строк: {total}")
    print("Кандидатов по категориям:", {k: len(v) for k, v in pools.items()})
    print("Отобрано:", Counter(item["category"] for item in selected))
    print(f"Файл: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
