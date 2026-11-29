-- ============================================================
--  MealEye — схема БД для Supabase (PostgreSQL) с авторизацией
--
--  Как применить:
--    Supabase -> SQL Editor -> New query -> вставить весь файл -> Run.
--
--  Схема рассчитана на Supabase Auth (email + пароль):
--    * public.users.id = auth.users.id (1:1 с аккаунтом);
--    * RLS: пользователь видит и меняет только свои строки;
--    * рецепты и справочник калорий — только чтение для всех,
--      запись — через secret/service_role ключ (локальный импорт).
--
--  Если ранее уже запускалась старая версия схемы — сначала
--  выполнить supabase/reset.sql.
-- ============================================================

create extension if not exists "pgcrypto";

-- ------------------------------------------------------------
-- 1. users — профиль и рассчитанные нормы КБЖУ (1 строка = 1 аккаунт)
-- ------------------------------------------------------------
create table if not exists public.users (
    id              uuid primary key references auth.users(id) on delete cascade,
    email           text,
    display_name    text,
    gender          text check (gender in ('male', 'female')),
    age             smallint check (age between 10 and 100),
    weight_kg       numeric(5,1) check (weight_kg between 25 and 300),
    height_cm       numeric(5,1) check (height_cm between 100 and 250),
    activity_level  text check (activity_level in
                        ('sedentary', 'light', 'moderate', 'active', 'very_active')),
    target_calories numeric(6,1),
    protein_g       numeric(6,1),
    fat_g           numeric(6,1),
    carbs_g         numeric(6,1),
    created_at      timestamptz not null default now(),
    updated_at      timestamptz not null default now()
);

-- ------------------------------------------------------------
-- 2. recipes — общая база рецептов (импорт из CSV)
-- ------------------------------------------------------------
create table if not exists public.recipes (
    id                 uuid primary key default gen_random_uuid(),
    name               text not null,
    category           text not null default 'main',   -- breakfast/lunch/dinner/snack/dessert/main
    -- нормализованные названия ингредиентов: пересечение с продуктами (&&)
    ingredients        text[] not null default '{}',
    -- детализация для списка покупок: [{"name": "...", "amount": 100, "unit": "g"}]
    ingredients_detail jsonb  not null default '[]'::jsonb,
    calories           numeric(6,1) not null,          -- на 1 порцию
    protein            numeric(5,1) not null default 0,
    fat                numeric(5,1) not null default 0,
    carbs              numeric(5,1) not null default 0,
    source             text not null default 'custom',
    source_url         text,
    created_at         timestamptz not null default now(),
    unique (name, source)
);

create index if not exists recipes_ingredients_gin
    on public.recipes using gin (ingredients);
create index if not exists recipes_category_idx
    on public.recipes (category);

-- ------------------------------------------------------------
-- 3. products — что есть дома (бинарно: есть/нет), у каждого своё
-- ------------------------------------------------------------
create table if not exists public.products (
    id           uuid primary key default gen_random_uuid(),
    user_id      uuid not null default auth.uid()
                 references auth.users(id) on delete cascade,
    name         text not null,                        -- нормализованное имя
    display_name text not null,
    category     text not null default 'прочее',
    created_at   timestamptz not null default now(),
    unique (user_id, name)
);

-- ------------------------------------------------------------
-- 4. meal_plans — план питания на день
-- ------------------------------------------------------------
create table if not exists public.meal_plans (
    id             uuid primary key default gen_random_uuid(),
    user_id        uuid not null default auth.uid()
                   references auth.users(id) on delete cascade,
    plan_date      date not null default current_date,
    breakfast_id   uuid references public.recipes(id) on delete set null,
    lunch_id       uuid references public.recipes(id) on delete set null,
    dinner_id      uuid references public.recipes(id) on delete set null,
    snack_id       uuid references public.recipes(id) on delete set null,
    total_calories numeric(7,1),
    total_protein  numeric(6,1),
    total_fat      numeric(6,1),
    total_carbs    numeric(6,1),
    created_at     timestamptz not null default now(),
    unique (user_id, plan_date)
);

-- ------------------------------------------------------------
-- 5. food_calories — справочник ккал/100 г для 101 класса Food-101
-- ------------------------------------------------------------
create table if not exists public.food_calories (
    food101_class      text primary key,               -- 'pizza', 'sushi', ...
    display_name       text not null,                  -- 'Пицца'
    calories_per_100g  numeric(6,1) not null,
    protein_per_100g   numeric(5,1) not null default 0,
    fat_per_100g       numeric(5,1) not null default 0,
    carbs_per_100g     numeric(5,1) not null default 0,
    source             text
);

-- ------------------------------------------------------------
-- 6. Автосоздание профиля при регистрации
-- ------------------------------------------------------------
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.users (id, email, display_name)
    values (new.id, new.email, new.raw_user_meta_data ->> 'display_name')
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

-- ------------------------------------------------------------
-- 7. updated_at
-- ------------------------------------------------------------
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists users_set_updated_at on public.users;
create trigger users_set_updated_at
    before update on public.users
    for each row execute function public.set_updated_at();

-- ------------------------------------------------------------
-- 8. Права доступа (grants) + Row Level Security
--    grants открывают таблицу, RLS решает, какие строки видны.
-- ------------------------------------------------------------
grant usage on schema public to anon, authenticated;

grant select on public.recipes, public.food_calories to anon, authenticated;
grant select, insert, update, delete on public.users, public.products, public.meal_plans
    to authenticated;
-- service_role: только локальный импорт данных (секретный ключ)
grant select, insert, update, delete on public.recipes, public.food_calories to service_role;

alter table public.users         enable row level security;
alter table public.recipes       enable row level security;
alter table public.products      enable row level security;
alter table public.meal_plans    enable row level security;
alter table public.food_calories enable row level security;

-- users: только своя строка
drop policy if exists users_select_own on public.users;
create policy users_select_own on public.users
    for select to authenticated using (auth.uid() = id);

drop policy if exists users_insert_own on public.users;
create policy users_insert_own on public.users
    for insert to authenticated with check (auth.uid() = id);

drop policy if exists users_update_own on public.users;
create policy users_update_own on public.users
    for update to authenticated
    using (auth.uid() = id) with check (auth.uid() = id);

-- products: только свои продукты
drop policy if exists products_select_own on public.products;
create policy products_select_own on public.products
    for select to authenticated using (auth.uid() = user_id);

drop policy if exists products_insert_own on public.products;
create policy products_insert_own on public.products
    for insert to authenticated with check (auth.uid() = user_id);

drop policy if exists products_update_own on public.products;
create policy products_update_own on public.products
    for update to authenticated
    using (auth.uid() = user_id) with check (auth.uid() = user_id);

drop policy if exists products_delete_own on public.products;
create policy products_delete_own on public.products
    for delete to authenticated using (auth.uid() = user_id);

-- meal_plans: только свои планы
drop policy if exists meal_plans_select_own on public.meal_plans;
create policy meal_plans_select_own on public.meal_plans
    for select to authenticated using (auth.uid() = user_id);

drop policy if exists meal_plans_insert_own on public.meal_plans;
create policy meal_plans_insert_own on public.meal_plans
    for insert to authenticated with check (auth.uid() = user_id);

drop policy if exists meal_plans_update_own on public.meal_plans;
create policy meal_plans_update_own on public.meal_plans
    for update to authenticated
    using (auth.uid() = user_id) with check (auth.uid() = user_id);

drop policy if exists meal_plans_delete_own on public.meal_plans;
create policy meal_plans_delete_own on public.meal_plans
    for delete to authenticated using (auth.uid() = user_id);

-- recipes / food_calories: читают все, пишет только сервер (service_role)
drop policy if exists recipes_read_all on public.recipes;
create policy recipes_read_all on public.recipes
    for select to anon, authenticated using (true);

drop policy if exists food_calories_read_all on public.food_calories;
create policy food_calories_read_all on public.food_calories
    for select to anon, authenticated using (true);

-- ------------------------------------------------------------
-- 9. Проверка: 5 таблиц + политики
-- ------------------------------------------------------------
select table_name
from information_schema.tables
where table_schema = 'public'
  and table_name in ('users', 'recipes', 'products', 'meal_plans', 'food_calories')
order by table_name;
