"""Список покупок по плану питания.

Собирает ингредиенты выбранных блюд, складывает граммы, вычитает то, что уже
есть дома (с учётом иерархии продуктов), группирует по категориям.

Количества в русских рецептах приходят строками («500 г», «2 шт»), поэтому
граммы парсим; для штук используем примерный вес продукта, иначе помечаем
позицию как «уточнить количество».
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Mapping

from modules.recipe_filter import Product

CATEGORY_ORDER = (
    "мясо", "рыба", "молочное", "яйца", "овощи", "зелень", "фрукты",
    "крупы", "консервы", "орехи", "масла и соусы", "специи", "бакалея",
    "напитки", "прочее",
)

# Примерный вес одной штуки, г.
PIECE_WEIGHTS: dict[str, float] = {
    "egg": 55, "quail_egg": 12, "potato": 100, "onion": 80, "red_onion": 80,
    "carrot": 75, "tomato": 90, "cherry_tomato": 15, "cucumber": 100,
    "pickled_cucumber": 100, "bell_pepper": 150, "beet": 120, "garlic": 5,
    "lemon": 100, "lime": 80, "apple": 150, "banana": 120, "orange": 180,
    "pear": 160, "zucchini": 200, "eggplant": 250, "avocado": 150,
    "bread": 30, "bun": 60, "lavash": 100, "chicken_breast": 200,
}

UNITS = {
    "г": 1.0, "гр": 1.0, "грамм": 1.0, "грамма": 1.0, "граммов": 1.0,
    "кг": 1000.0, "килограмм": 1000.0, "килограмма": 1000.0,
    "мл": 1.0, "л": 1000.0, "литр": 1000.0, "литра": 1000.0,
    "ст.л": 15.0, "ст.л.": 15.0, "ст. ложка": 15.0, "ст. ложки": 15.0,
    "ст. ложек": 15.0, "столовых ложек": 15.0,
    "ч.л": 5.0, "ч.л.": 5.0, "ч. ложка": 5.0, "ч. ложки": 5.0, "ч. ложек": 5.0,
}

NO_AMOUNT = ("по вкусу", "щепотка", "немного", "для подачи", "по желанию")


@dataclass(frozen=True)
class ShoppingItem:
    canonical: str
    display_ru: str
    category: str
    grams: float
    approximate: bool
    entries: tuple[str, ...]


@dataclass(frozen=True)
class ShoppingList:
    items: tuple[ShoppingItem, ...]
    groups: dict[str, tuple[ShoppingItem, ...]]
    include_staples: bool

    def __len__(self) -> int:
        return len(self.items)


def parse_amount_g(count: object) -> float | None:
    """«500 г» → 500, «1,5 кг» → 1500, «2 шт» → None (нужен вес штуки)."""
    if count is None:
        return None
    text = str(count).lower().replace(",", ".").strip()
    if not text or any(marker in text for marker in NO_AMOUNT):
        return None
    match = re.match(r"(\d+(?:\.\d+)?)\s*(.*)", text)
    if not match:
        return None
    value = float(match.group(1))
    unit = match.group(2).strip().rstrip(".")
    for name, factor in UNITS.items():
        if unit.startswith(name.rstrip(".")):
            return round(value * factor, 1)
    return None


def _piece_grams(count: object, canonical: str) -> float | None:
    if count is None:
        return None
    match = re.match(r"(\d+(?:\.\d+)?)\s*(шт|штук|штуки|штука)", str(count).lower())
    if not match:
        return None
    weight = PIECE_WEIGHTS.get(canonical)
    if weight is None:
        return None
    return round(float(match.group(1)) * weight, 1)


def amount_g(detail: dict, canonical: str) -> tuple[float | None, bool]:
    """Граммы по ингредиенту и признак «приблизительно»."""
    if detail.get("amount_g") is not None:
        return float(detail["amount_g"]), False
    raw = detail.get("amount_raw")
    grams = parse_amount_g(raw)
    if grams is not None:
        return grams, False
    grams = _piece_grams(raw, canonical)
    if grams is not None:
        return grams, True
    return None, True


def _related(canonical: str, products: Mapping[str, Product]) -> set[str]:
    """Продукт, его родители и потомки — чтобы не покупать «курицу» к «грудке»."""
    related = {canonical}
    parent = products.get(canonical)
    while parent and parent.parent_id:
        related.add(parent.parent_id)
        parent = products.get(parent.parent_id)
    for other in products.values():
        if other.parent_id in related:
            related.add(other.canonical_id)
    return related


def build_shopping_list(
    recipes: Iterable[dict],
    pantry: Iterable[str],
    products: Mapping[str, Product],
    *,
    include_staples: bool = False,
) -> ShoppingList:
    pantry_set = set(pantry)
    totals: dict[str, float] = {}
    approximate: dict[str, bool] = {}
    entries: dict[str, list[str]] = {}

    for recipe in recipes:
        name = recipe.get("name") or "Блюдо"
        for detail in recipe.get("ingredients_detail") or []:
            canonical = detail.get("canonical")
            if not canonical or canonical not in products:
                continue
            product = products[canonical]
            if product.staple and not include_staples:
                continue
            if _related(canonical, products) & pantry_set:
                continue

            grams, approx = amount_g(detail, canonical)
            totals[canonical] = totals.get(canonical, 0.0) + (grams or 0.0)
            approximate[canonical] = approximate.get(canonical, False) or approx or grams is None
            label = detail.get("amount_raw") or (
                f"{grams:.0f} г" if grams is not None else "количество уточнить"
            )
            entries.setdefault(canonical, []).append(f"{name}: {label}")

    items = [
        ShoppingItem(
            canonical=canonical,
            display_ru=products[canonical].display_ru,
            category=products[canonical].category,
            grams=round(totals[canonical], 1),
            approximate=approximate[canonical],
            entries=tuple(entries[canonical]),
        )
        for canonical in totals
    ]
    items.sort(key=lambda i: (CATEGORY_ORDER.index(i.category) if i.category in CATEGORY_ORDER else 99,
                              -i.grams, i.display_ru))

    groups: dict[str, list[ShoppingItem]] = {}
    for item in items:
        groups.setdefault(item.category, []).append(item)
    grouped = {key: tuple(value) for key, value in groups.items()}
    return ShoppingList(items=tuple(items), groups=grouped, include_staples=include_staples)
