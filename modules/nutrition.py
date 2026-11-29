"""Расчёт индивидуальной нормы КБЖУ (без ИИ).

Чистые функции без обращений к БД и Streamlit — легко тестировать.

Формула Миффлина — Сан Жеора (1990):
    мужчины: BMR = 10*вес + 6.25*рост - 5*возраст + 5
    женщины: BMR = 10*вес + 6.25*рост - 5*возраст - 161
    TDEE    = BMR * коэффициент активности

Распределение БЖУ:
    белок  — 1.8 г на кг веса (по умолчанию);
    жиры   — 25 % калорий;
    углеводы — остаток калорий.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

# activity_level -> (подпись для UI, коэффициент TDEE)
ACTIVITY_LEVELS: dict[str, tuple[str, float]] = {
    "sedentary": ("Минимальная (сидячая работа, без спорта)", 1.2),
    "light": ("Лёгкая (1–3 тренировки в неделю)", 1.375),
    "moderate": ("Средняя (3–5 тренировок в неделю)", 1.55),
    "active": ("Высокая (6–7 тренировок в неделю)", 1.725),
    "very_active": ("Очень высокая (физическая работа + спорт)", 1.9),
}

GENDERS: dict[str, str] = {"male": "Мужской", "female": "Женский"}

MIN_AGE, MAX_AGE = 10, 100
MIN_WEIGHT, MAX_WEIGHT = 25.0, 300.0
MIN_HEIGHT, MAX_HEIGHT = 100.0, 250.0

KCAL_PER_G_PROTEIN = 4.0
KCAL_PER_G_FAT = 9.0
KCAL_PER_G_CARBS = 4.0

DEFAULT_PROTEIN_PER_KG = 1.8
DEFAULT_FAT_SHARE = 0.25


@dataclass(frozen=True)
class NutritionPlan:
    """Результат расчёта: нормы и распределение БЖУ."""

    bmr: float
    tdee: float
    target_calories: float
    protein_g: float
    fat_g: float
    carbs_g: float
    bmi: float
    activity_level: str

    def as_dict(self) -> dict[str, float | str]:
        """Представление для записи в Supabase / отображения."""
        return asdict(self)


def _check_range(name: str, value: float, low: float, high: float) -> None:
    if not low <= value <= high:
        raise ValueError(f"{name}: допустимо от {low:g} до {high:g}, получено {value:g}")


def calculate_bmr(*, gender: str, age: int, weight_kg: float, height_cm: float) -> float:
    """Базовый метаболизм (BMR), ккал/сутки, по Миффлину — Сан Жеору."""
    if gender not in GENDERS:
        raise ValueError(f"пол: ожидается 'male' или 'female', получено {gender!r}")
    _check_range("возраст", age, MIN_AGE, MAX_AGE)
    _check_range("вес, кг", weight_kg, MIN_WEIGHT, MAX_WEIGHT)
    _check_range("рост, см", height_cm, MIN_HEIGHT, MAX_HEIGHT)

    base = 10.0 * weight_kg + 6.25 * height_cm - 5.0 * age
    return base + 5.0 if gender == "male" else base - 161.0


def calculate_tdee(bmr: float, activity_level: str) -> float:
    """Суточный расход калорий (TDEE) = BMR * коэффициент активности."""
    if activity_level not in ACTIVITY_LEVELS:
        allowed = ", ".join(ACTIVITY_LEVELS)
        raise ValueError(f"активность: ожидается одно из {allowed}, получено {activity_level!r}")
    if bmr <= 0:
        raise ValueError("BMR должен быть положительным")

    return bmr * ACTIVITY_LEVELS[activity_level][1]


def calculate_bmi(*, weight_kg: float, height_cm: float) -> float:
    """Индекс массы тела, кг/м²."""
    _check_range("вес, кг", weight_kg, MIN_WEIGHT, MAX_WEIGHT)
    _check_range("рост, см", height_cm, MIN_HEIGHT, MAX_HEIGHT)
    return weight_kg / (height_cm / 100.0) ** 2


def calculate_macros(
    *,
    calories: float,
    weight_kg: float,
    protein_per_kg: float = DEFAULT_PROTEIN_PER_KG,
    fat_share: float = DEFAULT_FAT_SHARE,
) -> tuple[float, float, float]:
    """Распределяет калории в белки/жиры/углеводы (граммы).

    Белок фиксируется в г/кг, жиры — долей калорий, углеводы — остаток.
    Если белка и жиров больше целевых калорий, углеводы обнуляются.
    """
    if calories <= 0:
        raise ValueError("калории должны быть положительными")
    if weight_kg <= 0:
        raise ValueError("вес должен быть положительным")
    if not 0.8 <= protein_per_kg <= 3.0:
        raise ValueError("белок на кг: допустимо 0.8–3.0 г")
    if not 0.15 <= fat_share <= 0.45:
        raise ValueError("доля жиров: допустимо 0.15–0.45")

    protein_g = protein_per_kg * weight_kg
    fat_g = fat_share * calories / KCAL_PER_G_FAT
    carbs_g = max(
        0.0,
        (calories - protein_g * KCAL_PER_G_PROTEIN - fat_g * KCAL_PER_G_FAT)
        / KCAL_PER_G_CARBS,
    )

    return round(protein_g, 1), round(fat_g, 1), round(carbs_g, 1)


def build_plan(
    *,
    gender: str,
    age: int,
    weight_kg: float,
    height_cm: float,
    activity_level: str,
    protein_per_kg: float = DEFAULT_PROTEIN_PER_KG,
    fat_share: float = DEFAULT_FAT_SHARE,
    goal_delta_pct: float = 0.0,
) -> NutritionPlan:
    """Полный расчёт: BMR, TDEE, целевые калории и БЖУ.

    goal_delta_pct — поправка цели в процентах от TDEE:
    0 — поддержание веса, -15 — дефицит, +10 — профицит.
    """
    if not -30.0 <= goal_delta_pct <= 30.0:
        raise ValueError("поправка цели: допустимо от -30 до +30 %")

    bmr = calculate_bmr(
        gender=gender, age=age, weight_kg=weight_kg, height_cm=height_cm
    )
    tdee = calculate_tdee(bmr, activity_level)
    target = tdee * (1.0 + goal_delta_pct / 100.0)
    protein_g, fat_g, carbs_g = calculate_macros(
        calories=target,
        weight_kg=weight_kg,
        protein_per_kg=protein_per_kg,
        fat_share=fat_share,
    )

    return NutritionPlan(
        bmr=round(bmr, 1),
        tdee=round(tdee, 1),
        target_calories=round(target, 1),
        protein_g=protein_g,
        fat_g=fat_g,
        carbs_g=carbs_g,
        bmi=round(calculate_bmi(weight_kg=weight_kg, height_cm=height_cm), 1),
        activity_level=activity_level,
    )
