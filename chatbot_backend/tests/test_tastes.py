"""Gợi ý theo vị: `loai` của model → vị admin chọn (products.tastes)."""

import json
from pathlib import Path

import pytest

from app import tastes
from app.recommend import Ask, describe, recommend, Constraints

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def products():
    """Menu chụp sẵn + chi tiết đã ghi lên Firestore ngày 13/12/2026 (data/menu_details.json)."""
    menu = json.loads((ROOT / "fixtures" / "menu_snapshot.json").read_text(encoding="utf-8"))["products"]
    details = {d["id"]: d for d in json.loads((ROOT / "data" / "menu_details.json").read_text(encoding="utf-8"))}
    return [{**p, "ingredients": details[p["id"]]["ingredients"], "tastes": details[p["id"]]["tastes"]} for p in menu]


def tastes_of(products, name):
    return set(next(p for p in products if p["name"] == name)["tastes"])


def shown(r):
    return [i["name"] for i in r.personal + r.popular]


@pytest.mark.parametrize("text, want, avoid, rest", [
    ("ngọt", {"sweet"}, set(), ""),
    ("món chua chua", {"sour"}, set(), ""),
    ("chua chua ngọt ngọt", {"sour", "sweet"}, set(), ""),
    ("có vị béo ngậy", {"creamy"}, set(), ""),
    ("vi dang nhe", {"bitter"}, set(), ""),
    ("thanh mát", {"light"}, set(), ""),
    ("ít ngọt", {"less_sweet"}, set(), ""),
    ("không quá ngọt", {"less_sweet"}, set(), ""),
    ("ít đường", {"less_sweet"}, set(), ""),
    ("trà ít ngọt", {"less_sweet"}, set(), "tra"),
    ("trà sữa béo", {"creamy"}, set(), "tra sua"),
    ("không đắng", set(), {"bitter"}, ""),
    ("ngọt nhưng không béo", {"sweet"}, {"creamy"}, ""),
])
def test_parse(text, want, avoid, rest):
    t = tastes.parse(text)
    assert (t.want, t.avoid, t.rest) == (want, avoid, rest)


@pytest.mark.parametrize("text", [None, "", "trà", "có trân châu", "cà phê", "sữa chua", "thanh long", "nước ngọt",
                                  "đang bán chạy", "món chưa uống"])
def test_not_a_taste(text):
    assert tastes.parse(text) is None


@pytest.mark.parametrize("like, code", [("ngọt", "sweet"), ("chua chua", "sour"), ("đắng", "bitter"),
                                        ("béo béo", "creamy"), ("thanh", "light"), ("ít ngọt", "less_sweet")])
def test_only_dishes_with_that_taste(products, like, code):
    ids = {p["name"]: p["id"] for p in products}
    r = recommend(products, Ask(like=like), popular={ids["Cà phê đen"]: 99, ids["Bạc Xỉu"]: 50})
    assert r.status == "recommend" and shown(r) and "chưa tìm được" not in r.text
    assert all(code in tastes_of(products, n) for n in shown(r))
    assert r.constraints["like"] == like  # "rẻ hơn" sau đó vẫn giữ vị


def test_sweet_never_shows_black_coffee(products):
    ids = {p["name"]: p["id"] for p in products}
    r = recommend(products, Ask(like="ngọt"), purchases={ids["Cà phê đen"]: 9})
    assert len(shown(r)) == 5 and "Cà phê đen" not in shown(r)


def test_taste_with_kind_price_and_temp(products):
    r = recommend(products, Ask(like="trà chua", gia="dưới 20k", temp="cold"))
    assert set(shown(r)) == {"Trà Atiso", "Trà mãng cầu"}
    assert "trà chua đá dưới 20.000đ" in r.text
    assert describe(Constraints(temp="cold", like="ngọt", budget=30000, budget_op="lt")) == "món đá ngọt dưới 30.000đ"


def test_avoided_taste(products):
    r = recommend(products, Ask(like="cà phê không đắng"))
    assert shown(r) and all("bitter" not in tastes_of(products, n) for n in shown(r))


def test_cheaper_keeps_taste(products):
    r = recommend(products, Ask(like="chua"))
    for _ in range(9):
        nxt = recommend(products, Ask(compare="cheaper"), previous=r.constraints)
        if nxt.status != "recommend":
            break
        assert all("sour" in tastes_of(products, n) for n in shown(nxt))
        r = nxt
    assert "món chua rẻ nhất" in nxt.text


def test_no_dish_has_that_combination(products):
    r = recommend(products, Ask(like="cà phê chua"))
    assert r.text.startswith("Dạ, mình chưa tìm được món đúng ý bạn.") and "like" not in r.constraints


def test_dishes_without_taste_never_match(products):
    plain = [{k: v for k, v in p.items() if k != "tastes"} for p in products]
    for like in ("ngọt", "không đắng"):
        assert "chưa tìm được" in recommend(plain, Ask(like=like)).text
    odd = [{**products[0], "tastes": "sweet"}, {**products[1], "tastes": None}]
    assert "chưa tìm được" in recommend(odd, Ask(like="ngọt")).text
