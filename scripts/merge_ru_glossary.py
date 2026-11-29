"""Добавляет русские продукты из data/ru_glossary.csv в data/products.csv.

Существующие canonical_id не трогаем (только проверяем). Для новых создаём
строку: display_ru — русское название, категория и staple — из таблиц ниже.
"""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCTS = ROOT / "data" / "products.csv"
GLOSSARY = ROOT / "data" / "ru_glossary.csv"

CATEGORY = {
    "fresh_herbs": "овощи", "champignon": "овощи", "ground_meat": "мясо",
    "seasoning": "специи", "vanilla_sugar": "специи", "semolina": "крупы",
    "walnut": "прочее", "crouton": "крупы", "chicken_leg": "мясо",
    "fish_fillet": "рыба", "crab_stick": "рыба", "green_pea": "овощи",
    "nut": "прочее", "buckwheat": "крупы", "chili_pepper": "специи",
    "squid": "рыба", "yeast": "прочее", "egg_white": "яйца",
    "processed_cheese": "молочное", "curry_powder": "специи", "paprika": "специи",
    "canned_fish": "рыба", "oats": "крупы", "sesame": "специи", "pasta": "крупы",
    "prune": "фрукты", "green_olive": "прочее", "yogurt": "молочное",
    "pancake": "крупы", "ham": "мясо", "jam": "прочее", "gelatin": "прочее",
    "chicken_liver": "мясо", "starch": "прочее", "ghee": "масла и соусы",
    "cherry_tomato": "овощи", "bouillon_cube": "специи", "pickled_cucumber": "овощи",
    "pineapple": "фрукты", "strawberry": "фрукты", "trout": "рыба",
    "cookie": "прочее", "condensed_milk": "молочное", "nutmeg": "специи",
    "oregano": "специи", "red_caviar": "рыба", "almond": "прочее",
    "grape": "фрукты", "dried_fruit": "фрукты", "turmeric": "специи",
    "celery": "овощи", "radish": "овощи", "heart": "мясо", "lard": "мясо",
    "chicken_wing": "мясо", "leek": "овощи", "noodle": "крупы", "meat": "мясо",
    "rosemary": "специи", "bun": "крупы", "kiwi": "фрукты", "ice_cream": "молочное",
    "mint": "специи", "dark_chocolate": "прочее", "wheat_groats": "крупы",
    "peach": "фрукты", "millet": "крупы", "milk_chocolate": "прочее",
    "puff_pastry": "крупы", "coconut_flake": "прочее", "beef_liver": "мясо",
    "cognac": "прочее", "pork_ribs": "мясо", "clove": "специи",
    "tomato_juice": "овощи", "veal": "мясо", "brisket": "мясо",
    "caraway_seed": "специи", "allspice": "специи", "white_pepper": "специи",
    "sauerkraut": "овощи", "red_onion": "овощи", "seafood": "рыба",
    "seaweed": "овощи", "salmon": "рыба", "tuna": "рыба", "herring": "рыба",
    "sauce": "масла и соусы", "feta": "молочное", "horseradish": "овощи",
    "chicken_thigh": "мясо", "cumin": "специи", "saffron": "специи",
    "lamb": "мясо", "chicken_drumstick": "мясо", "yeast_dough": "крупы",
    "soured_milk": "молочное", "pear": "фрукты", "juice": "прочее",
    "cherry": "фрукты", "jelly": "прочее", "blackberry": "фрукты",
    "raspberry": "фрукты", "pudding": "молочное", "plum": "фрукты",
    "marzipan": "прочее", "food_coloring": "специи", "candy": "прочее",
    "white_chocolate": "прочее", "berries": "фрукты", "buttermilk": "молочное",
    "chicken_gizzard": "мясо", "savory": "специи", "vegetables": "овощи",
    "sorrel": "овощи", "wheat": "крупы", "pea": "овощи", "vodka": "прочее",
    "nettle": "овощи", "orange_zest": "фрукты", "brandy": "прочее",
    "napa_cabbage": "овощи", "pumpkin_seed": "прочее", "adjika": "масла и соусы",
    "fennel": "овощи", "cornmeal": "крупы", "kohlrabi": "овощи",
    "lentil": "крупы", "thyme": "специи", "lavash": "крупы",
    "mackerel": "рыба", "octopus": "рыба", "wild_garlic": "овощи",
    "beef_tongue": "мясо", "quail_egg": "яйца", "turkey_breast": "мясо",
    "cutlet": "мясо", "rye_flour": "крупы", "cranberry": "фрукты",
    "eggplant": "овощи", "dried_apricot": "фрукты", "dumpling": "прочее",
    "kvass": "прочее", "sage": "специи", "red_wine": "прочее",
    "tarragon": "специи", "red_currant": "фрукты", "halibut": "рыба",
    "pollock": "рыба", "parsnip": "овощи", "brine": "специи", "lime": "фрукты",
    "parmesan": "молочное", "broccoli": "овощи", "mozzarella": "молочное",
    "buckwheat_flour": "крупы", "flatbread": "крупы", "seeds": "прочее",
    "corn_flakes": "крупы", "pumpkin_seed_oil": "масла и соусы",
    "citric_acid": "специи",
}

STAPLE = {
    "seasoning", "vanilla_sugar", "yeast", "curry_powder", "paprika", "sesame",
    "gelatin", "starch", "bouillon_cube", "nutmeg", "oregano", "turmeric",
    "rosemary", "mint", "clove", "caraway_seed", "allspice", "white_pepper",
    "cumin", "saffron", "food_coloring", "savory", "thyme", "sage", "brine",
    "citric_acid",
}

PARENT = {
    "champignon": "mushroom", "chicken_leg": "chicken", "fish_fillet": "fish",
    "processed_cheese": "cheese", "canned_fish": "fish", "chicken_liver": "chicken",
    "trout": "fish", "beef_liver": "beef", "pork_ribs": "pork", "red_onion": "onion",
    "salmon": "fish", "tuna": "fish", "herring": "fish", "chicken_thigh": "chicken",
    "chicken_drumstick": "chicken", "chicken_gizzard": "chicken", "mackerel": "fish",
    "beef_tongue": "beef", "quail_egg": "egg", "turkey_breast": "turkey",
    "halibut": "fish", "pollock": "fish", "parmesan": "cheese",
    "mozzarella": "cheese",
}


def main() -> int:
    with PRODUCTS.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    known = {r["canonical_id"] for r in rows}

    added = 0
    missing_parent = 0
    with GLOSSARY.open(encoding="utf-8") as fh:
        for entry in csv.DictReader(fh):
            canonical = entry["canonical_id"].strip()
            ru_name = entry["name"].strip()
            if canonical in known:
                continue
            parent = PARENT.get(canonical, "")
            if parent and parent not in known:
                missing_parent += 1
                parent = ""
            rows.append({
                "canonical_id": canonical,
                "en": canonical.replace("_", " "),
                "display_ru": ru_name.capitalize(),
                "category": CATEGORY.get(canonical, "прочее"),
                "staple": "да" if canonical in STAPLE else "",
                "parent_id": parent,
            })
            known.add(canonical)
            added += 1

    rows.sort(key=lambda r: r["canonical_id"])
    with PRODUCTS.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["canonical_id", "en", "display_ru", "category", "staple", "parent_id"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"добавлено продуктов: {added}, всего: {len(rows)}, без родителя: {missing_parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
