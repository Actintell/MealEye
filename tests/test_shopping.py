"""Тесты для modules/shopping.py."""

import pytest

from modules.recipe_filter import Product
from modules.shopping import build_shopping_list, parse_amount_g


def product(cid, ru, category="прочее", parent=None, staple=False):
    return Product(cid, ru, cid.replace("_", " "), category, parent, staple)


@pytest.fixture
def products():
    return {
        "chicken": product("chicken", "Курица", "мясо"),
        "chicken_breast": product("chicken_breast", "Куриная грудка", "мясо", "chicken"),
        "rice": product("rice", "Рис", "крупы"),
        "milk": product("milk", "Молоко", "молочное"),
        "salt": product("salt", "Соль", "специи", staple=True),
        "bread": product("bread", "Хлеб", "крупы"),
    }


def recipe(name, details):
    return {"name": name, "ingredients_detail": details}


def detail(canonical, grams=None, raw=None):
    return {"canonical": canonical, "amount_g": grams, "amount_raw": raw}


def test_parse_units():
    assert parse_amount_g("500 г") == 500
    assert parse_amount_g("1,5 кг") == 1500
    assert parse_amount_g("250 мл") == 250
    assert parse_amount_g("2 ст. ложки") == 30
    assert parse_amount_g("1 ч.л.") == 5
    assert parse_amount_g("2 шт") is None
    assert parse_amount_g("по вкусу") is None
    assert parse_amount_g(None) is None


def test_aggregate_grams(products):
    recipes = [
        recipe("A", [detail("rice", 100), detail("milk", 200)]),
        recipe("B", [detail("rice", 50), detail("milk", 100)]),
    ]
    result = build_shopping_list(recipes, set(), products)
    by_id = {i.canonical: i for i in result.items}
    assert by_id["rice"].grams == 150
    assert by_id["milk"].grams == 300
    assert len(result.items) == 2


def test_pieces_estimated(products):
    spices = dict(products)
    spices["egg"] = product("egg", "Яйца", "яйца")
    result = build_shopping_list(
        [recipe("A", [detail("egg", raw="2 шт")])], set(), spices
    )
    item = result.items[0]
    assert item.grams == 110
    assert item.approximate is True


def test_unknown_amount_flagged(products):
    result = build_shopping_list(
        [recipe("A", [detail("rice", raw="по вкусу")])], set(), products
    )
    item = result.items[0]
    assert item.grams == 0
    assert item.approximate is True


def test_pantry_exact(products):
    result = build_shopping_list(
        [recipe("A", [detail("rice", 100)])], {"rice"}, products
    )
    assert result.items == ()


def test_pantry_parent_covers_child(products):
    result = build_shopping_list(
        [recipe("A", [detail("chicken_breast", 300)])], {"chicken"}, products
    )
    assert len(result) == 0


def test_pantry_child_covers_parent(products):
    result = build_shopping_list(
        [recipe("A", [detail("chicken", 300)])], {"chicken_breast"}, products
    )
    assert len(result) == 0


def test_staples_hidden_by_default(products):
    recipes = [recipe("A", [detail("rice", 100), detail("salt", 5)])]
    default = build_shopping_list(recipes, set(), products)
    included = build_shopping_list(recipes, set(), products, include_staples=True)
    assert {i.canonical for i in default.items} == {"rice"}
    assert {i.canonical for i in included.items} == {"rice", "salt"}


def test_grouping_and_order(products):
    recipes = [recipe("A", [detail("milk", 200), detail("rice", 100), detail("bread", 50)])]
    result = build_shopping_list(recipes, set(), products)
    assert list(result.groups) == ["молочное", "крупы"]
    assert [i.canonical for i in result.groups["крупы"]] == ["rice", "bread"]


def test_entries_mention_recipe(products):
    result = build_shopping_list(
        [recipe("Салат", [detail("rice", 100)])], set(), products
    )
    assert result.items[0].entries == ("Салат: 100 г",)
