"""Тесты для modules/nutrition.py."""

import pytest

from modules.nutrition import (
    ACTIVITY_LEVELS,
    build_plan,
    calculate_bmi,
    calculate_bmr,
    calculate_macros,
    calculate_tdee,
)


def test_bmr_male_reference():
    # 10*80 + 6.25*180 - 5*30 + 5 = 1780
    assert calculate_bmr(gender="male", age=30, weight_kg=80, height_cm=180) == pytest.approx(1780.0)


def test_bmr_female_reference():
    # 10*60 + 6.25*165 - 5*25 - 161 = 1345.25
    assert calculate_bmr(gender="female", age=25, weight_kg=60, height_cm=165) == pytest.approx(1345.25)


@pytest.mark.parametrize("level,coefficient", list(ACTIVITY_LEVELS.items()))
def test_tdee_coefficients(level, coefficient):
    bmr = 1500.0
    assert calculate_tdee(bmr, level) == pytest.approx(bmr * coefficient[1])


def test_bmr_rejects_bad_gender():
    with pytest.raises(ValueError, match="пол"):
        calculate_bmr(gender="other", age=30, weight_kg=80, height_cm=180)


@pytest.mark.parametrize(
    "field,value",
    [("age", 9), ("age", 101), ("weight_kg", 20), ("height_cm", 260)],
)
def test_bmr_rejects_out_of_range(field, value):
    kwargs = {"gender": "male", "age": 30, "weight_kg": 80, "height_cm": 180}
    kwargs[field] = value
    with pytest.raises(ValueError):
        calculate_bmr(**kwargs)


def test_tdee_rejects_unknown_activity():
    with pytest.raises(ValueError, match="активность"):
        calculate_tdee(1500, "super_active")


def test_macros_sum_matches_calories():
    calories = 2500.0
    protein, fat, carbs = calculate_macros(calories=calories, weight_kg=80)
    total = protein * 4 + fat * 9 + carbs * 4
    assert total == pytest.approx(calories, abs=2.0)


def test_macros_never_negative():
    # Экстремально мало калорий при большом весе: углеводы не уходят в минус.
    protein, fat, carbs = calculate_macros(calories=500, weight_kg=120)
    assert protein > 0 and fat > 0
    assert carbs >= 0


def test_bmi():
    assert calculate_bmi(weight_kg=80, height_cm=180) == pytest.approx(24.69, abs=0.01)


def test_plan_consistent():
    plan = build_plan(
        gender="male",
        age=30,
        weight_kg=80,
        height_cm=180,
        activity_level="moderate",
    )
    assert plan.bmr == pytest.approx(1780.0, abs=0.1)
    assert plan.tdee == pytest.approx(2759.0, abs=0.1)
    assert plan.target_calories == pytest.approx(2759.0, abs=0.1)
    macros_kcal = plan.protein_g * 4 + plan.fat_g * 9 + plan.carbs_g * 4
    assert macros_kcal == pytest.approx(plan.target_calories, abs=2.0)


def test_plan_goal_deficit():
    plan = build_plan(
        gender="female",
        age=25,
        weight_kg=60,
        height_cm=165,
        activity_level="light",
        goal_delta_pct=-15,
    )
    assert plan.target_calories == pytest.approx(plan.tdee * 0.85, abs=0.2)


def test_plan_rejects_extreme_goal():
    with pytest.raises(ValueError, match="поправка"):
        build_plan(
            gender="male",
            age=30,
            weight_kg=80,
            height_cm=180,
            activity_level="moderate",
            goal_delta_pct=50,
        )
