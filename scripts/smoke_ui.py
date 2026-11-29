"""Smoke-тест UI: логин, недельный рацион, сохранение профиля и недели.

Создаёт временного пользователя uitest@example.com через admin-ключ,
прогоняет app.py через Streamlit AppTest и удаляет пользователя в finally.
Запускать из папки MealEye: python scripts/smoke_ui.py
"""

import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from streamlit.testing.v1 import AppTest
from supabase import create_client

APP = Path(__file__).resolve().parent.parent / "app.py"
secrets = tomllib.loads(Path(".streamlit/secrets.toml").read_text(encoding="utf-8"))
c = secrets["connections"]["supabase"]
admin = create_client(c["SUPABASE_URL"], secrets["admin"]["SUPABASE_SECRET_KEY"])

EMAIL = "uitest@example.com"
PASSWORD = "Test12345!"

for user in admin.auth.admin.list_users():
    if user.email == EMAIL:
        admin.auth.admin.delete_user(user.id)

created = admin.auth.admin.create_user({"email": EMAIL, "password": PASSWORD, "email_confirm": True})
uid = created.user.id
print("создан тестовый пользователь:", uid)

try:
    at = AppTest.from_file(str(APP), default_timeout=300).run()
    at.text_input(key="login_email").set_value(EMAIL)
    at.text_input(key="login_password").set_value(PASSWORD)
    at.button[0].click().run()
    print("исключения после входа:", [e.value for e in at.exception])
    print("меню:", [b.label for b in at.sidebar.button][:7])

    [b for b in at.button if b.label == "Рацион на неделю"][0].click().run()
    [b for b in at.button if b.label.startswith("Составить")][0].click().run()
    print("исключения после недели:", [e.value for e in at.exception])
    print("метрики:", [(m.label, m.value) for m in at.metric][:6])
    print("ошибки:", [e.value for e in at.error])
    links = [m.value for m in at.markdown if "http" in str(m.value)][:4]
    print("ссылки на блюда:", links)

    save = [b for b in at.button if b.label == "Сохранить неделю"]
    if save:
        save[0].click().run()
        print("исключения после сохранения недели:", [e.value for e in at.exception])

    [b for b in at.button if b.label == "Личный кабинет"][0].click().run()
    [b for b in at.button if b.label == "Рассчитать и сохранить"][0].click().run()
    print("исключения после профиля:", [e.value for e in at.exception])

    [b for b in at.button if b.label == "Поиск блюда"][0].click().run()
    print("исключения на поиске блюда:", [e.value for e in at.exception])

    food_box = [s for s in at.selectbox if s.label.startswith("Найти блюдо")]
    if food_box:
        food_box[0].set_value(food_box[0].options[0]).run()
        print("исключения после выбора блюда:", [e.value for e in at.exception])
        print("метрики блюда:", [(m.label, m.value) for m in at.metric][:4])

    user_client = create_client(c["SUPABASE_URL"], c["SUPABASE_PUBLISHABLE_KEY"])
    user_client.auth.sign_in_with_password({"email": EMAIL, "password": PASSWORD})
    profile = user_client.table("users").select("target_calories,protein_g").eq("id", uid).execute().data
    plans = user_client.table("meal_plans").select("plan_date,total_calories").eq("user_id", uid).execute().data
    print("профиль в БД:", profile)
    print("дней в БД:", len(plans), "| первый:", plans[:1])
finally:
    admin.auth.admin.delete_user(uid)
    print("тестовый пользователь удалён")
