"""Сборка словаря ингредиентов: raw EN → canonical → display RU.

Вход:  data/recipes_seed.csv
Выход: data/glossary_en_ru.csv  (каждая исходная строка → канонический продукт)
       data/products.csv        (справочник продуктов для приложения)

Перевод — публичный Google-эндпоинт без ключа, батчами по 40 фраз,
с кэшем в data/translation_cache.json (повторный запуск не тратит запросы).

Запуск:

    .venv\\Scripts\\python.exe scripts\\build_glossary.py
"""

from __future__ import annotations

import csv
import json
import re
import time
from collections import Counter
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "recipes_seed.csv"
GLOSSARY = ROOT / "data" / "glossary_en_ru.csv"
PRODUCTS = ROOT / "data" / "products.csv"
CACHE = ROOT / "data" / "translation_cache.json"

TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"

MODIFIERS = [
    "freshly", "fresh", "chopped", "minced", "finely", "roughly", "thinly",
    "large", "medium", "small", "whole", "boneless", "skinless",
    "extra-virgin", "extra virgin", "kosher", "sea", "unsalted", "salted",
    "all-purpose", "all purpose", "plain", "dried", "raw", "cooked",
    "peeled", "sliced", "diced", "grated", "shredded", "canned", "frozen",
    "to taste", "optional", "divided", "packed", "plus more", "for serving",
    "of", "into", "about",
]

# Явные соответствия: нормализованное EN → canonical_id
SYNONYMS = {
    "eggs": "egg", "egg": "egg", "egg whites": "egg_white", "egg yolks": "egg_yolk",
    "pepper": "black_pepper", "black pepper": "black_pepper",
    "ground black pepper": "black_pepper", "freshly ground black pepper": "black_pepper",
    "salt": "salt", "kosher salt": "salt", "sea salt": "salt", "table salt": "salt",
    "olive oil": "olive_oil", "extra-virgin olive oil": "olive_oil",
    "vegetable oil": "vegetable_oil", "canola oil": "vegetable_oil",
    "butter": "butter", "unsalted butter": "butter",
    "flour": "flour", "all-purpose flour": "flour",
    "sugar": "sugar", "granulated sugar": "sugar", "white sugar": "sugar",
    "brown sugar": "brown_sugar",
    "garlic": "garlic", "garlic cloves": "garlic", "garlic clove": "garlic",
    "onion": "onion", "onions": "onion", "yellow onion": "onion",
    "potatoes": "potato", "potato": "potato",
    "tomatoes": "tomato", "tomato": "tomato",
    "carrots": "carrot", "carrot": "carrot",
    "chicken breast": "chicken_breast", "chicken breasts": "chicken_breast",
    "chicken thigh": "chicken_thigh", "chicken thighs": "chicken_thigh",
    "chicken": "chicken", "ground beef": "ground_beef", "beef": "beef",
    "pork": "pork", "bacon": "bacon", "ham": "ham",
    "milk": "milk", "heavy cream": "cream", "sour cream": "sour_cream",
    "parmesan cheese": "parmesan", "cheddar cheese": "cheddar",
    "mozzarella cheese": "mozzarella", "cream cheese": "cream_cheese",
    "lemon juice": "lemon_juice", "lemon": "lemon",
    "baking powder": "baking_powder", "baking soda": "baking_soda",
    "vanilla extract": "vanilla", "honey": "honey", "maple syrup": "maple_syrup",
    "cinnamon": "cinnamon", "cumin": "cumin", "parsley": "parsley",
    "cilantro": "cilantro", "spinach": "spinach", "water": "water",
    "scallion": "green_onion", "scallions": "green_onion",
    "green onions": "green_onion", "spring onion": "green_onion",
    "bell pepper": "bell_pepper", "red bell pepper": "bell_pepper",
    "green bell pepper": "bell_pepper", "yellow bell pepper": "bell_pepper",
    "chicken stock": "chicken_broth", "chicken broth": "chicken_broth",
    "vegetable stock": "vegetable_broth", "vegetable broth": "vegetable_broth",
    "ground pepper": "black_pepper",
    "black peppercorns": "black_pepper", "black peppercorn": "black_pepper",
    "red pepper": "bell_pepper", "green pepper": "bell_pepper",
    "yellow pepper": "bell_pepper", "orange pepper": "bell_pepper",
    "sweet red pepper": "bell_pepper",
    "red pepper flakes": "red_pepper_flakes", "red pepper flake": "red_pepper_flakes",
    "crushed red pepper": "red_pepper_flakes",
}

MANUAL_RU = {
    "salt": "Соль", "black_pepper": "Перец чёрный", "water": "Вода",
    "olive_oil": "Оливковое масло", "vegetable_oil": "Растительное масло",
    "butter": "Масло сливочное", "egg": "Яйца", "egg_white": "Яичный белок",
    "egg_yolk": "Яичный желток", "sugar": "Сахар", "brown_sugar": "Коричневый сахар",
    "garlic": "Чеснок", "onion": "Лук", "flour": "Мука", "milk": "Молоко",
    "cream": "Сливки", "sour_cream": "Сметана", "potato": "Картофель",
    "tomato": "Помидоры", "carrot": "Морковь", "chicken": "Курица",
    "chicken_breast": "Куриная грудка", "chicken_thigh": "Куриное бедро",
    "beef": "Говядина", "ground_beef": "Фарш говяжий", "pork": "Свинина",
    "bacon": "Бекон", "ham": "Ветчина", "parmesan": "Пармезан",
    "cheddar": "Чеддер", "mozzarella": "Моцарелла", "cream_cheese": "Сливочный сыр",
    "lemon": "Лимон", "lemon_juice": "Лимонный сок", "baking_powder": "Разрыхлитель",
    "baking_soda": "Сода", "vanilla": "Ванильный экстракт", "honey": "Мёд",
    "maple_syrup": "Кленовый сироп", "cinnamon": "Корица", "cumin": "Зира",
    "parsley": "Петрушка", "cilantro": "Кинза", "spinach": "Шпинат",
    "green_onion": "Зелёный лук", "bell_pepper": "Болгарский перец",
    "chicken_broth": "Куриный бульон", "vegetable_broth": "Овощной бульон",
}

PARENTS = {
    "chicken_breast": "chicken", "chicken_thigh": "chicken",
    "ground_beef": "beef", "parmesan": "cheese", "cheddar": "cheese",
    "mozzarella": "cheese", "cream_cheese": "cheese",
}

STAPLES = {"salt", "black_pepper", "water", "sugar", "baking_powder", "baking_soda"}

CATEGORY_OVERRIDES = {
    "salt": "специи", "black_pepper": "специи", "parmesan": "молочное",
    "cheddar": "молочное", "mozzarella": "молочное", "cream_cheese": "молочное",
    "egg": "яйца", "egg_white": "яйца", "egg_yolk": "яйца",
    "water": "прочее", "sugar": "прочее", "brown_sugar": "прочее",
    "baking_powder": "прочее", "baking_soda": "прочее",
    "bell_pepper": "овощи", "red_pepper_flakes": "специи", "cayenne_pepper": "специи",
}

CATEGORY_RULES = [
    ("специи", ["salt", "pepper", "cumin", "cinnamon", "paprika", "oregano", "thyme",
                "basil", "parsley", "cilantro", "vanilla", "spice", "powder", "ginger"]),
    ("мясо", ["chicken", "beef", "pork", "bacon", "ham", "turkey", "lamb", "sausage"]),
    ("рыба", ["fish", "salmon", "tuna", "shrimp", "cod", "anchov", "sardine"]),
    ("молочное", ["milk", "cheese", "butter", "cream", "yogurt"]),
    ("крупы", ["flour", "rice", "pasta", "noodle", "oat", "bread", "quinoa", "bulgur", "couscous"]),
    ("овощи", ["onion", "garlic", "potato", "tomato", "carrot", "bell_pepper", "spinach",
               "cabbage", "broccoli", "mushroom", "cucumber", "zucchini", "celery"]),
    ("фрукты", ["apple", "banana", "lemon", "lime", "orange", "berry", "peach", "pear"]),
    ("масла и соусы", ["oil", "vinegar", "sauce", "syrup", "honey", "mustard", "mayo"]),
]

_cache: dict[str, str] = {}


def load_cache() -> None:
    if CACHE.exists():
        _cache.update(json.loads(CACHE.read_text(encoding="utf-8")))


def save_cache() -> None:
    CACHE.write_text(json.dumps(_cache, ensure_ascii=False, indent=0), encoding="utf-8")


def translate(texts: list[str]) -> dict[str, str]:
    """Перевод батчами по 40 фраз через перевод строк."""
    missing = [t for t in texts if t not in _cache]
    for start in range(0, len(missing), 40):
        batch = missing[start:start + 40]
        params = {"client": "gtx", "sl": "en", "tl": "ru", "dt": "t", "q": "\n".join(batch)}
        for attempt in range(4):
            try:
                response = requests.get(TRANSLATE_URL, params=params, timeout=30)
                response.raise_for_status()
                translated = "".join(seg[0] for seg in response.json()[0]).split("\n")
                if len(translated) == len(batch):
                    for source, target in zip(batch, translated):
                        _cache[source] = target.strip().capitalize()
                    break
            except Exception:  # noqa: BLE001
                time.sleep(3 * (attempt + 1))
        else:
            for source in batch:
                _cache.setdefault(source, source)
        time.sleep(0.4)
    save_cache()
    return {t: _cache.get(t, t) for t in texts}


def normalize(raw: str) -> str:
    text = raw.lower().strip()
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"[^a-z\s\-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    for modifier in MODIFIERS:
        text = re.sub(rf"\b{re.escape(modifier)}\b", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if text.endswith("es") and text[:-2].endswith(("tom", "pot")):
        text = text[:-2]
    elif text.endswith("s") and not text.endswith(("ss", "us")):
        text = text[:-1]
    return text.strip()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def category_of(canonical: str) -> str:
    if canonical in CATEGORY_OVERRIDES:
        return CATEGORY_OVERRIDES[canonical]
    for name, keywords in CATEGORY_RULES:
        if any(keyword in canonical for keyword in keywords):
            return name
    return "прочее"


def main() -> int:
    load_cache()
    rows = list(csv.DictReader(SEED.open(encoding="utf-8")))

    counter: Counter[str] = Counter()
    for row in rows:
        for item in json.loads(row["ingredients_json"]):
            counter[item["food"].lower().strip()] += 1

    glossary_rows = []
    canonical_en: dict[str, str] = {}
    for raw, count in counter.most_common():
        normalized = normalize(raw)
        canonical = SYNONYMS.get(normalized) or SYNONYMS.get(raw.lower().strip()) or slug(normalized)
        if not canonical:
            canonical = slug(raw)
        canonical_en.setdefault(canonical, normalized or raw)
        glossary_rows.append({"raw_en": raw, "normalized_en": normalized,
                              "canonical_id": canonical, "count": count})

    translated = translate(sorted(set(canonical_en.values())))

    products = []
    for canonical, en in sorted(canonical_en.items()):
        products.append({
            "canonical_id": canonical,
            "en": en,
            "display_ru": MANUAL_RU.get(canonical, translated.get(en, en)).replace("_", " ").strip(),
            "category": category_of(canonical),
            "staple": "да" if canonical in STAPLES else "",
            "parent_id": PARENTS.get(canonical, ""),
        })

    with GLOSSARY.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["raw_en", "normalized_en", "canonical_id", "count"])
        writer.writeheader()
        writer.writerows(glossary_rows)

    with PRODUCTS.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["canonical_id", "en", "display_ru",
                                                "category", "staple", "parent_id"])
        writer.writeheader()
        writer.writerows(products)

    print(f"Исходных строк: {len(counter)}, канонических продуктов: {len(products)}")
    print(f"Файлы: {GLOSSARY.name}, {PRODUCTS.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
