"""MealEye — Streamlit-приложение.

Запуск: streamlit run app.py
Нужны секреты [connections.supabase] (URL + publishable key) и выполненная
схема supabase/schema.sql.
"""

from __future__ import annotations

import base64
import io
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus

import extra_streamlit_components as stx
import pandas as pd
import streamlit as st
from PIL import Image
from st_supabase_connection import SupabaseConnection

from modules.meal_planner import SLOT_TITLES_RU, Targets, generate_plan, is_suitable
from modules.nutrition import build_plan as build_nutrition
from modules.food_recognizer import (
    ModelNotAvailable,
    load_catalog as load_food_catalog,
    model_ready,
    recognize,
)
from modules.recipe_filter import (
    build_name_index,
    canonicalize,
    load_products,
    match_recipes,
)
from modules.shopping import build_shopping_list

st.set_page_config(page_title="MealEye", page_icon="🥗", layout="wide")

conn = st.connection("supabase", type=SupabaseConnection)
client = conn.session_client()

ACTIVITY_RU = {
    "sedentary": "Сидячий образ жизни",
    "light": "Лёгкая активность (1–2 тренировки)",
    "moderate": "Средняя (3–4 тренировки)",
    "active": "Высокая (5–6 тренировок)",
    "very_active": "Очень высокая (спорт ежедневно)",
}
LOGO = Path(__file__).with_name("logo.png")
BRAND_GREEN = "#1f9d55"
REFRESH_COOKIE = "mealeye_refresh"
COOKIE_DAYS = 30
ASSETS = Path(__file__).with_name("assets")
AUTH_BG_CANDIDATES = (
    ASSETS / "auth_bg.png", ASSETS / "auth_bg.jpg",
    ASSETS / "auth_bg.jpeg", ASSETS / "auth_bg.webp",
    Path(__file__).with_name("auth_bg.png"),
)

NAV = {
    "profile": "Личный кабинет",
    "week": "Рацион на неделю",
    "today": "Что поесть сегодня",
    "shopping": "Покупки",
    "photo": "Поиск блюда",
}

STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');

:root {
    --green: #23845a;
    --green-dark: #176345;
    --green-soft: #e7f3ec;
    --page-bg: #f5f8f5;
    --sidebar-bg: #fbfdfb;
    --card-bg: #ffffff;
    --ink: #20342b;
    --muted: #74857c;
    --line: #e5ece7;
    --nav: #52665b;
    --hover: #f0f6f1;
    --hover-border: #e4eee6;
    --link: #b87333;
    --link-hover: #8f5426;
}
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    font-family: 'DM Sans', sans-serif;
    color: var(--ink);
}
/* Ссылки на рецепты — тёплый оранжевый вместо синего */
[data-testid="stMarkdownContainer"] a,
[data-testid="stMarkdownContainer"] a:visited {
    color: var(--link) !important;
    text-decoration: none !important;
    border-bottom: 1px solid color-mix(in srgb, var(--link) 35%, transparent);
}
[data-testid="stMarkdownContainer"] a:hover {
    color: var(--link-hover) !important;
    border-bottom-color: var(--link-hover);
}
h1, h2, h3, [data-testid="stMetricLabel"] {
    font-family: 'Manrope', sans-serif !important;
    color: var(--ink);
}
[data-testid="stAppViewContainer"] {
    background: var(--page-bg);
}
[data-testid="stMain"] .block-container {
    padding-top: 2.2rem;
    padding-bottom: 3rem;
    max-width: 1180px;
}
[data-testid="stSidebar"] {
    background: var(--sidebar-bg);
    border-right: 1px solid var(--line);
    font-family: 'DM Sans', sans-serif;
}
[data-testid="stSidebar"] > div:first-child {
    padding-top: 1.65rem;
    padding-left: 1.15rem;
    padding-right: 1.15rem;
}
[data-testid="stSidebar"] [data-testid="stImage"] {
    display:flex; justify-content:center; width:100%;
}
[data-testid="stSidebar"] [data-testid="stImage"] img {
    width:100%; max-width:210px; height:auto; display:block; margin:0 auto;
}
[data-testid="stSidebar"] .stButton {
    margin: 0.18rem 0;
}
[data-testid="stSidebar"] .stButton > button {
    width:100%; text-align:left; justify-content:flex-start;
    border:1px solid transparent; background:transparent;
    box-shadow:none; border-radius:13px;
    font-family:'DM Sans',sans-serif; font-size:24px; font-weight:600;
    line-height:1.25; padding:0.62rem 0.85rem;
    color:var(--nav); transition:all .15s ease;
}
[data-testid="stSidebar"] .stButton > button > div,
[data-testid="stSidebar"] .stButton > button p {
    text-align:left !important; justify-content:flex-start !important;
    width:100%; margin:0;
}
[data-testid="stSidebar"] .stButton > button:hover {
    background:var(--hover); border-color:var(--hover-border); color:var(--green-dark);
}
[data-testid="stSidebar"] .stButton > button[kind="primary"],
[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] {
    background:var(--green-soft); color:var(--green-dark);
    border-color:var(--hover-border); box-shadow:inset 3px 0 0 var(--green);
}
[data-testid="stSidebar"] .stButton > button[kind="primary"]:hover {
    background:var(--green-soft); color:var(--green-dark);
}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap:0.35rem; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
    text-align:center; width:100%;
}

/* Блоки форм и карточки */
[data-testid="stForm"] {
    width: 100%;
    border:1px solid var(--line);
    border-radius:18px;
    background:var(--card-bg);
    padding:1.2rem 1.35rem;
}
[data-testid="stVerticalBlockBorderWrapper"] {
    border-color:var(--line) !important;
    border-radius:18px !important;
}
[data-testid="stMetric"] {
    background:var(--card-bg); border:1px solid var(--line);
    padding:0.9rem 1rem; border-radius:15px;
}
[data-testid="stMetricLabel"] { color:var(--muted); font-weight:600; }
[data-testid="stMetricValue"] { color:var(--green-dark); font-family:'Manrope',sans-serif; }
input, textarea, [data-baseweb="select"] > div {
    border-radius:11px !important;
}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input {
    border-radius:11px;
}
.stButton > button, [data-testid="stDownloadButton"] > button,
[data-testid="stFormSubmitButton"] > button {
    border-radius:12px; font-weight:600; min-height:2.7rem;
    transition:all .15s ease;
}
.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primary"] {
    background:var(--green); border-color:var(--green); color:white;
}
.stButton > button[kind="primary"]:hover, [data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {
    background:var(--green-dark); border-color:var(--green-dark);
}
[data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stFormSubmitButton"] > button {
    background: var(--green);
    border-color: var(--green);
    color: #ffffff;
}
[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
[data-testid="stFormSubmitButton"] > button:hover {
    background: var(--green-dark);
    border-color: var(--green-dark);
    color: #ffffff;
}
[data-testid="stTabs"] button {
    font-family:'DM Sans',sans-serif; font-weight:600;
}
[data-testid="stExpander"] {
    border:1px solid var(--line); border-radius:15px; background:var(--card-bg);
}
hr { border-color:var(--line); }
[data-testid="stImage"] { display:flex; justify-content:center; width:100%; }
[data-testid="stImage"] img { display:block; margin:0 auto; max-width:240px; height:auto; }
</style>
"""

DARK_CSS = """
<style>
:root {
    --page-bg: #0e1512;
    --sidebar-bg: #121b16;
    --card-bg: #16211b;
    --ink: #e8f1ea;
    --muted: #9fb2a7;
    --line: #26352c;
    --nav: #c8d8ce;
    --hover: #1a2720;
    --hover-border: #27392f;
    --green-soft: #1c3627;
    --green-dark: #8fe3b8;
    --link: #e0a878;
    --link-hover: #f2c79b;
    --background-color: #0e1512;
    --secondary-background-color: #16211b;
    --text-color: #e8f1ea;
}
[data-testid="stAppViewContainer"], [data-testid="stMain"] {
    background: var(--page-bg) !important;
}
/* Верхняя панель с кнопкой Deploy — тоже тёмная */
[data-testid="stHeader"], header[data-testid="stHeader"] {
    background: var(--page-bg) !important;
    border-bottom: none !important;
}
[data-testid="stToolbar"] {
    background: transparent !important;
}
[data-testid="stDecoration"] {
    background: var(--page-bg) !important;
}
[data-testid="stSidebar"] {
    background: var(--sidebar-bg) !important;
    border-right-color: var(--line) !important;
}
[data-testid="stForm"], [data-testid="stMetric"], [data-testid="stExpander"],
[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--card-bg) !important;
    border-color: var(--line) !important;
}
p, span, label, h1, h2, h3, h4, [data-testid="stMarkdownContainer"] {
    color: var(--ink);
}
[data-testid="stCaptionContainer"] p { color: var(--muted) !important; }
input, textarea, [data-baseweb="select"] > div {
    background-color: #1b2620 !important;
    color: var(--ink) !important;
    border-color: #2a3a31 !important;
}
[data-baseweb="popover"], [data-baseweb="menu"] {
    background-color: #1b2620 !important;
}
[data-testid="stMetricValue"] { color: var(--green-dark) !important; }
hr { border-color: var(--line) !important; }
/* Календарь и всплывающие окна */
[data-testid="stDateInput"] input,
[data-testid="stDateInput"] input::-webkit-datetime-edit,
[data-testid="stDateInput"] input::-webkit-datetime-edit-fields-wrapper,
[data-testid="stDateInput"] input::-webkit-datetime-edit-text {
    color: var(--ink) !important;
    -webkit-text-fill-color: var(--ink) !important;
    opacity: 1 !important;
}
[data-testid="stDateInput"] svg { fill: var(--muted) !important; }
[data-testid="stDateInput"] span,
[data-testid="stDateInput"] p,
[data-testid="stDateInput"] div {
    color: var(--ink) !important;
    -webkit-text-fill-color: var(--ink) !important;
}
[data-testid="stDateInputCalendar"] {
    background: #16211b !important;
    color: var(--ink) !important;
    border: 1px solid #2a3a31 !important;
    border-radius: 12px !important;
}
[data-testid="stDateInputCalendar"] * {
    color: var(--ink) !important;
}
[data-testid="stDateInputCalendar"] button {
    background: transparent !important;
}
[data-testid="stDateInputCalendar"] button:hover {
    background: #1b2620 !important;
}
[data-testid="stDateInputCalendar"] [aria-disabled="true"],
[data-testid="stDateInputCalendar"] [aria-disabled="true"] * {
    color: var(--muted) !important;
    opacity: 0.45 !important;
}
[role="dialog"] {
    background: #16211b !important;
    color: var(--ink) !important;
    border-color: #2a3a31 !important;
}
[role="dialog"] * { color: var(--ink) !important; }
[role="dialog"] button { background: transparent !important; }
[role="dialog"] button:hover { background: #1b2620 !important; }
/* Экспандеры: шапка всегда тёмная, не только при наведении */
[data-testid="stExpander"] summary {
    background: var(--card-bg) !important;
    color: var(--ink) !important;
}
[data-testid="stExpander"] summary:hover {
    background: var(--hover) !important;
    color: var(--ink) !important;
}
[data-testid="stExpander"] details[open] summary,
[data-testid="stExpander"] details[open] > summary {
    background: var(--card-bg) !important;
    color: var(--ink) !important;
}
[data-testid="stExpander"] summary span,
[data-testid="stExpander"] summary svg {
    color: var(--ink) !important;
    fill: var(--ink) !important;
}
/* Информационные плашки */
[data-testid="stAlertContainer"] {
    background: #16211b !important;
    border-color: #2a3a31 !important;
    color: var(--ink) !important;
}
[data-testid="stAlertContainer"] p,
[data-testid="stAlertContainer"] span,
[data-testid="stAlertContainer"] div {
    color: var(--ink) !important;
}
/* Загрузка фото */
[data-testid="stFileUploader"] section,
[data-testid="stFileUploaderDropzone"] {
    background: #1b2620 !important;
    border-color: #2a3a31 !important;
    color: var(--ink) !important;
}
[data-testid="stFileUploaderDropzone"] span,
[data-testid="stFileUploaderDropzone"] small,
[data-testid="stFileUploaderDropzone"] p {
    color: var(--muted) !important;
}
/* Кнопки-пункты меню в тёмной теме */
[data-testid="stSidebar"] .stButton > button[kind="secondary"],
[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-secondary"] {
    background: transparent !important;
    border-color: transparent !important;
    color: var(--nav) !important;
}
[data-testid="stSidebar"] .stButton > button[kind="primary"],
[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] {
    background: var(--green-soft) !important;
    color: var(--green-dark) !important;
    border-color: var(--hover-border) !important;
}
[data-testid="stSidebar"] .stButton > button[kind="primary"]:hover {
    background: #244a36 !important;
    color: var(--green-dark) !important;
}
/* Поля ввода, выпадающие списки */
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="select"] > div,
[data-testid="stTextInput"] > div, [data-testid="stNumberInput"] > div,
[data-testid="stTextInputRootElement"], [data-testid="stNumberInputRootElement"],
[data-testid="stNumberInputContainer"],
[data-testid="stSelectboxRootElement"], [data-testid="stDateInputRootElement"] {
    background-color: #1b2620 !important;
    border-color: #2a3a31 !important;
}
[data-testid="stSelectbox"] div,
[data-testid="stDateInput"] div {
    background-color: #1b2620 !important;
    border-color: #2a3a31 !important;
}
[data-baseweb="input"] input, [data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input, [data-baseweb="select"] input,
[data-baseweb="select"] span, [data-baseweb="select"] div {
    background-color: transparent !important;
    color: var(--ink) !important;
}
/* Обычные (вторичные) кнопки в контенте */
.stButton > button[kind="secondary"],
.stButton > button[data-testid="stBaseButton-secondary"],
[data-testid="stDownloadButton"] > button {
    background: #1b2620 !important;
    color: var(--ink) !important;
    border-color: #2a3a31 !important;
}
/* Основные кнопки — зелёные */
[data-testid="stFormSubmitButton"] > button,
[data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stBaseButton-primary"] {
    background: #23845a !important;
    color: #ffffff !important;
    border-color: #23845a !important;
}
[data-testid="stFormSubmitButton"] > button:hover,
[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
[data-testid="stBaseButton-primary"]:hover {
    background: #176345 !important;
    border-color: #176345 !important;
}
</style>
"""


def inject_style(dark: bool = False) -> None:
    st.markdown(STYLE, unsafe_allow_html=True)
    if dark:
        st.markdown(DARK_CSS, unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def _auth_bg_data_uri(path_str: str, mtime: float) -> str:
    """Сжимает фон до 1600 px по ширине и отдаёт data-URI (кэшируется)."""
    image = Image.open(path_str)
    if image.mode != "RGB":
        image = image.convert("RGB")
    if image.width > 1600:
        height = round(image.height * 1600 / image.width)
        image = image.resize((1600, height), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


@st.cache_data(show_spinner=False)
def _logo_data_uri(path_str: str, mtime: float) -> str:
    image = Image.open(path_str)
    if image.width > 700:
        height = round(image.height * 700 / image.width)
        image = image.resize((700, height), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def auth_brand_card() -> None:
    """Логотип в кружке и отдельная плашка с названием поверх фона."""
    uri = _logo_data_uri(str(LOGO), LOGO.stat().st_mtime) if LOGO.exists() else ""
    logo = (f'<img src="{uri}" alt="MealEye" '
            'style="width:78%;height:78%;object-fit:contain;"/>' if uri else "")
    st.markdown(
        "<div style='max-width:560px;margin:0 auto 16px auto;"
        "background:rgba(255,255,255,0.92);backdrop-filter:blur(6px);"
        "-webkit-backdrop-filter:blur(6px);border:1px solid rgba(255,255,255,0.8);"
        "border-radius:24px;box-shadow:0 12px 34px rgba(20,60,40,0.15);"
        "padding:22px 20px;text-align:center;'>"
        "<div style='display:flex;justify-content:center;'>"
        "<div style='width:128px;height:128px;border-radius:50%;"
        "background:#ffffff;display:flex;align-items:center;justify-content:center;"
        "box-shadow:0 8px 24px rgba(20,60,40,0.16);"
        "border:3px solid rgba(255,255,255,0.95);overflow:hidden;'>"
        f"{logo}</div></div>"
        "<div style='display:inline-block;margin-top:14px;padding:5px 24px;"
        "background:#ffffff;border-radius:16px;"
        "box-shadow:0 6px 18px rgba(20,60,40,0.12);'>"
        "<span style='font-family:Manrope,Inter,system-ui,sans-serif;font-weight:700;"
        "font-size:32px;color:#1f9d55;letter-spacing:0.5px;'>MealEye</span></div>"
        "<div style='color:#5b6b60;font-size:17px;margin-top:12px;'>"
        "Правильное питание без лишних хлопот ⸜(｡˃ ᵕ ˂ )⸝♡</div>"
        "</div>",
        unsafe_allow_html=True,
    )


def background_data_uri() -> str | None:
    path = next((p for p in AUTH_BG_CANDIDATES if p.exists()), None)
    if path is None:
        return None
    try:
        return _auth_bg_data_uri(str(path), path.stat().st_mtime)
    except Exception:  # noqa: BLE001 — битый файл не должен ломать вход
        return None


def sidebar_brand(dark: bool = False) -> None:
    """Логотип в кружке и отдельная плашка с названием в сайдбаре."""
    uri = _logo_data_uri(str(LOGO), LOGO.stat().st_mtime) if LOGO.exists() else ""
    card = "rgba(22,33,27,0.92)" if dark else "rgba(255,255,255,0.92)"
    color = "#8fe3b8" if dark else "#1f9d55"
    shadow = "rgba(0,0,0,0.35)" if dark else "rgba(20,60,40,0.16)"
    logo = (f'<img src="{uri}" alt="MealEye" '
            'style="width:78%;height:78%;object-fit:contain;"/>' if uri else "")
    st.sidebar.markdown(
        "<div style='display:flex;justify-content:center;margin:4px 0 12px 0;'>"
        f"<div style='width:104px;height:104px;border-radius:50%;background:{card};"
        "display:flex;align-items:center;justify-content:center;"
        f"box-shadow:0 8px 22px {shadow};border:2px solid rgba(255,255,255,0.85);"
        f"overflow:hidden;'>{logo}</div></div>"
        "<div style='max-width:230px;margin:0 auto 14px auto;text-align:center;"
        f"background:{card};border-radius:14px;padding:7px 10px;"
        f"box-shadow:0 6px 18px {shadow};'>"
        "<span style='font-family:Manrope,Inter,system-ui,sans-serif;font-weight:700;"
        f"font-size:26px;color:{color};letter-spacing:0.5px;'>MealEye</span></div>",
        unsafe_allow_html=True,
    )


def inject_sidebar_background(dark: bool = False) -> None:
    """Фон сайдбара + полупрозрачные плашки для пунктов меню."""
    uri = background_data_uri()
    if uri is None:
        return
    overlay = "rgba(14,21,18,0.5)" if dark else "rgba(245,248,245,0.4)"
    card = "rgba(22,33,27,0.85)" if dark else "rgba(255,255,255,0.82)"
    border = "rgba(255,255,255,0.12)" if dark else "rgba(255,255,255,0.7)"
    active = "rgba(28,54,39,0.95)" if dark else "rgba(227,242,231,0.96)"
    st.markdown(
        "<style>"
        '[data-testid="stSidebar"] {'
        f'background-image: linear-gradient({overlay}, {overlay}), url("{uri}") !important;'
        "background-size: cover; background-position: center; background-repeat: no-repeat;"
        f"border-right: 1px solid {border} !important;"
        "}"
        '[data-testid="stSidebar"] .stButton > button {'
        f"background: {card} !important;"
        f"border: 1px solid {border} !important;"
        "backdrop-filter: blur(4px); -webkit-backdrop-filter: blur(4px);"
        "}"
        '[data-testid="stSidebar"] .stButton > button[kind="secondary"],'
        '[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-secondary"] {'
        f"background: {card} !important;"
        "}"
        '[data-testid="stSidebar"] .stButton > button[kind="primary"] {'
        f"background: {active} !important;"
        "}"
        "</style>",
        unsafe_allow_html=True,
    )


def inject_auth_background() -> None:
    """Фон экрана входа: assets/auth_bg.png (или .jpg/.jpeg/.webp)."""
    uri = background_data_uri()
    if uri is None:
        return
    st.markdown(
        "<style>"
        '[data-testid="stAppViewContainer"] {'
        "background-image: linear-gradient(rgba(245,248,245,0.25), rgba(245,248,245,0.25)),"
        f' url("{uri}");'
        "background-size: cover; background-position: center;"
        "background-attachment: fixed; background-repeat: no-repeat; }"
        '[data-testid="stHeader"] { background: transparent !important; }'
        "/* Карточки поверх фона, чтобы текст не сливался */"
        '[data-testid="stTabs"] {'
        "background: rgba(255,255,255,0.92) !important;"
        "backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px);"
        "border: 1px solid rgba(255,255,255,0.75);"
        "border-radius: 20px; padding: 0.55rem 0.9rem 0.2rem 0.9rem;"
        "max-width: 560px; margin: 0 auto; }"
        '[data-testid="stForm"] {'
        "background: rgba(255,255,255,0.96) !important;"
        "backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px);"
        "border-radius: 18px;"
        "box-shadow: 0 10px 32px rgba(20,60,40,0.12);"
        "max-width: 560px; margin: 0 auto; }"
        "</style>",
        unsafe_allow_html=True,
    )


def catalog() -> dict:
    """Справочник продуктов; кэш сбрасывается при изменении products.csv."""
    path = Path(__file__).with_name("data") / "products.csv"
    return _catalog_cached(path.stat().st_mtime)


@st.cache_data(show_spinner=False)
def _catalog_cached(mtime: float) -> dict:
    return load_products()


def current_user():
    try:
        response = client.auth.get_user()
        return response.user if response else None
    except Exception:  # noqa: BLE001 — нет сессии
        return None


# --------------------------------------------------- сохранение входа (cookie)
def cookie_manager():
    if "cookie_manager" not in st.session_state:
        st.session_state["cookie_manager"] = stx.CookieManager(key="mealeye_cookies")
    return st.session_state["cookie_manager"]


def read_cookies():
    try:
        return cookie_manager().get_all()
    except Exception:  # noqa: BLE001
        return {}


def save_session_cookie(session, key: str = "cookie_save") -> None:
    token = getattr(session, "refresh_token", None)
    if not token:
        return
    try:
        cookie_manager().set(
            REFRESH_COOKIE, token,
            expires_at=datetime.now() + timedelta(days=COOKIE_DAYS),
            key=key,
        )
    except Exception:  # noqa: BLE001
        pass


def clear_session_cookie() -> None:
    try:
        cookie_manager().delete(REFRESH_COOKIE, key="cookie_clear")
    except Exception:  # noqa: BLE001
        pass


def restore_session() -> None:
    """Возвращает вход после перезагрузки страницы по refresh-токену в cookie."""
    if current_user() is not None:
        return
    cookies = read_cookies()
    if cookies is None:
        attempts = st.session_state.get("cookie_attempts", 0)
        if attempts < 3:
            st.session_state["cookie_attempts"] = attempts + 1
            st.rerun()
        return
    st.session_state["cookie_attempts"] = 0
    token = cookies.get(REFRESH_COOKIE)
    if not token:
        return
    try:
        result = client.auth.refresh_session(token)
        if result and result.session:
            save_session_cookie(result.session, key="cookie_restore")
        else:
            clear_session_cookie()
    except Exception:  # noqa: BLE001 — токен истёк/отозван
        clear_session_cookie()


def sync_session_cookie() -> None:
    """Обновляет cookie, если Supabase провернул refresh-токен."""
    try:
        session = client.auth.get_session()
        if not session or not session.refresh_token:
            return
        cookies = read_cookies() or {}
        if cookies.get(REFRESH_COOKIE) != session.refresh_token:
            save_session_cookie(session, key="cookie_sync")
    except Exception:  # noqa: BLE001
        pass


def brand_block(centered: bool = False) -> None:
    """Логотип по центру контейнера + зелёное название под ним."""
    name_size = 34 if centered else 30
    if centered:
        if LOGO.exists():
            left, middle, right = st.columns([1, 2, 1])
            middle.image(str(LOGO), use_container_width=True)
        st.markdown(
            "<div style='text-align:center; font-family:Manrope,Inter,system-ui,sans-serif;"
            f" font-weight:700; font-size:{name_size}px; letter-spacing:0.5px;"
            " color:#1f9d55; margin:0 0 10px 0;'>MealEye</div>",
            unsafe_allow_html=True,
        )
    else:
        if LOGO.exists():
            st.sidebar.image(str(LOGO), use_container_width=True)
        st.sidebar.markdown(
            "<div style='text-align:center; font-family:Manrope,Inter,system-ui,sans-serif;"
            f" font-weight:700; font-size:{name_size}px; letter-spacing:0.5px;"
            " color:#1f9d55; margin:0 0 12px 0;'>MealEye</div>",
            unsafe_allow_html=True,
        )


def recipe_url(recipe: dict) -> str:
    """Ссылка на рецепт: страница-источник или поиск по названию."""
    url = (recipe.get("source_url") or "").strip()
    if url:
        return url
    return "https://yandex.ru/search/?text=" + quote_plus(f"{recipe.get('name', '')} рецепт")


def recipe_link(recipe: dict) -> str:
    return f"[{recipe['name']}]({recipe_url(recipe)})"


# ---------------------------------------------------------------- авторизация
def auth_screen() -> None:
    login_tab, signup_tab = st.tabs(["Вход", "Регистрация"])

    with login_tab:
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            password = st.text_input("Пароль", type="password", key="login_password")
            if st.form_submit_button("Войти", use_container_width=True):
                try:
                    result = client.auth.sign_in_with_password(
                        {"email": email, "password": password}
                    )
                    save_session_cookie(result.session, key="cookie_login")
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Не удалось войти: {exc}")

    with signup_tab:
        with st.form("signup_form"):
            new_email = st.text_input("Email", key="signup_email")
            new_password = st.text_input("Пароль (от 6 символов)", type="password",
                                         key="signup_password")
            if st.form_submit_button("Создать аккаунт", use_container_width=True):
                try:
                    result = client.auth.sign_up({"email": new_email, "password": new_password})
                    if result.session:
                        save_session_cookie(result.session, key="cookie_signup")
                        st.rerun()
                    else:
                        st.success("Аккаунт создан! Проверьте почту и входите ദ്ദി◝ ⩊ ◜.ᐟ")
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Не удалось зарегистрироваться: {exc}")


# -------------------------------------------------------------------- профиль
def load_profile(user) -> dict:
    rows = client.table("users").select("*").eq("id", user.id).execute().data
    return rows[0] if rows else {}


def profile_page(user, profile: dict) -> None:
    st.header("Личный кабинет")
    st.caption("Расскажите о себе — посчитаем норму и подберём рацион под неё")

    defaults = {
        "display_name": profile.get("display_name") or "",
        "gender": profile.get("gender") or "male",
        "age": int(profile.get("age") or 30),
        "weight_kg": float(profile.get("weight_kg") or 70),
        "height_cm": float(profile.get("height_cm") or 175),
        "activity_level": profile.get("activity_level") or "moderate",
    }
    with st.form("profile_form"):
        left, right = st.columns(2)
        with left:
            name = st.text_input("Имя", value=defaults["display_name"])
            gender = st.selectbox(
                "Пол", ["male", "female"],
                index=["male", "female"].index(defaults["gender"]),
                format_func=lambda g: "Мужской" if g == "male" else "Женский",
            )
            age = st.number_input("Возраст", 10, 100, defaults["age"])
            activity = st.selectbox(
                "Активность", list(ACTIVITY_RU),
                index=list(ACTIVITY_RU).index(defaults["activity_level"]),
                format_func=lambda a: ACTIVITY_RU[a],
            )
        with right:
            weight = st.number_input("Вес, кг", 25.0, 300.0, defaults["weight_kg"], step=0.5)
            height = st.number_input("Рост, см", 100.0, 250.0, defaults["height_cm"], step=0.5)
            goal = st.slider("Цель по калориям, % от расхода", -30, 30, 0, step=5,
                             help="0 — поддержание, −15 — похудение, +10 — набор")
        submitted = st.form_submit_button("Рассчитать и сохранить", use_container_width=True)

    if submitted:
        try:
            plan = build_nutrition(
                gender=gender, age=int(age), weight_kg=float(weight),
                height_cm=float(height), activity_level=activity,
                goal_delta_pct=float(goal),
            )
            client.table("users").upsert({
                "id": user.id, "email": user.email, "display_name": name,
                "gender": gender, "age": int(age), "weight_kg": float(weight),
                "height_cm": float(height), "activity_level": activity,
                "target_calories": plan.target_calories,
                "protein_g": plan.protein_g, "fat_g": plan.fat_g, "carbs_g": plan.carbs_g,
            }).execute()
            st.success("Профиль сохранён! Позаботимся о вашем питании ⸜(｡˃ ᵕ ˂ )⸝♡")
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Ошибка: {exc}")

    if profile.get("target_calories"):
        cols = st.columns(5)
        cols[0].metric("Калории", f"{profile['target_calories']:.0f} ккал")
        cols[1].metric("Белки", f"{profile['protein_g']:.0f} г")
        cols[2].metric("Жиры", f"{profile['fat_g']:.0f} г")
        cols[3].metric("Углеводы", f"{profile['carbs_g']:.0f} г")
        cols[4].metric("ИМТ", f"{profile['weight_kg'] / (profile['height_cm'] / 100) ** 2:.1f}")


# ------------------------------------------------------------------- продукты
def user_pantry(user) -> list[dict]:
    return client.table("products").select("id,name,display_name,category").eq(
        "user_id", user.id
    ).order("display_name").execute().data


def pantry_block(user, expanded: bool = False) -> list[str]:
    """Блок «что есть дома» + возвращает canonical_id."""
    products = catalog()
    options = sorted({p.display_ru for p in products.values()})
    index = build_name_index(products)

    with st.expander("Что есть дома (продукты)", expanded=expanded):
        left, right = st.columns([3, 1])
        choice = left.selectbox(
            "Продукт", options, index=None, placeholder="Начните вводить название…",
            key="pantry_choice",
        )
        right.write("")
        right.write("")
        if right.button("Добавить", use_container_width=True, disabled=not choice):
            canonical = canonicalize(choice, index)
            name = canonical or choice.lower()
            existing = {row["name"] for row in user_pantry(user)}
            if name in existing:
                st.warning(f"«{choice}» уже есть в списке продуктов.")
            else:
                try:
                    client.table("products").insert({
                        "user_id": user.id,
                        "name": name,
                        "display_name": choice,
                        "category": products[canonical].category if canonical in products else "прочее",
                    }).execute()
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Не удалось добавить: {exc}")

        rows = user_pantry(user)
        if not rows:
            st.info("Пока пусто. Добавьте хотя бы основные продукты — рацион станет точнее.")
        else:
            for row in rows:
                col_name, col_cat, col_del = st.columns([3, 2, 1])
                col_name.write(row["display_name"])
                col_cat.caption(row["category"])
                if col_del.button("Удалить", key=f"del_{row['id']}"):
                    client.table("products").delete().eq("id", row["id"]).execute()
                    st.rerun()
    return [row["name"] for row in user_pantry(user)]


# ----------------------------------------------------------------------- план
def load_recipes() -> list[dict]:
    rows: list[dict] = []
    for category in ("breakfast", "lunch", "dinner", "snack"):
        rows.extend(
            client.table("recipes")
            .select("id,name,category,calories,protein,fat,carbs,kcal_per_100g,"
                    "ingredients,ingredients_detail,source_url")
            .eq("category", category)
            .limit(1000)
            .execute()
            .data
        )
    return rows


def _plan_to_state(plan, plan_date: date, target: float) -> dict:
    return {
        "date": plan_date.isoformat(),
        "target": target,
        "slots": [
            {"slot": s.slot, "recipe": s.recipe, "target": s.target_calories,
             "coverage": s.coverage}
            for s in plan.slots
        ],
        "calories": plan.calories, "protein": plan.protein,
        "fat": plan.fat, "carbs": plan.carbs,
        "deviation": plan.deviation_pct, "within": plan.within_tolerance,
    }


def _render_plan(plan_state: dict) -> None:
    cols = st.columns(4)
    for col, slot in zip(cols, plan_state["slots"]):
        recipe = slot["recipe"]
        with col:
            st.markdown(f"**{SLOT_TITLES_RU[slot['slot']]}**")
            st.markdown(f"**[{recipe['name']}]({recipe_url(recipe)})**")
            st.caption(
                f"{float(recipe['calories']):.0f} ккал · "
                f"Б {float(recipe['protein']):.0f} / Ж {float(recipe['fat']):.0f} / "
                f"У {float(recipe['carbs']):.0f}"
            )
            if recipe.get("kcal_per_100g"):
                st.caption(f"{float(recipe['kcal_per_100g']):.0f} ккал/100 г")
            if slot.get("coverage"):
                st.caption(f"продукты дома: {slot['coverage']:.0%}")

    total = st.columns(5)
    total[0].metric("Итого", f"{plan_state['calories']:.0f} ккал")
    total[1].metric("Белки", f"{plan_state['protein']:.0f} г")
    total[2].metric("Жиры", f"{plan_state['fat']:.0f} г")
    total[3].metric("Углеводы", f"{plan_state['carbs']:.0f} г")
    total[4].metric("Отклонение", f"{plan_state['deviation']:.1f} %")


def week_page(user, profile: dict) -> None:
    st.header("Рацион на неделю")
    st.caption("Семь дней заботы о себе — без повторов и с учётом продуктов дома ᐟ.ᐟ")

    today = date.today()
    monday = today - timedelta(days=today.weekday())
    col_start, col_cal = st.columns(2)
    start = col_start.date_input("Начало недели (понедельник)", value=monday)
    target = col_cal.number_input("Цель, ккал/день", 800.0, 5000.0,
                                  float(profile.get("target_calories") or 2000), step=50.0)

    pantry = pantry_block(user)

    if st.button("Составить рацион на неделю", type="primary", use_container_width=True):
        with st.spinner("Подбираем семь дней… это займёт пару секунд ⸜(｡˃ ᵕ ˂ )⸝"):
            try:
                recipes = load_recipes()
                products = catalog()
                used: set = set()
                days: list[dict] = []
                for offset in range(7):
                    day = start + timedelta(days=offset)
                    available = [r for r in recipes if r["id"] not in used]
                    plan = generate_plan(available, Targets(target), pantry=pantry,
                                         products=products)
                    ids = [s.recipe["id"] for s in plan.slots]
                    used.update(ids)
                    day_state = _plan_to_state(plan, day, target)
                    day_state["rejected"] = sorted(ids)
                    days.append(day_state)
                st.session_state["week"] = {"start": start.isoformat(), "days": days}
            except Exception as exc:  # noqa: BLE001
                st.error(f"Не удалось собрать рацион: {exc}")

    week = st.session_state.get("week")
    if not week:
        st.info("Нажмите кнопку — соберём неделю. Всё получится ദ്ദി◝ ⩊ ◜.ᐟ")
        return

    for index, day in enumerate(week["days"]):
        with st.expander(f"{day['date']} — {day['calories']:.0f} ккал "
                         f"({day['deviation']:.1f} % от цели)", expanded=False):
            _render_plan(day)
            if st.button("Показать другие блюда на этот день", key=f"regen_{index}",
                         use_container_width=True):
                try:
                    others = {
                        slot["recipe"]["id"]
                        for other_index, other in enumerate(week["days"]) if other_index != index
                        for slot in other["slots"]
                    }
                    rejected = set(day.get("rejected", []))
                    available = [
                        r for r in load_recipes()
                        if r["id"] not in others and r["id"] not in rejected
                    ]
                    new_plan = generate_plan(
                        available, Targets(float(day["target"])),
                        pantry=pantry, products=catalog(),
                    )
                    new_day = _plan_to_state(
                        new_plan, date.fromisoformat(day["date"]), float(day["target"])
                    )
                    new_ids = {s.recipe["id"] for s in new_plan.slots}
                    new_day["rejected"] = sorted(rejected | new_ids)
                    week["days"][index] = new_day
                    st.session_state["week"] = week
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Не удалось подобрать другой вариант: {exc}")

    if st.button("Сохранить неделю", use_container_width=True):
        try:
            for day in week["days"]:
                ids = {slot["slot"]: slot["recipe"]["id"] for slot in day["slots"]}
                client.table("meal_plans").upsert({
                    "user_id": user.id,
                    "plan_date": day["date"],
                    "breakfast_id": ids.get("breakfast"),
                    "lunch_id": ids.get("lunch"),
                    "dinner_id": ids.get("dinner"),
                    "snack_id": ids.get("snack"),
                    "total_calories": day["calories"],
                    "total_protein": day["protein"],
                    "total_fat": day["fat"],
                    "total_carbs": day["carbs"],
                }, on_conflict="user_id,plan_date").execute()
            st.success("Неделя сохранена! Вы молодец")
        except Exception as exc:  # noqa: BLE001
            st.error(f"Не удалось сохранить: {exc}")


# ------------------------------------------------------------ что поесть сегодня
def today_page(user, profile: dict) -> None:
    st.header("Что поесть сегодня")
    st.caption("Покажем блюда из того, что уже есть дома — просто выберите приём пищи")

    pantry = pantry_block(user, expanded=not user_pantry(user))

    col_cat, col_kcal = st.columns(2)
    category = col_cat.selectbox(
        "Приём пищи", ["lunch", "dinner", "breakfast", "snack"],
        format_func=lambda c: SLOT_TITLES_RU[c],
    )
    target = float(profile.get("target_calories") or 2000)
    share = {"breakfast": 0.25, "lunch": 0.30, "dinner": 0.35, "snack": 0.10}[category]
    budget = int(target * share)
    col_kcal.metric("Ориентир по калориям", f"{budget} ккал")

    if st.button("Подобрать блюда", type="primary", use_container_width=True):
        try:
            products = catalog()
            matches = match_recipes(load_recipes(), pantry, products,
                                    min_coverage=0.34, limit=100)
            result = []
            for match in matches:
                if match.recipe.get("category") != category:
                    continue
                if not is_suitable(match.recipe, category):
                    continue
                if abs(float(match.recipe["calories"]) - budget) > budget * 0.55:
                    continue
                result.append(match)
            st.session_state["today_matches"] = result[:12]
        except Exception as exc:  # noqa: BLE001
            st.error(f"Не получилось: {exc}")

    matches = st.session_state.get("today_matches")
    if not matches:
        st.info("Выберите приём пищи и нажмите кнопку ⸜(｡˃ ᵕ ˂ )⸝")
        return

    for match in matches:
        recipe = match.recipe
        with st.container(border=True):
            left, right = st.columns([3, 1])
            left.markdown(f"**[{recipe['name']}]({recipe_url(recipe)})**")
            left.caption(
                f"{float(recipe['calories']):.0f} ккал/порция · "
                f"{float(recipe.get('kcal_per_100g') or 0):.0f} ккал/100 г · "
                f"продукты дома: {match.coverage:.0%}"
            )
            right.write(f"не хватает: **{len(match.missing)}**")


# -------------------------------------------------------------------- покупки
def shopping_page(user) -> None:
    st.header("Список покупок")
    st.caption("Соберём всё, чего не хватает на неделю — и ничего лишнего")

    week = st.session_state.get("week")
    if not week:
        st.info("Сначала составьте рацион на неделю.")
        return

    include_staples = st.checkbox("Показать специи и базовое (соль, масло, сахар)",
                                  value=False, key="shopping_staples")
    pantry = set(pantry_block(user)) if st.checkbox(
        "Учесть продукты дома", value=True, key="shopping_use_pantry"
    ) else set()

    recipes = [slot["recipe"] for day in week["days"] for slot in day["slots"]]
    shopping = build_shopping_list(recipes, pantry, catalog(), include_staples=include_staples)
    if not shopping.items:
        st.success("Всё есть дома — покупать ничего не нужно! ⸜(｡˃ ᵕ ˂ )⸝♡")
        return

    st.caption(f"Позиций: {len(shopping.items)}")
    for category, items in shopping.groups.items():
        st.markdown(f"**{category.capitalize()}**")
        for item in items:
            grams = f"{item.grams:.0f} г" if item.grams else "количество уточнить"
            mark = " ~" if item.approximate else ""
            st.write(f"- {item.display_ru} — {grams}{mark}")
            with st.expander("из каких блюд"):
                st.write("\n".join(item.entries))

    table = pd.DataFrame([
        {"Продукт": i.display_ru, "Категория": i.category,
         "Граммы": i.grams if i.grams else None, "Приблизительно": i.approximate}
        for i in shopping.items
    ])
    st.download_button(
        "Скачать CSV", table.to_csv(index=False).encode("utf-8-sig"),
        file_name="shopping.csv", mime="text/csv",
    )


# ----------------------------------------------------------------------- фото
@st.cache_data(show_spinner=False)
def food_catalog() -> list[dict]:
    return load_food_catalog()


def photo_page() -> None:
    st.header("Поиск блюда")
    st.caption("Найдите блюдо по названию или загрузите фото — подскажем "
               "блюдо и ккал/100 г.")

    foods = food_catalog()
    names = [item["name_ru"] for item in foods]
    choice = st.selectbox(
        "Найти блюдо по названию", names, index=None,
        placeholder="Начните вводить название…", key="food_search",
    )
    if choice:
        row = next(item for item in foods if item["name_ru"] == choice)
        cols = st.columns(4)
        cols[0].metric("Калории", f"{float(row['kcal100']):.0f} ккал/100 г")
        cols[1].metric("Белки", f"{float(row['protein100']):.1f} г")
        cols[2].metric("Жиры", f"{float(row['fat100']):.1f} г")
        cols[3].metric("Углеводы", f"{float(row['carbs100']):.1f} г")

    st.divider()
    uploaded = st.file_uploader("Фото блюда", type=["jpg", "jpeg", "png", "webp"])
    image = None
    if uploaded is not None:
        image = Image.open(uploaded)
        st.image(image, width=320)

    if not model_ready():
        st.warning(
            "Модель распознавания ещё не скачана. Один раз выполните команду ниже "
            "(может понадобиться VPN):"
        )
        st.code(".\\\\.venv\\\\Scripts\\\\python.exe scripts\\\\download_model.py", language="powershell")
        st.caption("После скачивания перезапустите приложение — распознавание включится.")
        return

    if image is None:
        return

    if st.button("Распознать блюдо", type="primary", use_container_width=True):
        try:
            with st.spinner("Смотрю на фото…"):
                results = recognize(image, top_k=5)
        except ModelNotAvailable as exc:
            st.warning(str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            st.error(f"Не удалось распознать: {exc}")
            return

        st.markdown("#### Похоже на…")
        for item in results:
            with st.container(border=True):
                left, right = st.columns([3, 1])
                left.markdown(f"**{item['name_ru']}**")
                left.caption(
                    f"{item['kcal100']:.0f} ккал/100 г · "
                    f"Б {item['protein100']:.1f} / Ж {item['fat100']:.1f} / "
                    f"У {item['carbs100']:.1f}"
                )
                right.progress(min(max(item["confidence"], 0.0), 1.0),
                               text=f"{item['confidence']:.0%}")
        st.caption("Модель предлагает — окончательно подтверждайте сами.")


# ------------------------------------------------------------------------ main
def main() -> None:
    dark = bool(st.session_state.get("dark_mode", False))
    inject_style(dark)
    restore_session()
    user = current_user()
    if user is None:
        inject_auth_background()
        auth_brand_card()
        auth_screen()
        return

    sync_session_cookie()
    inject_sidebar_background(dark)
    sidebar_brand(dark)
    profile = load_profile(user)

    st.sidebar.markdown(
        "<div style='height:22px'></div>"
        "<div style='background:var(--green-soft); border:1px solid var(--line); border-radius:14px;"
        "padding:12px 10px; margin:12px 0 24px 0; text-align:center;'>"
        "<div style='font-size:11px; font-weight:700; letter-spacing:1px; color:var(--muted);"
        " text-transform:uppercase; margin-bottom:5px;'>Вы вошли как</div>"
        f"<div style='font-size:13px; font-weight:600; color:var(--green-dark); word-break:break-word;'>{user.email}</div>"
        "</div>"
        "<div style='font-size:11px; font-weight:700; letter-spacing:1.2px; color:var(--muted);"
        " margin:0 0 9px 5px; text-transform:uppercase;'>Навигация</div>",
        unsafe_allow_html=True,
    )

    if "page" not in st.session_state:
        st.session_state["page"] = "profile"
    for key, label in NAV.items():
        active = st.session_state["page"] == key
        if st.sidebar.button(
            label, key=f"nav_{key}", use_container_width=True,
            type="primary" if active else "secondary",
        ):
            st.session_state["page"] = key
            st.rerun()
    page = st.session_state["page"]

    st.sidebar.toggle("Тёмная тема", key="dark_mode")
    st.sidebar.divider()
    if st.sidebar.button("Выйти", use_container_width=True):
        clear_session_cookie()
        client.auth.sign_out()
        for key in ("week", "today_matches", "plan", "matches"):
            st.session_state.pop(key, None)
        st.session_state["page"] = "profile"
        st.rerun()

    if page == "profile":
        profile_page(user, profile)
    elif page == "week":
        week_page(user, profile)
    elif page == "today":
        today_page(user, profile)
    elif page == "shopping":
        shopping_page(user)
    else:
        photo_page()


if __name__ == "__main__":
    main()
