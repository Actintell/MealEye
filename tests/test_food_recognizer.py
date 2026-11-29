"""Тесты каталога блюд для распознавания по фото."""

from modules.food_recognizer import load_catalog, model_ready, prompt_for


def test_catalog_not_empty():
    rows = load_catalog()
    assert len(rows) > 100
    for key in ("name_ru", "name_en", "kcal100", "protein100"):
        assert key in rows[0]


def test_catalog_kcal_reasonable():
    rows = load_catalog()
    assert all(0 <= float(row["kcal100"]) <= 1000 for row in rows)


def test_prompt_contains_english_name():
    prompt = prompt_for({"name_en": "chicken cutlets with buckwheat"})
    assert "chicken cutlets with buckwheat" in prompt
    assert "photo" in prompt


def test_model_ready_is_bool():
    assert isinstance(model_ready(), bool)
