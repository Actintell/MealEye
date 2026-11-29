"""Аккуратные категории продуктов для списка покупок.

Многие продукты из povarenok попали в «прочее» — раскладываем их по полкам.
Запускать один раз (идемпотентно), после merge_ru_glossary.py.
"""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCTS = ROOT / "data" / "products.csv"

CATEGORY: dict[str, str] = {
    # молочное
    "kefir": "молочное", "yogurt": "молочное", "soured_milk": "молочное",
    "buttermilk": "молочное", "condensed_milk": "молочное",
    "ice_cream": "молочное", "feta": "молочное", "parmesan": "молочное",
    "mozzarella": "молочное", "pudding": "молочное",
    # мясо / рыба
    "ham": "мясо", "sausage": "мясо", "ground_meat": "мясо",
    "brisket": "мясо", "veal": "мясо", "lamb": "мясо", "pork_ribs": "мясо",
    "salmon": "рыба", "trout": "рыба", "herring": "рыба", "mackerel": "рыба",
    "tuna": "рыба", "halibut": "рыба", "pollock": "рыба", "squid": "рыба",
    "octopus": "рыба", "seafood": "рыба", "canned_fish": "рыба",
    "crab_stick": "рыба", "red_caviar": "рыба", "fish_fillet": "рыба",
    # овощи
    "leek": "овощи", "broccoli": "овощи", "cauliflower": "овощи",
    "eggplant": "овощи", "zucchini": "овощи", "radish": "овощи",
    "celery": "овощи", "kohlrabi": "овощи", "napa_cabbage": "овощи",
    "parsnip": "овощи", "fennel": "овощи", "sorrel": "овощи",
    "nettle": "овощи", "wild_garlic": "овощи", "sauerkraut": "овощи",
    "seaweed": "овощи", "pumpkin": "овощи", "champignon": "овощи",
    "pickled_cucumber": "овощи", "green_onion": "овощи", "lettuce": "зелень",
    # зелень
    "dill": "зелень", "parsley": "зелень", "cilantro": "зелень",
    "basil": "зелень", "mint": "зелень", "fresh_herbs": "зелень",
    # крупы / бобовые
    "bean": "крупы", "lentil": "крупы", "pea": "крупы", "chickpea": "крупы",
    "rice": "крупы", "buckwheat": "крупы", "pasta": "крупы",
    "semolina": "крупы", "oats": "крупы", "barley": "крупы",
    "millet": "крупы", "wheat_groats": "крупы", "cornmeal": "крупы",
    "flour": "крупы", "rye_flour": "крупы", "buckwheat_flour": "крупы",
    "bread": "крупы", "breadcrumb": "крупы", "crouton": "крупы",
    "noodle": "крупы", "dumpling": "крупы", "pancake": "крупы",
    "flatbread": "крупы", "lavash": "крупы", "bun": "крупы",
    "corn_flakes": "крупы", "puff_pastry": "бакалея", "yeast_dough": "бакалея",
    "beet": "овощи", "margarine": "масла и соусы",
    # консервы
    "green_pea": "консервы", "corn": "консервы", "olives": "консервы",
    "green_olive": "консервы", "black_olive": "консервы",
    # орехи
    "nut": "орехи", "walnut": "орехи", "almond": "орехи",
    "pumpkin_seed": "орехи", "seeds": "орехи", "coconut": "орехи",
    # соусы
    "ketchup": "масла и соусы", "horseradish": "масла и соусы",
    "mustard": "масла и соусы", "mayonnaise": "масла и соусы",
    "soy_sauce": "масла и соусы", "vinegar": "масла и соусы",
    "sauce": "масла и соусы", "adjika": "масла и соусы",
    "tomato_paste": "масла и соусы", "ghee": "масла и соусы",
    # специи
    "bay_leaf": "специи", "rosemary": "специи", "thyme": "специи",
    "sage": "специи", "tarragon": "специи", "marjoram": "специи",
    "oregano": "специи", "paprika": "специи", "curry_powder": "специи",
    "turmeric": "специи", "cumin": "специи", "saffron": "специи",
    "allspice": "специи", "white_pepper": "специи", "cinnamon": "специи",
    "clove": "специи", "nutmeg": "специи", "caraway_seed": "специи",
    "sesame": "специи", "ginger": "специи", "seasoning": "специи",
    "spice_mix": "специи", "vanilla": "специи", "vanilla_sugar": "специи",
    # бакалея
    "broth": "бакалея", "bouillon_cube": "бакалея", "yeast": "бакалея",
    "sugar": "бакалея", "honey": "бакалея", "jam": "бакалея",
    "chocolate": "бакалея", "dark_chocolate": "бакалея",
    "milk_chocolate": "бакалея", "white_chocolate": "бакалея",
    "cocoa": "бакалея", "cookie": "бакалея", "candy": "бакалея",
    "raisin": "бакалея", "prune": "бакалея", "dried_apricot": "бакалея",
    "dried_fruit": "бакалея", "gelatin": "бакалея", "starch": "бакалея",
    "baking_soda": "бакалея", "baking_powder": "бакалея",
    "coconut_flake": "бакалея", "marzipan": "бакалея",
    "food_coloring": "бакалея", "citric_acid": "бакалея",
    # напитки
    "juice": "напитки", "kvass": "напитки", "tomato_juice": "напитки",
}


def main() -> int:
    with PRODUCTS.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    changed = 0
    for row in rows:
        category = CATEGORY.get(row["canonical_id"])
        if category and row["category"] != category:
            row["category"] = category
            changed += 1

    # Синонимы (beet/beetroot, dill/dill_weed): если у другого продукта
    # с тем же русским названием категория уже известна — берём её.
    by_name: dict[str, str] = {}
    for row in rows:
        if row["category"] != "прочее":
            by_name.setdefault(row["display_ru"].strip().lower(), row["category"])
    for row in rows:
        if row["category"] == "прочее":
            known = by_name.get(row["display_ru"].strip().lower())
            if known:
                row["category"] = known
                changed += 1

    with PRODUCTS.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["canonical_id", "en", "display_ru", "category", "staple", "parent_id"],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"категорий обновлено: {changed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
