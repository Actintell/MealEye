"""План питания на день: завтрак / обед / ужин / перекус.

Логика:
  * калории распределяются по слотам (25/30/35/10 %);
  * в каждом слоте берём рецепт нужной категории, близкий к цели слота,
    с бонусом за покрытие продуктами пользователя;
  * жадный выбор + локальный поиск замен, пока общее отклонение не перестанет
    улучшаться;
  * блюда не повторяются.

Модуль не обращается к БД: получает список рецептов (dict) и цели, поэтому
легко тестируется.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from modules.recipe_filter import coverage_of

# Доли калорий по слотам (в сумме 1.0).
DEFAULT_SHARES: dict[str, float] = {
    "breakfast": 0.25,
    "lunch": 0.30,
    "dinner": 0.35,
    "snack": 0.10,
}

SLOT_TITLES_RU: dict[str, str] = {
    "breakfast": "Завтрак",
    "lunch": "Обед",
    "dinner": "Ужин",
    "snack": "Перекус",
}

# Насколько важно использовать продукты пользователя:
# 0 — только калории, 1 — только покрытие. 0.6 — продукты важнее
# небольшого промаха по калориям, но полное игнорирование цели не допускаем.
COVERAGE_WEIGHT = 0.6
PLAN_COVERAGE_WEIGHT = 0.2

# Сколько «своих» ингредиентов считаем достаточным (свыше — уже не важно)
MATCH_CAP = 3
MATCH_BONUS = 1.0          # бонус за попадание в продукты дома (на слот)
PLAN_MATCH_WEIGHT = 0.9    # вес этого бонуса при подборе всего плана

# Разнообразие: штраф за пересечение состава блюд (омлет на завтрак и на обед)
DIVERSITY_WEIGHT = 0.7

# Что не считаем полноценным обедом/ужином
LUNCH_BLOCK = (
    "салат", "закуск", "бутерброд", "омлет", "сырник", "блин", "олад",
    "каш", "гранол", "тост", "десерт", "кекс", "печень", "торт",
    "конфет", "мороженое", "смузи", "напиток",
)
DINNER_BLOCK = LUNCH_BLOCK + (
    "суп", "борщ", "щи", "окрошк", "рассольник", "солянк", "уха", "бульон",
)

# Перекус: только лёгкие продукты (молочное, фрукты, орехи, батончики)
SNACK_BLOCK = (
    "мясо", "куриц", "котлет", "рыб", "салат", "суп", "борщ", "омлет",
    "запекан", "пельмен", "тефтел", "голубц", "шашлык", "плов", "гуляш",
)
SNACK_OK = {
    "cottage_cheese", "yogurt", "kefir", "milk", "sour_cream", "cheese",
    "banana", "apple", "orange", "berries", "strawberry", "cherry", "grape",
    "peach", "pear", "plum", "kiwi", "pineapple", "dried_fruit", "raisin",
    "prune", "dried_apricot", "nuts", "nut", "walnut", "almond", "honey",
    "chocolate", "dark_chocolate", "milk_chocolate", "oats", "muesli",
    "peanut_butter", "pumpkin_seed", "seeds", "coconut", "coconut_flake",
}


@dataclass(frozen=True)
class Targets:
    """Цели на день. Макросы опциональны — только для отчёта."""

    calories: float
    protein: float | None = None
    fat: float | None = None
    carbs: float | None = None


@dataclass(frozen=True)
class PlanSlot:
    slot: str
    recipe: dict
    target_calories: float
    coverage: float = 0.0

    @property
    def title(self) -> str:
        return SLOT_TITLES_RU.get(self.slot, self.slot)


@dataclass(frozen=True)
class MealPlan:
    slots: tuple[PlanSlot, ...]
    calories: float
    protein: float
    fat: float
    carbs: float
    target_calories: float
    deviation: float  # |факт - цель| / цель
    max_deviation: float = 0.10

    @property
    def within_tolerance(self) -> bool:
        return self.deviation <= self.max_deviation + 1e-9

    @property
    def coverage(self) -> float:
        if not self.slots:
            return 0.0
        return round(sum(s.coverage for s in self.slots) / len(self.slots), 3)

    @property
    def deviation_pct(self) -> float:
        return round(self.deviation * 100, 1)

    def recipe_ids(self) -> dict[str, object]:
        return {s.slot: s.recipe.get("id") for s in self.slots}

    def slot(self, name: str) -> PlanSlot | None:
        for item in self.slots:
            if item.slot == name:
                return item
        return None


def _num(value: object, default: float = 0.0) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _key(recipe: dict) -> object:
    return recipe.get("id") or recipe.get("name") or id(recipe)


def slot_targets(target_calories: float, shares: Mapping[str, float] = DEFAULT_SHARES) -> dict[str, float]:
    """Цель по калориям для каждого слота."""
    return {slot: target_calories * share for slot, share in shares.items()}


def _validate(shares: Mapping[str, float], max_deviation: float) -> None:
    if not shares:
        raise ValueError("shares не может быть пустым")
    total = sum(shares.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"сумма долей должна быть 1.0, получено {total:.3f}")
    if max_deviation < 0:
        raise ValueError("max_deviation не может быть отрицательным")


def _slot_score(recipe: dict, target: float, matched: Mapping[object, int]) -> float:
    """Близость к цели слота с бонусом за продукты дома."""
    calories = _num(recipe.get("calories"))
    base = abs(calories - target) / target if target > 0 else abs(calories - target)
    hits = min(matched.get(_key(recipe), 0), MATCH_CAP)
    return base - MATCH_BONUS * hits / MATCH_CAP


def _allowed(recipe: dict, slot: str) -> bool:
    """Обед/ужин — полноценное блюдо (суп или второе), перекус — лёгкий."""
    title = (recipe.get("name") or "").lower()
    if slot == "lunch" and any(word in title for word in LUNCH_BLOCK):
        return False
    if slot == "dinner" and any(word in title for word in DINNER_BLOCK):
        return False
    if slot == "snack":
        if any(word in title for word in SNACK_BLOCK):
            return False
        ingredients = set(recipe.get("ingredients") or [])
        if not ingredients & SNACK_OK:
            return False
    return True


def _overlap(first: dict, second: dict) -> float:
    """Доля общих ингредиентов (Жаккар) — защита от однотипных блюд."""
    a = set(first.get("ingredients") or [])
    b = set(second.get("ingredients") or [])
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _pool_for(
    recipes: Sequence[dict],
    slot: str,
    target: float,
    coverage: Mapping[object, float],
    matched: Mapping[object, int],
    top_n: int,
) -> list[dict]:
    """Рецепты, подходящие для слота, по убыванию пригодности."""
    candidates = [r for r in recipes if r.get("category") == slot]
    allowed = [r for r in candidates if _allowed(r, slot)]
    if allowed:
        candidates = allowed
    if not candidates:  # нет категории — не оставляем слот пустым
        candidates = list(recipes)

    with_match = [r for r in candidates if matched.get(_key(r), 0) > 0]
    if with_match:
        candidates = with_match

    return sorted(candidates, key=lambda r: _slot_score(r, target, matched))[: max(top_n, 1)]


def generate_plan(
    recipes: Sequence[dict],
    targets: Targets,
    *,
    pantry: Iterable[str] = (),
    products: Mapping | None = None,
    shares: Mapping[str, float] = DEFAULT_SHARES,
    max_deviation: float = 0.10,
    top_n: int = 12,
    max_rounds: int = 30,
    allow_fallback: bool = True,
) -> MealPlan:
    """Собирает план на день.

    recipes  — рецепты из Supabase (нужны category, calories, id, ingredients);
    pantry   — canonical_id продуктов пользователя;
    products — справочник для расчёта покрытия (если None, покрытие = 0).
    """
    _validate(shares, max_deviation)
    if not recipes:
        raise ValueError("нет рецептов для составления плана")
    if targets.calories <= 0:
        raise ValueError("цель по калориям должна быть больше нуля")

    pantry_set = set(pantry)
    coverage: dict[object, float] = {}
    matched: dict[object, int] = {}
    for recipe in recipes:
        if products is None:
            coverage[_key(recipe)] = 0.0
            matched[_key(recipe)] = 0
        else:
            covered, _, ratio = coverage_of(recipe, pantry_set, products)
            coverage[_key(recipe)] = ratio
            matched[_key(recipe)] = len(covered)

    per_slot = slot_targets(targets.calories, shares)
    pools = {
        slot: _pool_for(recipes, slot, per_slot[slot], coverage, matched, top_n)
        for slot in shares
    }

    # Жадный выбор: завтрак -> обед -> ужин -> перекус, с учётом разнообразия.
    chosen: dict[str, dict] = {}
    used: set[object] = set()
    for slot in shares:
        best: dict | None = None
        best_value = float("inf")
        for candidate in pools[slot]:
            key = _key(candidate)
            if key in used:
                continue
            diversity = max((_overlap(candidate, r) for r in chosen.values()), default=0.0)
            value = _slot_score(candidate, per_slot[slot], matched) + DIVERSITY_WEIGHT * diversity
            if value < best_value:
                best_value = value
                best = candidate
        if best is None:
            raise ValueError(f"не хватает рецептов для слота {slot}")
        chosen[slot] = best
        used.add(_key(best))

    def total_calories() -> float:
        return sum(_num(r.get("calories")) for r in chosen.values())

    def deviation() -> float:
        return abs(total_calories() - targets.calories) / targets.calories

    def objective(selection: dict[str, dict]) -> float:
        """Калории + продукты дома + разнообразие блюд."""
        total = sum(_num(r.get("calories")) for r in selection.values())
        dev = abs(total - targets.calories) / targets.calories
        hits = sum(min(matched.get(_key(r), 0), MATCH_CAP) for r in selection.values())
        bonus = hits / (MATCH_CAP * len(selection))
        values = list(selection.values())
        pairs = [
            _overlap(values[i], values[j])
            for i in range(len(values)) for j in range(i + 1, len(values))
        ]
        diversity = sum(pairs) / len(pairs) if pairs else 0.0
        return dev + PLAN_MATCH_WEIGHT * (1.0 - bonus) + DIVERSITY_WEIGHT * diversity

    # Локальный поиск: одна замена за раунд, пока общая оценка улучшается.
    for _ in range(max_rounds):
        best_obj = objective(chosen)
        best_move: tuple[str, dict] | None = None
        for slot in shares:
            current_key = _key(chosen[slot])
            for candidate in pools[slot]:
                key = _key(candidate)
                if key == current_key or key in used:
                    continue
                trial = dict(chosen)
                trial[slot] = candidate
                trial_obj = objective(trial)
                if trial_obj < best_obj - 1e-9:
                    best_obj = trial_obj
                    best_move = (slot, candidate)
        if best_move is None:
            break
        slot, candidate = best_move
        used.discard(_key(chosen[slot]))
        used.add(_key(candidate))
        chosen[slot] = candidate

    ordered = [slot for slot in DEFAULT_SHARES if slot in chosen]
    ordered += [slot for slot in chosen if slot not in ordered]
    slots = tuple(
        PlanSlot(
            slot=slot, recipe=chosen[slot],
            target_calories=round(per_slot[slot], 1),
            coverage=round(coverage.get(_key(chosen[slot]), 0.0), 3),
        )
        for slot in ordered
    )
    plan = MealPlan(
        slots=slots,
        calories=round(total_calories(), 1),
        protein=round(sum(_num(r.get("protein")) for r in chosen.values()), 1),
        fat=round(sum(_num(r.get("fat")) for r in chosen.values()), 1),
        carbs=round(sum(_num(r.get("carbs")) for r in chosen.values()), 1),
        target_calories=round(targets.calories, 1),
        deviation=round(deviation(), 4),
        max_deviation=max_deviation,
    )

    # Если из-за продуктов не влезли в допуск — жертвуем покрытием, но не целью.
    if allow_fallback and not plan.within_tolerance and any(matched.values()):
        return generate_plan(
            recipes, targets, shares=shares, max_deviation=max_deviation,
            top_n=top_n, max_rounds=max_rounds, allow_fallback=False,
        )
    return plan


def is_suitable(recipe: dict, slot: str) -> bool:
    """Подходит ли блюдо для слота (обед/ужин — полноценное, перекус — лёгкий)."""
    return _allowed(recipe, slot)
