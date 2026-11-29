"""Проверка подключения MealEye к Supabase.

Запуск (из папки MealEye):

    .venv\\Scripts\\python.exe scripts\\check_connection.py

Что проверяется:
  1. заполнен ли .streamlit/secrets.toml;
  2. создаётся ли клиент (URL и ключ валидны);
  3. читаются ли общие таблицы recipes / food_calories;
  4. закрыт ли users для анонимного доступа (RLS работает);
  5. отвечает ли сервис Auth (активной сессии быть не должно).

Скрипт ничего не записывает в базу.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

from postgrest.exceptions import APIError
from supabase import create_client

ROOT = Path(__file__).resolve().parent.parent
SECRETS = ROOT / ".streamlit" / "secrets.toml"

PLACEHOLDERS = ("ВАШ-ПРОЕКТ", "sb_publishable_...", "eyJhbGciOi...")


def load_config() -> tuple[str, str]:
    """Читает URL и ключ из secrets.toml, проверяя плейсхолдеры."""
    if not SECRETS.exists():
        sys.exit(f"[FAIL] Нет файла {SECRETS}")

    with SECRETS.open("rb") as fh:
        data = tomllib.load(fh)

    section = data.get("connections", {}).get("supabase", {})
    url = str(section.get("SUPABASE_URL", "")).strip()
    key = str(
        section.get("SUPABASE_PUBLISHABLE_KEY") or section.get("SUPABASE_KEY", "")
    ).strip()

    if not url or not key:
        sys.exit("[FAIL] В secrets.toml нет SUPABASE_URL или ключа.")

    if any(marker in url or marker in key for marker in PLACEHOLDERS):
        sys.exit(
            "[FAIL] secrets.toml всё ещё содержит плейсхолдеры.\n"
            "       Вставь Project URL и publishable/anon ключ из Supabase."
        )

    return url, key


def probe_table(client, table: str) -> tuple[bool, str]:
    """Пробует прочитать одну строку таблицы. Возвращает (успех, описание)."""
    try:
        response = client.table(table).select("*", count="exact").limit(1).execute()
        rows = response.count if response.count is not None else len(response.data)
        return True, f"доступна на чтение, строк: {rows}"
    except APIError as exc:
        return False, f"ошибка {exc.code}: {exc.message}"
    except Exception as exc:  # noqa: BLE001 - хотим показать любую причину
        return False, str(exc)


def main() -> int:
    url, key = load_config()
    print(f"Проект: {url}\n")

    results: list[tuple[bool, str]] = []

    try:
        client = create_client(url, key)
        results.append((True, "клиент Supabase создан, ключ принят"))
    except Exception as exc:  # noqa: BLE001
        results.append((False, f"не удалось создать клиент: {exc}"))
        return report(results)

    # Общие таблицы должны читаться даже анонимно.
    for table in ("recipes", "food_calories"):
        ok, detail = probe_table(client, table)
        results.append((ok, f"{table}: {detail}"))

    # users должен быть закрыт для анонима: RLS + отсутствие grant.
    ok, detail = probe_table(client, "users")
    if ok:
        results.append(
            (False, "users: открыт для анонима! Проверь RLS и grants в schema.sql")
        )
    elif "permission denied" in detail.lower() or "42501" in detail:
        results.append((True, "users: закрыт для анонима (RLS работает)"))
    else:
        results.append((False, f"users: неожиданный ответ — {detail}"))

    # Auth: без входа сессии быть не должно.
    try:
        session = client.auth.get_session()
        if session is None:
            results.append((True, "auth: сервис отвечает, активной сессии нет"))
        else:
            results.append((True, f"auth: есть сессия ({session.user.email})"))
    except Exception as exc:  # noqa: BLE001
        results.append((False, f"auth: ошибка — {exc}"))

    return report(results)


def report(results: list[tuple[bool, str]]) -> int:
    print("Результат проверки:")
    for ok, message in results:
        print(f"  [{'OK' if ok else 'FAIL'}] {message}")

    failed = sum(1 for ok, _ in results if not ok)
    print()
    if failed:
        print(f"Провалено проверок: {failed}. Смотри строки [FAIL] выше.")
        return 1

    print("Всё готово: подключение и схема в порядке.")
    print("Дальше — этап 3 (nutrition.py).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
