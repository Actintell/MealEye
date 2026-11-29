# MealEye — полный контекст проекта (handoff)

Документ для продолжения работы в новой сессии или другим ИИ.
Читать вместе с `docs/STATE.md` (короткий статус) и `README.md`.

---

## 1. Что за проект

**MealEye** — веб-приложение для планирования питания:

1. пользователь регистрируется, заполняет профиль (пол, возраст, вес, рост, активность);
2. получает норму КБЖУ (BMR по Миффлину — Сан Жеору, TDEE, распределение БЖУ);
3. отмечает, какие продукты есть дома;
4. получает подборку рецептов по степени совпадения с продуктами;
5. генерирует план на день (завтрак/обед/ужин/перекус) с отклонением ≤10 % от цели;
6. получает список покупок (ингредиенты плана минус то, что есть), сгруппированный по категориям;
7. загружает фото блюда и получает название + ккал/100 г.

Цель — личное систематическое использование, данные сохраняются в облаке
и привязаны к аккаунту. Публичный деплой: Streamlit Community Cloud + Supabase.

---

## 2. Отличия от исходного ТЗ (важно!)

Исходное ТЗ было черновиком. Принятые изменения:

| Было в ТЗ | Стало | Причина |
|---|---|---|
| `users.session_key` (текстовое имя) | **Supabase Auth**: email + пароль, `users.id = auth.users.id` | данные должны быть реально привязаны к аккаунту |
| ResNet-50, обучение на Food-101, 101 класс | **zero-shot SigLIP2/CLIP** по своему каталогу блюд | Food-101 не различает подтипы («пицца 4 сыра» / «мясная» / «ПП»), обучение не нужно |
| Обучение модели 2–3 ч, датасет 5 ГБ | **обучения нет вообще** | рациональность: готовая модель + свой каталог |
| Ингредиенты как строки | **canonical_id + display_ru + иерархия** | иначе «филе курицы» ≠ «куриная грудка», ломается подбор и покупки |
| Классы Food-101 в `food_calories` | **200–300 конкретных блюд** с RU-названием, EN-описанием, ккал/100 г | нужно различать подтипы и ПП-варианты |

Остальное из ТЗ в силе: Streamlit, Supabase, модульная структура, секреты вне Git,
план на день, список покупок, фото → ккал/100 г.

---

## 3. Архитектура

```
Streamlit UI (app.py)
├── вход / регистрация (Supabase Auth)
├── Профиль        → modules/nutrition.py
├── Продукты       → modules/recipe_filter.py (canonicalize)
├── План питания   → modules/meal_planner.py + modules/shopping.py
└── Фото еды       → modules/food_recognizer.py (SigLIP2)
        │
Supabase (PostgreSQL + Auth + Storage)
├── users, products, meal_plans     — данные пользователя (RLS)
├── recipes, food_calories          — общие справочники (read-only)
└── Storage bucket "models"         — веса модели (план)
```

---

## 4. Структура файлов (актуально)

```
MealEye/
├── app.py                      # Streamlit UI (готово: auth, профиль, план, покупки)
├── requirements.txt            # streamlit, supabase, st-supabase-connection, pandas, numpy
├── requirements-dev.txt        # pytest
├── .streamlit/
│   ├── secrets.toml            # ЛОКАЛЬНО, в .gitignore
│   └── secrets.toml.example
├── supabase/
│   ├── schema.sql              # таблицы, RLS, триггеры, grants
│   ├── 002_recipes_fields.sql  # поля импорта рецептов + grant для service_role
│   └── reset.sql               # сброс схемы (локально)
├── modules/
│   ├── nutrition.py            # BMR/TDEE/БЖУ/ИМТ (готово)
│   ├── recipe_filter.py        # подбор по canonical + parent (готово)
│   ├── meal_planner.py         # план на день (готово)
│   ├── shopping.py             # список покупок (готово)
│   ├── food_recognizer.py      # CLIP zero-shot (код готов, нужны веса)
├── scripts/
│   ├── check_connection.py     # проверка Supabase
│   ├── fetch_recipes.py        # загрузка EN-рецептов через datasets-server
│   ├── prepare_recipes.py      # отбор 800 EN-рецептов
│   ├── build_glossary.py       # словарь ингредиентов + перевод
│   ├── import_recipes.py       # импорт EN-рецептов в Supabase
│   ├── fetch_ru_recipes.py     # загрузка povarenok (RU) частями, с докачкой
│   ├── prepare_ru_recipes.py   # отбор 784 RU-блюдаа + отчёт по ингредиентам
│   ├── merge_ru_glossary.py    # ru_glossary.csv → products.csv
│   └── import_ru_recipes.py    # импорт RU-блюд (source='povarenok')
├── tests/                      # pytest (55 тестов)
├── data/
│   ├── raw/                    # ВРЕМЕННО: recipes_pages.jsonl, ru_parts/
│   ├── recipes_seed.csv        # 800 рецептов (EN)
│   ├── recipes_ru.csv          # 800 рецептов (RU + КБЖУ)
│   ├── ru_recipes_seed.csv     # 784 русских блюда (КБЖУ с povarenok)
│   ├── products.csv            # 1138 канонических продуктов
│   ├── ru_glossary.csv         # 290 русских ингредиентов → canonical
│   ├── glossary_en_ru.csv      # raw_en → canonical
│   └── translation_cache.json  # кэш переводов
└── docs/
    ├── STATE.md                # краткий статус
    └── HANDOFF.md              # этот файл
```

---

## 5. Модель данных

Все таблицы в `public`, RLS включён.

| Таблица | Ключевые поля | Доступ |
|---|---|---|
| `users` | `id` (=auth.users.id), email, display_name, gender, age, weight_kg, height_cm, activity_level, target_calories, protein_g, fat_g, carbs_g | только своя строка (`auth.uid() = id`) |
| `recipes` | id, name (RU), name_en, category, `ingredients text[]` (canonical), `ingredients_detail jsonb`, calories/protein/fat/carbs (на порцию), servings, total_weight_g, kcal_per_100g, source, source_url | чтение всем, запись только service_role |
| `products` | id, `user_id default auth.uid()`, name (canonical), display_name, category | только свои |
| `meal_plans` | id, user_id, plan_date, breakfast_id/lunch_id/dinner_id/snack_id → recipes, total_* | только свои, unique(user_id, plan_date) |
| `food_calories` | food101_class (pk), display_name, calories_per_100g, protein/fat/carbs_per_100g, source | чтение всем |

Триггер `on_auth_user_created` создаёт строку в `users` при регистрации.

`ingredients_detail` формат:
`[{"canonical": "chicken_breast", "display_ru": "Куриная грудка", "amount_g": 200, "raw_en": "chicken breast"}]`

---

## 6. Данные: что скачано и откуда

| Что | Источник | Объём | Где лежит | Можно удалить? |
|---|---|---|---|---|
| Рецепты (сырьё) | Hugging Face `datahiveai/recipes-with-nutrition`, через API `datasets-server.huggingface.co/filter` | 5900 строк, ~70 МБ | `data/raw/recipes_pages.jsonl` | да, после импорта |
| Рецепты (отбор) | результат фильтрации | 800, ~0,5 МБ | `data/recipes_seed.csv` | можно |
| Рецепты (RU) | + перевод | 800 | `data/recipes_ru.csv` | можно (есть в Supabase) |
| Русские рецепты (сырьё) | HF `d0rj/povarenok_recipes_detail` (povarenok.ru), через `datasets-server/rows` | 23 802 из 154 158, ~60 МБ | `data/raw/ru_parts/` | да, после импорта |
| Русские блюда (отбор) | ключевые слова + проверка КБЖУ | 784 | `data/ru_recipes_seed.csv` | можно (есть в Supabase) |
| Комбо «основа + гарнир» | ручные, КБЖУ по таблицам | 15 | `data/ru_combos.csv` | можно (есть в Supabase) |
| Словарь продуктов | нормализация + перевод + RU | 1138 | `data/products.csv` | **нет**, нужен приложению |
| Русский глоссарий | 290 ингредиентов povarenok → canonical | 290 | `data/ru_glossary.csv` | нет |
| Глоссарий | raw → canonical | 1283 строки | `data/glossary_en_ru.csv` | нет |
| Кэш переводов | Google-эндпоинт | — | `data/translation_cache.json` | нет (экономит запросы) |

Прямая ссылка на CSV Hugging Face **блокируется сетью** (CDN `us.aws.cdn.hf.co`
сбрасывает соединение). Обход: `datasets-server` отдаёт по 100 строк, скрипт
возобновляемый. VPN может понадобиться на этапе 8 для весов SigLIP2.

Лицензии: датасет — открытый (community, собран из Allrecipes/Foodista и т.п.),
модели Hugging Face — Apache-2.0/MIT. В пояснительной записке указать источники.

---

## 7. Что уже сделано

**Этап 1 — Supabase.** Проект, схема, RLS, Auth (email+пароль, Confirm email OFF),
триггер профиля, секреты. Проверка: `scripts/check_connection.py` — OK.

**Этап 2 — окружение.** Python 3.11 venv, зависимости, проверка подключения.

**Этап 3 — `modules/nutrition.py`.** Миффлин — Сан Жеор, TDEE (1.2/1.375/1.55/1.725/1.9),
БЖУ (белок 1.8 г/кг, жиры 25 % калорий, углеводы — остаток), ИМТ, `goal_delta_pct`.
19 тестов.

**Этап 4 — рецепты.**
- загрузка 5900 строк (60 страниц по 100, чекпоинт в `data/raw/fetched_offsets.txt`);
- отбор 800: 3–15 ингредиентов с весами, вес сходится ±30 %, 150–900 ккал/порция,
  квоты 180 завтраков / 240 обедов / 240 ужинов / 140 перекусов;
- словарь: 1283 исходных → 1067 канонических продуктов, перевод батчами,
  ручные соответствия для топ-ингредиентов, категории, staple, parent_id;
- импорт 800 рецептов в Supabase (secret key, upsert по `name_en,source`);
- `modules/recipe_filter.py`: canonical + parent («курица» покрывает «грудку»,
  наоборот — нет), staple не влияет на покрытие, сортировка по покрытию → меньше
  недостающих → меньше калорий.
- Всего тестов: **55, все проходят** (19 nutrition + 9 recipe_filter + 17 meal_planner
  + 10 shopping).

**Этап 5 — `modules/meal_planner.py`.**
- доли калорий 25/30/35/10 %, `Targets` (ккал + опционально БЖУ);
- пул на слот: рецепты нужной категории, сортировка по `|ккал - цель слота|` с бонусом
  за покрытие продуктами (`coverage_of` из `recipe_filter`);
- жадный выбор (сначала крупные слоты) + локальный поиск: одна замена за раунд, пока
  общее отклонение уменьшается; блюда не повторяются;
- `MealPlan` отдаёт слоты, итоговые КБЖУ, отклонение и `within_tolerance` (10 %);
- на реальных 800 рецептах: 2000,1 ккал при цели 2000 → **0,0 %**;
- `tests/test_meal_planner.py`, всего тестов: **43**.

**Доработка плана (по отзыву: рацион игнорировал продукты дома).**
- в подборе блюда учитывается **число** совпавших ингредиентов из продуктов дома
  (до 3) — бонус весит больше небольшого промаха по калориям;
- в пул слота попадают только блюда хотя бы с одним «своим» ингредиентом
  (если такие есть);
- если из-за этого план выходит за 10 % по калориям — пересборка без учёта
  продуктов (цель важнее);
- добавлено 15 комбо «основа + гарнир» (`scripts/build_combos.py`):
  курица/отбивные/котлеты с гречкой и рисом, омлеты, сырники, творожная запеканка;
- в UI у блюда показывается «продукты дома: N%»;
- правила слотов: обед — суп или полноценное второе (салаты, закуски, омлеты,
  блины исключены), ужин — второе (супы исключены), перекус — только лёгкое
  (молочное, фрукты, орехи, выпечка к чаю);
- штраф за пересечение состава блюд — не будет «омлета» на завтрак и обед;
- `scripts/fix_product_parents.py`: все мясные/рыбные продукты получили родителя,
  поэтому «курица» дома покрывает фарш, бедро, печень, а «рыба» — виды рыбы;
- название блюда в UI — ссылка: `source_url` из базы (povarenok/allrecipes и т.п.),
  для комбо — поиск Яндекса по названию + «рецепт».

**Этап 4b — русская кухня (784 блюда).**
- источник: HF `d0rj/povarenok_recipes_detail` — 154 158 рецептов povarenok.ru
  с готовым КБЖУ (на 100 г, на порцию, на всё блюдо), ингредиентами и порциями;
- `scripts/fetch_ru_recipes.py`: по 100 строк через `datasets-server/rows`,
  8 потоков, каждая страница — отдельный файл (докачка). Скачано 256 страниц
  (23 802 рецепта), дальше HF отвечает 429 — для отбора хватило;
- `scripts/prepare_ru_recipes.py`: проверки (вес 200–4000 г, 25–520 ккал/100 г,
  калории ≈ 4Б+9Ж+4У, ≥3 ингредиента, без напитков), затем отбор по группам
  с приоритетом конкретных блюд: оливье ×16, шуба ×18, борщ/щи/окрошка ×17,
  винегрет, сырники, котлеты, ПП («на пару», диетические) — 784 блюда;
- если сайт не указал порции, считаем по 250 г и пересчитываем КБЖУ на порцию;
- `data/ru_glossary.csv`: 290 ингредиентов → canonical_id; `merge_ru_glossary.py`
  добавил 71 новый продукт (итого 1138), с категориями, staple и parent;
- `scripts/import_ru_recipes.py`: upsert `source='povarenok'`, удаление устаревших
  записей; два «Оливье» переименованы по составу — **с курицей** и **с колбасой**;
- итого в Supabase **768 рецептов** (753 RU + 15 комбо); все американские удалены.

**Этап 6 — `modules/shopping.py`.**
- ингредиенты плана → граммы, агрегация одинаковых продуктов;
- вычитание продуктов дома с учётом иерархии в обе стороны
  («курица» закрывает «грудку» и наоборот);
- парсинг количеств: «500 г», «1,5 кг», «2 ст. ложки», «250 мл»;
  для «2 шт» — примерный вес штуки (`PIECE_WEIGHTS`), иначе пометка «уточнить»;
- группировка по категориям в фиксированном порядке, специи скрыты по умолчанию
  (`include_staples=True` — показать);
- `tests/test_shopping.py`, всего тестов: **53**.

**Этап 9 — Streamlit UI (`app.py`).**
- гейт авторизации: `st.connection("supabase")` + `session_client()`,
  формы входа/регистрации, выход в сайдбаре;
- вкладка «Профиль»: расчёт BMR/TDEE/БЖУ, сохранение в `users`, метрики;
- вкладка «Продукты»: выбор из справочника 1138 позиций, добавление/удаление;
- вкладка «План»: дата, цель ккал, учёт продуктов дома, генерация и сохранение
  в `meal_plans`; блок «что можно приготовить» по покрытию;
- вкладка «Покупки»: группы, граммы, «уточнить количество», выгрузка CSV;
- вкладка «Фото»: заглушка до этапа 8;
- `scripts/smoke_ui.py` прогоняет сценарий через `streamlit.testing.v1.AppTest`
  (создаёт временного пользователя и удаляет его).

---

## 8. План дальше (по шагам)

### Этап 5 — `modules/meal_planner.py` ✅ сделано
- вход: список рецептов (dict из Supabase), цель по калориям и БЖУ, продукты пользователя;
- доли калорий: завтрак 25 %, обед 30 %, ужин 35 %, перекус 10 %;
- для каждого слота — пул рецептов нужной категории, отсортированный по покрытию;
- жадный выбор: берём лучший вариант, не повторяем блюда, пересчитываем остаток;
- критерий: `abs(сумма - цель) / цель <= 0.10`; при провале — перебор/подбор
  замены из top-N (эвристика);
- вернуть план + итоговые КБЖУ + отклонение;
- тесты: покрытие всех слотов, нет повторов, отклонение ≤10 %, детерминизм (seed).

### Этап 6 — `modules/shopping.py` ✅ сделано
- из `ingredients_detail` плана собрать `canonical → суммарные граммы`;
- вычесть продукты пользователя (с учётом parent: есть «курица» — не покупаем «грудку»);
- сгруппировать по `category` из `products.csv`, отсортировать;
- staple можно вынести в отдельную группу «базовое» или скрыть;
- тесты: вычитание, агрегация граммов, группировка.

### Этап 7 — каталог блюд для фото
- 200–300 позиций: `food101_class` (slug), `display_name` RU, `description_en`
  (для CLIP-промпта), `aliases`, ккал/100 г и БЖУ, категория, теги (пп, вегетарианское);
- источники: USDA FoodData Central (бесплатный API), ручные русские блюда
  (борщ, оливье, гречка с курицей), ПП-варианты;
- добавить в `food_calories` колонки: `description_en`, `aliases text[]`, `category`,
  `tags text[]`;
- вариант хранения эмбеддингов: `pgvector` (`embedding vector(768)` + RPC
  `match_food`) или предрассчитанный `data/catalog_embeddings.npz`.

### Этап 8 — `modules/food_recognizer.py`
- модель `google/siglip2-base-patch16-224` (transformers, safetensors, ~375 МБ);
- предрасчёт текстовых эмбеддингов каталога, косинусное сходство, top-5;
- промпт-шаблон: `"a photo of {description_en}, {display_name}"`;
- UI: top-5 с уверенностью + подтверждение пользователем + текстовый поиск;
- веса: скачать один раз (VPN при необходимости) → Supabase Storage bucket `models`
  → в приложении `st.cache_resource` + скачивание при старте;
- если не хватит RAM на Streamlit Cloud: ONNX int8 (~100 МБ) или уменьшить каталог;
- НЕ обещать точное определение подтипа: модель предлагает, пользователь подтверждает.

### Этап 9 — Streamlit UI (`app.py`) ✅ сделано
- гейт авторизации: `st.connection("supabase", type=SupabaseConnection)`,
  `connection.session_client()`, формы входа/регистрации, `sign_out`;
- вкладки: Профиль (сохранение в `users`), Продукты (CRUD, автодополнение из
  `products.csv` + canonicalize), План (генерация, сохранение в `meal_plans`),
  Покупки, Фото;
- F5 разлогинивает (сессия в st.session_state) — опционально cookie «запомнить меня»
  через `extra-streamlit-components`;
- показывать КБЖУ и на порцию, и на 100 г.

### Этап 10 — деплой и записка
- публичный GitHub-репозиторий, `secrets.toml` не коммитить;
- share.streamlit.io → repo + `app.py` → Edit Secrets (URL + publishable key,
  БЕЗ `[admin]`);
- requirements: на облаке torch CPU + transformers (или onnxruntime), следить за RAM;
- Supabase free: 500 МБ, проект засыпает после недели неактивности — «разбудить» перед демо;
- пояснительная записка: обоснование zero-shot вместо обучения, архитектура,
  источники данных, ограничения (порция по фото не оценивается, подтипы подтверждает
  пользователь).

---

## 9. Команды

```powershell
cd C:\Users\Kompik\Desktop\AI\MealEye
$env:PYTHONUTF8=1
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\check_connection.py
.\.venv\Scripts\python.exe scripts\import_recipes.py --dry-run
.\.venv\Scripts\python.exe scripts\import_recipes.py
.\.venv\Scripts\python.exe scripts\fetch_ru_recipes.py
.\.venv\Scripts\python.exe scripts\prepare_ru_recipes.py
.\.venv\Scripts\python.exe scripts\merge_ru_glossary.py
.\.venv\Scripts\python.exe scripts\build_combos.py
.\.venv\Scripts\python.exe scripts\import_ru_recipes.py
.\.venv\Scripts\python.exe scripts\smoke_ui.py
streamlit run app.py
```

---

## 10. Грабли и решения (чтобы не наступать снова)

1. **HF CDN блокируется** → данные через `datasets-server`, модель — через VPN +
   Supabase Storage.
2. **`st-supabase-connection` 2.2+**: только `session_client()` для Auth; секция
   secrets `[connections.supabase]`, ключ `SUPABASE_PUBLISHABLE_KEY` (или legacy `SUPABASE_KEY`).
3. **service_role**: после создания таблиц нужен явный
   `grant ... to service_role` — иначе импорт падает с `permission denied`.
4. **PostgREST schema cache**: после `alter table` ошибка «column not found» проходит
   сама, но иногда нужен повторный запрос.
5. **TOML**: `[admin]` — отдельная секция, иначе ключ попадает в `[connections.supabase]`.
6. **Кириллица в PowerShell** ломается → `$env:PYTHONUTF8=1` и
   `[Console]::OutputEncoding=[Text.Encoding]::UTF8`.
7. **`/rows` у датасета сломан** (500), работает `/filter` с `offset/length`.
8. **Пайплайн перевода** кэшируется в `data/translation_cache.json`; при изменении
   правил чистки названий нужны новые ключи (кэш не мешает, просто растёт).
9. **`datasets-server` rate limit**: при 8 потоках на 1500 страниц HF начинает
   отдавать 429. Помогает уменьшение потоков, пауза и докачка (части уже на диске).
   Для 256 страниц хватило; остальное можно добрать позже.
10. **povarenok: `nae_value["Порции"]` часто 0**, если сайт не знает число порций.
    Тогда берём `weight_g / 250` и пересчитываем КБЖУ на порцию из значений на 100 г.
11. **Названия-двойники**: на povarenok оба салата называются «Оливье», хотя состав
    разный (курица / колбаса). Различаем по составу и правим название при импорте.

---

## 11. Как продолжить в новой сессии

1. Прочитать `docs/HANDOFF.md` и `docs/STATE.md`.
2. `git status` / список файлов — понять, на чём остановились.
3. Запустить `pytest` и `check_connection.py` — убедиться, что база и тесты живы.
4. Проверить счётчик рецептов: `select count(*) from recipes` (должно быть **768**:
   753 RU + 15 комбо).
5. Продолжить с первого незакрытого этапа в разделе 8.

Ключевой принцип: **не переписывать уже принятые решения** (Auth, zero-shot,
canonical-ингредиенты) без явного запроса пользователя.
