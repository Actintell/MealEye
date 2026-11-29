"""Простые домашние комбо-блюда «основа + гарнир» с расчётом КБЖУ.

В датасете povarenok почти нет блюд вида «курица с гречкой» (проверено: 0),
поэтому добавляем небольшой набор типовых сочетаний. КБЖУ считаем по
справочным значениям на 100 г (усреднённые таблицы, готовый вес).

Результат: data/ru_combos.csv, импортируется scripts/import_ru_recipes.py
с source='combo'.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "ru_combos.csv"
PRODUCTS = ROOT / "data" / "products.csv"

# ккал, белки, жиры, углеводы на 100 г (готовый продукт)
NUTRITION: dict[str, tuple[float, float, float, float]] = {
    "egg": (143, 12.6, 9.5, 0.7),
    "milk": (60, 3.2, 3.2, 4.7),
    "cheese": (350, 25, 27, 0),
    "butter": (717, 0.8, 81, 0.7),
    "fresh_herbs": (30, 3, 0.5, 5),
    "tomato": (18, 0.9, 0.2, 3.9),
    "bell_pepper": (27, 1, 0.3, 5.3),
    "vegetable_oil": (884, 0, 100, 0),
    "buckwheat": (110, 4, 1, 21),
    "cottage_cheese": (121, 17, 5, 1.8),
    "semolina": (333, 10.3, 1, 73),
    "sugar": (387, 0, 0, 100),
    "sour_cream": (206, 2.8, 20, 3.2),
    "flour": (364, 10.3, 1, 76),
    "chicken_breast": (165, 31, 3.6, 0),
    "onion": (40, 1.1, 0.1, 9.3),
    "carrot": (41, 0.9, 0.2, 9.6),
    "ground_chicken": (143, 17.4, 8.1, 0),
    "bread": (265, 9, 3.2, 49),
    "rice": (130, 2.7, 0.3, 28),
    "potato": (87, 2, 0.1, 20),
    "banana": (89, 1.1, 0.3, 22.8),
    "cucumber": (15, 0.7, 0.1, 3.6),
    "kefir": (41, 3, 1, 4),
    "champignon": (27, 4.3, 1, 0.1),
    "honey": (304, 0.3, 0, 82),
    "turkey_breast": (104, 17.3, 1.5, 0),
    "pork": (242, 27, 14, 0),
    "beef": (250, 26, 15, 0),
    "pasta": (131, 5, 1.1, 25),
    "fish": (90, 18, 1.5, 0),
    "ground_meat": (200, 17, 14, 0),
    "broccoli": (34, 2.8, 0.4, 7),
    "ham": (145, 21, 6, 1.5),
    "berries": (45, 1, 0.3, 10),
    "yogurt": (60, 4, 3, 5),
    "nut": (600, 20, 55, 10),
    "apple": (52, 0.3, 0.2, 14),
    "banana": (89, 1.1, 0.3, 22.8),
    "pear": (57, 0.4, 0.1, 15),
    "dried_apricot": (241, 3.4, 0.5, 63),
    "cinnamon": (247, 4, 1.2, 81),
    "carrot": (41, 0.9, 0.2, 9.6),
    "cucumber": (15, 0.7, 0.1, 3.6),
}

# (название, слот, {canonical: граммы})
COMBOS: list[tuple[str, str, dict[str, float]]] = [
    ("Омлет с сыром и зеленью", "breakfast",
     {"egg": 110, "milk": 40, "cheese": 30, "butter": 5, "fresh_herbs": 5}),
    ("Омлет с овощами", "breakfast",
     {"egg": 110, "milk": 40, "tomato": 80, "bell_pepper": 60, "vegetable_oil": 5}),
    ("Гречка с яйцом и маслом", "breakfast",
     {"buckwheat": 200, "egg": 55, "butter": 5}),
    ("Сырники", "breakfast",
     {"cottage_cheese": 200, "egg": 55, "flour": 30, "sugar": 10, "vegetable_oil": 5}),
    ("Творожная запеканка", "breakfast",
     {"cottage_cheese": 200, "egg": 55, "semolina": 20, "sugar": 15, "sour_cream": 30}),
    ("Куриная грудка с гречкой", "dinner",
     {"chicken_breast": 180, "buckwheat": 200, "butter": 5, "onion": 40}),
    ("Куриные отбивные с гречкой", "dinner",
     {"chicken_breast": 180, "egg": 30, "flour": 20, "buckwheat": 200,
      "vegetable_oil": 8}),
    ("Куриные котлеты с гречкой", "dinner",
     {"ground_chicken": 180, "egg": 30, "bread": 20, "onion": 30, "buckwheat": 200}),
    ("Курица с рисом и овощами", "lunch",
     {"chicken_breast": 180, "rice": 180, "carrot": 50, "onion": 40,
      "vegetable_oil": 8}),
    ("Курица с картофелем", "dinner",
     {"chicken_breast": 180, "potato": 250, "onion": 40, "vegetable_oil": 8}),
    ("Гречка с курицей и грибами", "dinner",
     {"chicken_breast": 150, "buckwheat": 180, "champignon": 100, "onion": 40,
      "vegetable_oil": 8}),
    ("Омлет с курицей и овощами", "lunch",
     {"egg": 110, "chicken_breast": 120, "tomato": 80, "bell_pepper": 60,
      "vegetable_oil": 5}),
    ("Творог с бананом", "snack",
     {"cottage_cheese": 150, "banana": 100, "honey": 10}),
    ("Яйца с овощами", "snack",
     {"egg": 110, "cucumber": 100, "tomato": 100, "sour_cream": 20}),
    ("Гречка с кефиром", "snack",
     {"buckwheat": 150, "kefir": 200}),
    ("Индейка с гречкой", "dinner",
     {"turkey_breast": 180, "buckwheat": 200, "onion": 40, "vegetable_oil": 5}),
    ("Свинина с гречкой", "dinner",
     {"pork": 160, "buckwheat": 200, "onion": 40, "vegetable_oil": 5}),
    ("Говядина с картофелем", "dinner",
     {"beef": 160, "potato": 250, "onion": 40, "vegetable_oil": 8}),
    ("Куриная грудка с макаронами", "lunch",
     {"chicken_breast": 180, "pasta": 200, "butter": 5}),
    ("Рыба с рисом и овощами", "lunch",
     {"fish": 180, "rice": 180, "carrot": 50, "onion": 40, "vegetable_oil": 8}),
    ("Котлеты с картофельным пюре", "dinner",
     {"ground_meat": 180, "potato": 250, "milk": 50, "butter": 10, "egg": 30}),
    ("Куриное филе с овощами", "dinner",
     {"chicken_breast": 180, "broccoli": 150, "bell_pepper": 100, "vegetable_oil": 8}),
    ("Омлет с ветчиной и сыром", "breakfast",
     {"egg": 110, "ham": 60, "cheese": 30, "milk": 40}),
    ("Творог с ягодами", "snack",
     {"cottage_cheese": 150, "berries": 100, "honey": 10}),
    ("Йогурт с орехами", "snack",
     {"yogurt": 200, "nut": 30, "honey": 10}),
    ("Яблоко с корицей", "snack",
     {"apple": 150, "cinnamon": 1}),
    ("Банан с орехами", "snack",
     {"banana": 120, "nut": 20}),
    ("Йогурт с ягодами", "snack",
     {"yogurt": 150, "berries": 80}),
    ("Орехи с курагой", "snack",
     {"nut": 25, "dried_apricot": 40}),
    ("Морковь и огурец", "snack",
     {"carrot": 100, "cucumber": 100}),
    ("Творог с грушей", "snack",
     {"cottage_cheese": 150, "pear": 120}),
]


def main() -> int:
    with PRODUCTS.open(encoding="utf-8") as fh:
        products = {row["canonical_id"] for row in csv.DictReader(fh)}

    unknown = {
        item for _, _, ings in COMBOS for item in ings if item not in products
    }
    if unknown:
        raise SystemExit(f"нет в products.csv: {sorted(unknown)}")

    rows = []
    for name, category, ingredients in COMBOS:
        weight = sum(ingredients.values())
        kcal = sum(grams * NUTRITION[c][0] / 100 for c, grams in ingredients.items())
        protein = sum(grams * NUTRITION[c][1] / 100 for c, grams in ingredients.items())
        fat = sum(grams * NUTRITION[c][2] / 100 for c, grams in ingredients.items())
        carbs = sum(grams * NUTRITION[c][3] / 100 for c, grams in ingredients.items())
        rows.append({
            "name": name,
            "category": category,
            "kcal100": round(kcal / weight * 100, 1),
            "protein100": round(protein / weight * 100, 1),
            "fat100": round(fat / weight * 100, 1),
            "carb100": round(carbs / weight * 100, 1),
            "kcal_serving": round(kcal, 1),
            "protein_serving": round(protein, 1),
            "fat_serving": round(fat, 1),
            "carb_serving": round(carbs, 1),
            "servings": 1,
            "weight_g": round(weight, 1),
            "ingredients_json": json.dumps(
                [{"name": c, "count": f"{g:g} г"} for c, g in ingredients.items()],
                ensure_ascii=False,
            ),
            "tags": "домашнее",
            "source_url": "",
        })

    fields = list(rows[0])
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print(f"готово комбо: {len(rows)} -> {OUT.name}")
    for row in rows[:5]:
        print(f"  {row['name']}: {row['kcal_serving']} ккал, "
              f"{row['protein_serving']} Б / {row['fat_serving']} Ж / {row['carb_serving']} У")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
