"""Тесты для modules/meal_planner.py."""

import pytest

from modules.meal_planner import (
    DEFAULT_SHARES,
    Targets,
    generate_plan,
    slot_targets,
)
from modules.recipe_filter import Product


def recipe(rid, category, calories, protein=20, fat=10, carbs=30):
    return {
        "id": rid,
        "name": f"Блюдо {rid}",
        "category": category,
        "calories": calories,
        "protein": protein,
        "fat": fat,
        "carbs": carbs,
        "ingredients": [],
    }


@pytest.fixture
def ideal_recipes():
    """Ровно попадает в цели слотов при 2000 ккал."""
    return [
        recipe("b1", "breakfast", 500),
        recipe("l1", "lunch", 600),
        recipe("d1", "dinner", 700),
        recipe("s1", "snack", 200),
    ]


def test_slot_targets_sum_to_target():
    targets = slot_targets(2000)
    assert targets == {"breakfast": 500, "lunch": 600, "dinner": 700, "snack": 200}
    assert sum(targets.values()) == 2000


def test_plan_fills_all_slots(ideal_recipes):
    plan = generate_plan(ideal_recipes, Targets(2000))
    assert [s.slot for s in plan.slots] == ["breakfast", "lunch", "dinner", "snack"]
    assert all(s.recipe for s in plan.slots)


def test_ideal_plan_has_zero_deviation(ideal_recipes):
    plan = generate_plan(ideal_recipes, Targets(2000))
    assert plan.calories == 2000
    assert plan.deviation == 0
    assert plan.within_tolerance


def test_no_duplicate_recipes():
    recipes = [
        recipe(f"b{i}", "breakfast", 450 + i * 10) for i in range(5)
    ] + [recipe(f"l{i}", "lunch", 550 + i * 10) for i in range(5)]
    plan = generate_plan(recipes, Targets(2000))
    ids = [s.recipe["id"] for s in plan.slots]
    assert len(ids) == len(set(ids))


def test_local_search_improves_deviation():
    # Ни один вариант не попадает в цель сам по себе, но сумма подбирается.
    recipes = [
        recipe("b1", "breakfast", 620),
        recipe("b2", "breakfast", 380),
        recipe("l1", "lunch", 720),
        recipe("l2", "lunch", 480),
        recipe("d1", "dinner", 820),
        recipe("d2", "dinner", 560),
        recipe("s1", "snack", 260),
        recipe("s2", "snack", 120),
    ]
    plan = generate_plan(recipes, Targets(2000))
    assert plan.within_tolerance, plan.deviation
    assert abs(plan.calories - 2000) <= 200


def test_deviation_reported_when_unreachable():
    recipes = [recipe(f"r{i}", "breakfast", 900) for i in range(6)]
    plan = generate_plan(recipes, Targets(1200))
    assert plan.deviation > 0.10
    assert not plan.within_tolerance


def test_fallback_when_category_missing():
    recipes = [recipe(f"d{i}", "dinner", 400 + i * 60) for i in range(6)]
    plan = generate_plan(recipes, Targets(2000))
    assert len(plan.slots) == 4
    assert all(s.recipe["category"] == "dinner" for s in plan.slots)
    assert len({s.recipe["id"] for s in plan.slots}) == 4


def test_too_few_recipes_raises():
    recipes = [recipe("d1", "dinner", 500), recipe("d2", "dinner", 700)]
    with pytest.raises(ValueError):
        generate_plan(recipes, Targets(2000))


def test_deterministic(ideal_recipes):
    first = generate_plan(ideal_recipes, Targets(2000))
    second = generate_plan(list(reversed(ideal_recipes)), Targets(2000))
    assert first.recipe_ids() == second.recipe_ids()


def test_coverage_preferred_on_equal_calories():
    products = {
        "rice": Product("rice", "Рис", "rice", "крупы", None, False),
        "chicken": Product("chicken", "Курица", "chicken", "мясо", None, False),
    }
    recipes = [
        recipe("b_cov", "breakfast", 500),
        recipe("b_no", "breakfast", 500),
        recipe("l1", "lunch", 600),
        recipe("d1", "dinner", 700),
        recipe("s1", "snack", 200),
    ]
    recipes[0]["ingredients"] = ["rice"]
    recipes[1]["ingredients"] = ["chicken"]

    plan = generate_plan(recipes, Targets(2000), pantry={"rice"}, products=products)
    assert plan.slot("breakfast").recipe["id"] == "b_cov"


def test_coverage_beats_slightly_better_calories():
    products = {
        "rice": Product("rice", "Рис", "rice", "крупы", None, False),
        "chicken": Product("chicken", "Курица", "chicken", "мясо", None, False),
    }
    recipes = [
        recipe("covered", "breakfast", 560),   # промах 12 %, но всё есть дома
        recipe("exact", "breakfast", 500),     # идеальные калории, продукт не из дома
        recipe("l1", "lunch", 600),
        recipe("d1", "dinner", 700),
        recipe("s1", "snack", 200),
    ]
    recipes[0]["ingredients"] = ["rice"]
    recipes[1]["ingredients"] = ["chicken"]

    plan = generate_plan(recipes, Targets(2000), pantry={"rice"}, products=products)
    assert plan.slot("breakfast").recipe["id"] == "covered"
    assert plan.slot("breakfast").coverage == 1.0


def test_plan_coverage(ideal_recipes):
    products = {
        "rice": Product("rice", "Рис", "rice", "крупы", None, False),
    }
    recipes = [dict(r) for r in ideal_recipes]
    for r in recipes:
        r["ingredients"] = ["rice"]
    plan = generate_plan(recipes, Targets(2000), pantry={"rice"}, products=products)
    assert plan.coverage == 1.0


def test_invalid_shares():
    with pytest.raises(ValueError):
        generate_plan([recipe("b", "breakfast", 500)], Targets(2000), shares={"breakfast": 0.5})


def test_invalid_targets():
    with pytest.raises(ValueError):
        generate_plan([recipe("b", "breakfast", 500)], Targets(0))


def test_empty_recipes():
    with pytest.raises(ValueError):
        generate_plan([], Targets(2000))


def test_macros_summed(ideal_recipes):
    plan = generate_plan(ideal_recipes, Targets(2000))
    assert plan.protein == 80
    assert plan.fat == 40
    assert plan.carbs == 120


def test_default_shares():
    assert abs(sum(DEFAULT_SHARES.values()) - 1.0) < 1e-9
