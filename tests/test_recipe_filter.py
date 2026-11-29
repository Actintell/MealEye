"""Тесты для modules/recipe_filter.py."""

import pytest

from modules.recipe_filter import (
    Product,
    build_name_index,
    canonicalize,
    coverage_of,
    match_recipes,
)


@pytest.fixture
def products() -> dict[str, Product]:
    def make(cid, ru, en, category="прочее", parent=None, staple=False):
        return Product(cid, ru, en, category, parent, staple)

    return {
        "chicken": make("chicken", "Курица", "chicken", "мясо"),
        "chicken_breast": make("chicken_breast", "Куриная грудка", "chicken breast", "мясо", "chicken"),
        "rice": make("rice", "Рис", "rice", "крупы"),
        "milk": make("milk", "Молоко", "milk", "молочное"),
        "salt": make("salt", "Соль", "salt", "специи", staple=True),
    }


def test_exact_match(products):
    recipe = {"ingredients": ["rice", "milk"], "calories": 300}
    matched, missing, coverage = coverage_of(recipe, {"rice", "milk"}, products)
    assert set(matched) == {"rice", "milk"}
    assert missing == ()
    assert coverage == 1.0


def test_parent_covers_child(products):
    recipe = {"ingredients": ["chicken_breast", "rice"], "calories": 500}
    matched, missing, coverage = coverage_of(recipe, {"chicken", "rice"}, products)
    assert "chicken_breast" in matched
    assert missing == ()
    assert coverage == 1.0


def test_child_does_not_cover_parent(products):
    recipe = {"ingredients": ["chicken"], "calories": 500}
    matched, missing, coverage = coverage_of(recipe, {"chicken_breast"}, products)
    assert matched == ()
    assert missing == ("chicken",)
    assert coverage == 0.0


def test_staples_ignored_in_coverage(products):
    recipe = {"ingredients": ["rice", "salt"], "calories": 200}
    matched, missing, coverage = coverage_of(recipe, {"rice"}, products)
    assert matched == ("rice",)
    assert coverage == 1.0


def test_only_staples_gives_full_coverage(products):
    recipe = {"ingredients": ["salt"], "calories": 10}
    matched, missing, coverage = coverage_of(recipe, set(), products)
    assert coverage == 1.0


def test_sorting_and_filter(products):
    full = {"name": "full", "ingredients": ["rice", "milk"], "calories": 400}
    half = {"name": "half", "ingredients": ["rice", "milk", "chicken"], "calories": 200}
    none = {"name": "none", "ingredients": ["chicken"], "calories": 100}

    result = match_recipes([none, half, full], {"rice", "milk"}, products, min_coverage=0.5)
    assert [m.recipe["name"] for m in result] == ["full", "half"]
    assert result[0].coverage == 1.0
    assert result[1].coverage == pytest.approx(2 / 3, abs=0.001)


def test_limit(products):
    recipes = [
        {"name": f"r{i}", "ingredients": ["rice"], "calories": 100 + i} for i in range(5)
    ]
    assert len(match_recipes(recipes, {"rice"}, products, limit=2)) == 2


def test_invalid_coverage(products):
    with pytest.raises(ValueError):
        match_recipes([], set(), products, min_coverage=1.5)


def test_canonicalize(products):
    index = build_name_index(products)
    assert canonicalize("Куриная грудка", index) == "chicken_breast"
    assert canonicalize("chicken breast", index) == "chicken_breast"
    assert canonicalize("chicken_breast", index) == "chicken_breast"
    assert canonicalize("неизвестный продукт", index) is None
