"""Dữ liệu data/menu_details.json và phần kiểm tra của scripts/update_menu.py (không đụng Firestore)."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from update_menu import DETAILS, FIELDS, changes, problems  # noqa: E402


@pytest.fixture
def current():
    data = json.loads((ROOT / "fixtures" / "menu_snapshot.json").read_text(encoding="utf-8"))
    return {p["id"]: p for p in data["products"]}


@pytest.fixture
def details():
    return json.loads(DETAILS.read_text(encoding="utf-8"))


def test_every_dish_is_complete_and_keeps_its_ingredients(details, current):
    assert problems(details, current) == []
    assert {d["id"] for d in details} == set(current)
    assert all(d["tastes"] and d["ingredients"] and d["description"] for d in details)


def test_only_three_fields_change_and_second_run_is_empty(details, current):
    todo = changes(details, current)
    assert all(set(diff) <= set(FIELDS) for diff in todo.values())
    after = {i: {**p, **todo.get(i, {})} for i, p in current.items()}
    assert changes(details, after) == {}


def test_no_health_claims(details):
    text = " ".join(d["description"].lower() for d in details)
    assert not any(w in text for w in ("sức kho", "giải nhiệt", "giảm cân", "tốt cho", "thanh lọc"))


@pytest.mark.parametrize("change, word", [
    ({"tastes": ["sweet", "less_sweet"]}, "vừa ngọt"),
    ({"tastes": ["salty"]}, "vị sai"),
    ({"ingredients": ["Nước"]}, "làm mất"),
    ({"name": "Món khác"}, "tên khác"),
    ({"id": "khong-co"}, "không còn"),
])
def test_bad_data_is_stopped(details, current, change, word):
    bad = copy.deepcopy(details)
    bad[0].update(change)
    assert any(word in p for p in problems(bad, current))
