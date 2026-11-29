-- MealEye: поля для импорта рецептов из открытого датасета.
-- Выполнить в Supabase -> SQL Editor -> Run.

alter table public.recipes add column if not exists name_en        text;
alter table public.recipes add column if not exists servings       numeric(4,1);
alter table public.recipes add column if not exists total_weight_g numeric(7,1);
alter table public.recipes add column if not exists kcal_per_100g  numeric(6,1);
alter table public.recipes add column if not exists source_url     text;

-- Уникальность по английскому названию: русский перевод может совпасть
-- у разных блюд, а name_en в датасете уникален.
alter table public.recipes drop constraint if exists recipes_name_source_key;
alter table public.recipes
    add constraint recipes_name_en_source_key unique (name_en, source);

create index if not exists recipes_name_en_idx on public.recipes (name_en);

-- Права для локального импорта секретным ключом.
grant select, insert, update, delete on public.recipes, public.food_calories to service_role;
