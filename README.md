# MealEye

Интеллектуальный помощник планирования питания: расчёт КБЖУ, подбор рецептов,
план на день, список покупок и распознавание блюд по фото (ResNet-50 / Food-101).

Стек: Python 3.10+, Streamlit, Supabase (PostgreSQL + Auth), PyTorch.

## Статус этапов

| # | Этап | Статус |
|---|------|--------|
| 1 | Supabase: проект, Auth, таблицы, `secrets.toml` | ✅ |
| 2 | Окружение, проверка Supabase | ✅ |
| 3 | `nutrition.py` — BMR/TDEE | ✅ |
| 4 | Рецепты и каталог блюд в Supabase + `recipe_filter.py` | ⬜ |
| 5 | `meal_planner.py` | ⬜ |
| 6 | `shopping.py` | ⬜ |
| 7 | Каталог блюд + эмбеддинги для zero-shot | ⬜ |
| 8 | `food_recognizer.py` — SigLIP2/CLIP | ⬜ |
| 9 | Streamlit UI (вход/регистрация + разделы) | ⬜ |
| 10 | Деплой + записка | ⬜ |

## Настройка Supabase (этап 1)

1. **New project**: имя `MealEye`, регион ближайший, пароль БД сохранить.
2. **SQL Editor → New query** → вставить `supabase/schema.sql` → **Run**.
   Должно вернуть 5 таблиц. Если раньше запускалась другая версия схемы —
   сначала `supabase/reset.sql`.
3. **Authentication → Sign In / Providers → Email**: включён.
   **Confirm email → OFF** (иначе письмо с подтверждением на free-плане
   уходит максимум ~2 раза в час, и демо будет ломаться).
4. **Authentication → URL Configuration → Site URL**:
   локально `http://localhost:8501`, после деплоя — адрес приложения.
5. **Project Settings → API** → скопировать `Project URL` и publishable-ключ
   в `.streamlit/secrets.toml`.
6. Проверка: **Table Editor** — 5 таблиц; **Authentication → Users** — пусто,
   появится запись после первой регистрации.

## Модель доступа

- `public.users.id = auth.users.id`, профиль создаётся триггером при регистрации.
- RLS: пользователь читает/меняет только свои `users`, `products`, `meal_plans`.
- `recipes` и `food_calories` — общие, только чтение; запись идёт локальным
  скриптом импорта с secret-ключом (этап 4).

## Локальный запуск

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# заполнить .streamlit/secrets.toml
streamlit run app.py
```

## Структура

```
MealEye/
├── app.py                     # Streamlit UI (этап 9)
├── requirements.txt
├── .streamlit/secrets.toml    # локальные секреты (в .gitignore)
├── supabase/
│   ├── schema.sql             # таблицы, триггеры, RLS
│   └── reset.sql              # сброс схемы (только локально)
├── modules/                   # бизнес-логика
├── scripts/                   # проверка подключения, импорт данных
├── tests/                     # pytest
└── data/                      # recipes.csv, каталог блюд, эмбеддинги
```

## Распознавание блюд

Вместо обучения ResNet-50 на Food-101 (101 крупный класс, без подтипов)
используется zero-shot подход: готовая мультимодальная модель (SigLIP2/CLIP)
сравнивает фото с текстовыми описаниями блюд из каталога в Supabase.
Модель возвращает top-5 вариантов с уверенностью, пользователь подтверждает
блюдо, калорийность берётся из справочника. Обучение не требуется.
