-- ============================================================
--  MealEye — сброс схемы (ТОЛЬКО для локальной разработки!)
--  Удаляет все таблицы приложения и связанные функции.
--  Аккаунты в auth.users НЕ удаляются.
--  После запуска заново выполнить supabase/schema.sql.
-- ============================================================

drop table if exists public.meal_plans    cascade;
drop table if exists public.products      cascade;
drop table if exists public.users         cascade;
drop table if exists public.recipes       cascade;
drop table if exists public.food_calories cascade;

drop function if exists public.handle_new_user() cascade;
drop function if exists public.set_updated_at() cascade;
