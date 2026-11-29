"""Отбор русских блюд из скачанных частей povarenok.

Правила:
  * КБЖУ уже посчитано сайтом — берём как есть;
  * отбрасываем мусор: слишком лёгкие/тяжёлые блюда, напитки, несоответствие
    калорий и макросов;
  * раскладываем по слотам плана (завтрак/обед/ужин/перекус) по ключевым словам;
  * ограничиваем число блюд на группу, чтобы не было 100 борщей.

Результат: data/ru_recipes_seed.csv + отчёт по ингредиентам.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTS = ROOT / "data" / "raw" / "ru_parts"
OUT = ROOT / "data" / "ru_recipes_seed.csv"
INGREDIENTS_REPORT = ROOT / "data" / "ru_ingredients_report.csv"

# (слот, шаблоны названий, сколько блюд максимум).
# Порядок важен: сначала конкретные блюда (оливье, шуба), потом общие (салат, суп).
GROUPS: list[tuple[str, tuple[str, ...], int]] = [
    ("lunch", (r"оливье",), 12),
    ("lunch", (r"шуба",), 12),
    ("lunch", (r"винегрет",), 6),
    ("breakfast", (r"сырник",), 25),
    ("breakfast", (r"омлет",), 30),
    ("breakfast", (r"оладь", r"блин"), 30),
    ("breakfast", (r"яичниц", r"овсян", r"каш", r"мюсли", r"гранол"), 30),
    ("breakfast", (r"запеканк", r"творожн"), 30),
    ("breakfast", (r"бутерброд", r"тост"), 15),
    ("lunch", (r"борщ", r"(?<![а-яё])щи(?![а-яё])", r"окрошк", r"рассольник",
               r"солянк", r"свекольник", r"харчо", r"шурп"), 60),
    ("lunch", (r"суп",), 60),
    ("lunch", (r"салат",), 60),
    ("dinner", (r"котлет", r"тефтел", r"ежик", r"зраз", r"отбивн"), 90),
    ("dinner", (r"курин", r"индейк", r"свинин", r"говядин", r"гуляш", r"жаркое",
                r"голубц"), 90),
    ("dinner", (r"плов", r"пельмен", r"вареник", r"гречк", r"рагу", r"тушен",
                r"макарон"), 80),
    ("dinner", (r"рыб", r"лосос", r"треск", r"минтай"), 40),
    ("dinner", (r"запечен", r"запекан", r"овощ"), 40),
    ("snack", (r"(?<![а-яё])пп(?![а-яё])", r"диетическ", r"фитнес", r"низкокалорийн",
               r"на пару", r"полезн"), 60),
    ("snack", (r"творог", r"йогурт", r"кефир", r"батончик", r"фрукт", r"ягод"), 50),
]

# Названия, которые не хотим видеть в повседневном рационе.
BLOCK_TITLE = (
    "сазан", "сом", "палтус", "осьминог", "мидии", "устриц", "камбала",
    "налим", "тоскан", "тарт", "гратен", "ризотто", "паэлья", "бургер",
    "смузи", "тирамису", "чизкейк", "брауни", "крем-брюле", "фондю",
    "карпаччо", "тартар", "трюфель", "кульфи", "палео", "кето", "торт",
    "пирог", "кекс", "печенье", "вафл",
)

DRINK_MARKERS = ("напиток", "коктейл", "смузи", "компот", "морс", "кисель", "чай", "кофе")
BAD_TITLE = ("?", "для собак", "для кошек")


def load_rows() -> list[dict]:
    rows: list[dict] = []
    for path in sorted(PARTS.glob("*.jsonl")):
        with path.open(encoding="utf-8") as fh:
            rows.extend(json.loads(line) for line in fh)
    return rows


def sane(row: dict) -> bool:
    title = (row.get("title") or "").strip()
    if not title or len(title) > 110:
        return False
    low = title.lower()
    if any(marker in low for marker in DRINK_MARKERS):
        return False
    if any(bad in low for bad in BAD_TITLE):
        return False
    if any(bad in low for bad in BLOCK_TITLE):
        return False
    if len(row.get("ingredients") or []) > 10:
        return False
    if not 25 <= row["kcal100"] <= 520:
        return False
    weight = row.get("weight_g") or 0
    if not 200 <= weight <= 4000:
        return False
    if len(row.get("ingredients") or []) < 3:
        return False
    kcal = row["kcal100"]
    macros = 4 * row["protein100"] + 9 * row["fat100"] + 4 * row["carb100"]
    if abs(macros - kcal) > max(30, 0.35 * kcal):
        return False
    return True


def per_serving(row: dict) -> tuple[int, dict[str, float]] | None:
    """Порции и КБЖУ на порцию. Если сайт не знает порций — считаем по 250 г."""
    weight = row.get("weight_g") or 0
    servings = row.get("servings") or max(1, round(weight / 250))
    if row.get("kcal_serving"):
        values = {
            "kcal": row["kcal_serving"], "protein": row["protein_serving"],
            "fat": row["fat_serving"], "carb": row["carb_serving"],
        }
    else:
        factor = weight / 100 / servings
        values = {
            "kcal": round(row["kcal100"] * factor, 1),
            "protein": round(row["protein100"] * factor, 1),
            "fat": round(row["fat100"] * factor, 1),
            "carb": round(row["carb100"] * factor, 1),
        }
    if not 50 <= values["kcal"] <= 1200:
        return None
    return servings, values


def main() -> int:
    rows = [r for r in load_rows() if sane(r)]
    seen: set[str] = set()
    selected: list[dict] = []

    for slot, keywords, cap in GROUPS:
        taken = 0
        for row in rows:
            if taken >= cap:
                break
            title = row["title"].lower()
            if not any(re.search(pattern, title) for pattern in keywords):
                continue
            key = " ".join(title.split())
            if key in seen:
                continue
            portions = per_serving(row)
            if portions is None:
                continue
            seen.add(key)
            servings, values = portions
            row = dict(row, category=slot, servings=servings, **{
                f"{name}_serving": value for name, value in values.items()
            })
            selected.append(row)
            taken += 1

    print(f"отобрано: {len(selected)}")
    print("по слотам:", dict(Counter(r["category"] for r in selected)))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "name", "category", "kcal100", "protein100", "fat100", "carb100",
            "kcal_serving", "protein_serving", "fat_serving", "carb_serving",
            "servings", "weight_g", "ingredients_json", "tags", "source_url",
        ])
        for row in selected:
            servings = row.get("servings") or max(1, round((row.get("weight_g") or 250) / 250))
            writer.writerow([
                row["title"], row["category"], row["kcal100"], row["protein100"],
                row["fat100"], row["carb100"], row["kcal_serving"],
                row["protein_serving"], row["fat_serving"], row["carb_serving"],
                servings, row.get("weight_g"),
                json.dumps(row.get("ingredients") or [], ensure_ascii=False),
                ";".join(row.get("tags") or []), row.get("url"),
            ])

    names = Counter()
    for row in selected:
        for ing in row.get("ingredients") or []:
            name = (ing.get("name") or "").strip().lower()
            if name:
                names[name] += 1
    with INGREDIENTS_REPORT.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["name", "count"])
        for name, count in names.most_common():
            writer.writerow([name, count])
    print(f"уникальных ингредиентов: {len(names)} -> {INGREDIENTS_REPORT.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
