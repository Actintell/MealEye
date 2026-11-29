"""Подбор рецептов по имеющимся продуктам (без ИИ).

Логика:
  * продукты пользователя и ингредиенты рецептов сравниваются по canonical_id;
  * если у пользователя есть более общий продукт (курица), он покрывает
    частный (куриная грудка), но не наоборот;
  * специи/соль/вода/сахар (staple) не влияют на степень совпадения;
  * сортировка: выше покрытие → меньше недостающих → меньше калорий.

Модуль не обращается к БД: принимает список рецептов (dict) и справочник
продуктов, поэтому легко тестируется.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping

ROOT = Path(__file__).resolve().parent.parent
PRODUCTS_CSV = ROOT / "data" / "products.csv"


@dataclass(frozen=True)
class Product:
    canonical_id: str
    display_ru: str
    en: str
    category: str
    parent_id: str | None
    staple: bool


@dataclass(frozen=True)
class RecipeMatch:
    recipe: dict
    matched: tuple[str, ...]
    missing: tuple[str, ...]
    coverage: float

    @property
    def missing_count(self) -> int:
        return len(self.missing)


def load_products(path: Path = PRODUCTS_CSV) -> dict[str, Product]:
    """Читает справочник продуктов из CSV."""
    products: dict[str, Product] = {}
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            canonical = row["canonical_id"].strip()
            if not canonical:
                continue
            products[canonical] = Product(
                canonical_id=canonical,
                display_ru=row["display_ru"].strip(),
                en=row["en"].strip(),
                category=row.get("category", "прочее").strip(),
                parent_id=(row.get("parent_id") or "").strip() or None,
                staple=(row.get("staple") or "").strip().lower() in {"да", "1", "true", "yes"},
            )
    return products


def build_name_index(products: Mapping[str, Product]) -> dict[str, str]:
    """Индекс «как пишет пользователь» → canonical_id."""
    index: dict[str, str] = {}
    for canonical, product in products.items():
        for name in (canonical.replace("_", " "), product.en, product.display_ru):
            key = " ".join(name.lower().split())
            if key:
                index.setdefault(key, canonical)
    return index


def canonicalize(text: str, index: Mapping[str, str]) -> str | None:
    """Приводит введённый продукт к canonical_id (или None, если не знаем)."""
    key = " ".join(text.lower().replace("_", " ").strip().split())
    if key in index:
        return index[key]
    # грубая нормализация: убираем окончания и лишние слова
    for suffix in ("ами", "ями", "ов", "ев", "ый", "ий", "ая", "ое", "ы", "и", "а", "я"):
        if key.endswith(suffix) and key[: -len(suffix)] in index:
            return index[key[: -len(suffix)]]
    return None


def ancestors(canonical: str, products: Mapping[str, Product]) -> set[str]:
    """Сам продукт и все его родители (куриная грудка → курица)."""
    chain = {canonical}
    current = products.get(canonical)
    while current and current.parent_id:
        parent = current.parent_id
        if parent in chain:
            break
        chain.add(parent)
        current = products.get(parent)
    return chain


def coverage_of(
    recipe: dict, pantry: set[str], products: Mapping[str, Product]
) -> tuple[tuple[str, ...], tuple[str, ...], float]:
    """Возвращает (покрытые, недостающие, доля покрытия) без учёта staple."""
    ingredients = [c for c in recipe.get("ingredients") or [] if c]
    relevant = []
    for ingredient in ingredients:
        product = products.get(ingredient)
        if not (product and product.staple):
            relevant.append(ingredient)
    if not relevant:
        return (), (), 1.0

    covered: list[str] = []
    missing: list[str] = []
    for ingredient in relevant:
        if any(candidate in pantry for candidate in ancestors(ingredient, products)):
            covered.append(ingredient)
        else:
            missing.append(ingredient)

    return tuple(covered), tuple(missing), len(covered) / len(relevant)


def match_recipes(
    recipes: Iterable[dict],
    pantry: Iterable[str],
    products: Mapping[str, Product],
    *,
    min_coverage: float = 0.5,
    limit: int | None = None,
) -> list[RecipeMatch]:
    """Фильтрует и сортирует рецепты по совпадению с продуктами пользователя."""
    if not 0.0 <= min_coverage <= 1.0:
        raise ValueError("min_coverage должен быть в диапазоне 0..1")

    pantry_set = set(pantry)
    matches: list[RecipeMatch] = []
    for recipe in recipes:
        matched, missing, coverage = coverage_of(recipe, pantry_set, products)
        if coverage < min_coverage:
            continue
        matches.append(RecipeMatch(recipe, matched, missing, round(coverage, 3)))

    matches.sort(
        key=lambda m: (
            -m.coverage,
            m.missing_count,
            float(m.recipe.get("calories") or 0),
        )
    )
    return matches[:limit] if limit else matches
