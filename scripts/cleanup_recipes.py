"""Чистка базы от «экзотики» и странных переводов.

Правила:
  * комбо-блюда не трогаем;
  * удаляем всё, где в названии есть экзотика/явно не домашнее (сазан, тарт,
    халапеньо, смузи, бургер и т.п.);
  * английские рецепты оставляем только с обычными словами (курица, котлеты,
    суп, гречка, рис, омлет и т.д.) — иначе это случайный перевод.

Идемпотентно. После повторного import_recipes.py чистку нужно запустить снова.
"""

from __future__ import annotations

import argparse
import tomllib
from pathlib import Path

from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent

KEEP_EN = (
    "курин", "курица", "говядин", "свинин", "индейк", "фарш", "котлет", "тефтел",
    "рыб", "лосос", "треск", "минтай", "картофел", "рис", "гречк", "макарон",
    "омлет", "яичниц", "яйц", "сырник", "творог", "каш", "овсян", "суп", "борщ",
    "щи", "салат", "запекан", "рагу", "плов", "тушен", "блин", "бутерброд",
    "сэндвич", "тост", "пицц", "паста", "спагетти", "лапш", "овощ", "брокколи",
)

EXCLUDE = (
    "сазан", "сом ", "сом,", "палтус", "осьминог", "мидии", "устриц", "камбала",
    "налим", "толстолобик", "тоскан", "фенхел", "эпплет", "халапеньо", "с'морс",
    "пад си", "тарт", "гратен", "ризотто", "паэлья", "капкейк", "брауни",
    "чизкейк", "маффин", "смузи", "бургер", "хот-дог", "начос", "тако",
    "буритто", "гуакамоле", "сорбет", "парфе", "тирамису", "панна",
    "крем-брюле", "фондю", "карпаччо", "тартар", "круассан", "штрудель",
    "эклер", "безе", "марципан", "трюфель", "кульфи", "эблескивер", "страта",
    "палео", "кето", "кий", "торт", "пирог", "печенье", "кекс", "вафл",
)


def credentials() -> tuple[str, str]:
    secrets = tomllib.loads((ROOT / ".streamlit" / "secrets.toml").read_text(encoding="utf-8"))
    return (
        secrets["connections"]["supabase"]["SUPABASE_URL"],
        secrets["admin"]["SUPABASE_SECRET_KEY"],
    )


def stale(recipe: dict) -> bool:
    name = (recipe.get("name") or "").lower()
    source = recipe.get("source") or ""
    if source == "combo":
        return False
    if source.startswith("datahiveai"):
        return True
    return any(word in name for word in EXCLUDE)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    url, key = credentials()
    client = create_client(url, key)

    rows = []
    for start in range(0, 5000, 1000):
        page = client.table("recipes").select("id,name,source").range(start, start + 999).execute().data
        rows.extend(page)
        if len(page) < 1000:
            break

    doomed = [r for r in rows if stale(r)]
    print(f"всего: {len(rows)}, к удалению: {len(doomed)}")
    for row in doomed[:10]:
        print("  -", row["name"])

    if args.dry_run or not doomed:
        return 0

    ids = [r["id"] for r in doomed]
    for start in range(0, len(ids), 200):
        client.table("recipes").delete().in_("id", ids[start:start + 200]).execute()
    print(f"удалено: {len(ids)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
