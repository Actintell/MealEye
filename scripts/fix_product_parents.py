"""Чинит иерархию продуктов: мясо/рыба и производные получают родителя.

Нужно, чтобы «курица» в продуктах дома покрывала «куриный фарш», котлеты,
бедро и т.п. Запускать один раз после merge_ru_glossary.py (идемпотентно).
"""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCTS = ROOT / "data" / "products.csv"

EXPLICIT = {
    "ground_chicken": "chicken",
    "ground_meat": "meat",
    "meat": None,
    "chicken_gizzard": "chicken",
    "chicken_wing": "chicken",
    "chicken_thigh": "chicken",
    "chicken_drumstick": "chicken",
    "chicken_leg": "chicken",
    "chicken_liver": "chicken",
    "turkey_breast": "turkey",
}

CATEGORY_PARENT = {"мясо": "meat", "рыба": "fish"}
ROOT_NAMES = {"meat", "fish", "chicken", "turkey"}


def main() -> int:
    with PRODUCTS.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    known = {r["canonical_id"] for r in rows}

    changed = 0
    for row in rows:
        canonical = row["canonical_id"]
        if row.get("parent_id"):
            continue
        parent = EXPLICIT.get(canonical)
        if parent is None and canonical not in ROOT_NAMES:
            parent = CATEGORY_PARENT.get(row.get("category", ""))
        if parent and parent in known and parent != canonical:
            row["parent_id"] = parent
            changed += 1

    with PRODUCTS.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["canonical_id", "en", "display_ru", "category", "staple", "parent_id"]
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"родителей добавлено: {changed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
