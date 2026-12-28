"""Khớp tên món trên menu thật (25 món chụp ngày 08/12/2026)."""

import pytest

from app.catalog import match, named, nearest, normalize


def names(query, products):
    return sorted(p["name"] for p in match(query, products))


def test_normalize():
    assert normalize("  Trà  ĐÀO Cam Sả ") == "tra dao cam sa"
    assert normalize("Bạc Xỉu") == "bac xiu"


def test_snapshot_has_demo_cases(products):
    """Nếu ai đó sửa menu demo rồi chụp lại, test này báo để cập nhật các test khác."""
    by_name = {p["name"]: p for p in products}
    assert len(products) == 25
    assert by_name["Trà vải"]["is_available"] is False
    assert not by_name["Trà lựu đỏ"].get("ingredients")
    assert sorted(by_name["Trà gừng mật ong"]["price"]) == ["M", "S"]


@pytest.mark.parametrize(
    "query, expected",
    [
        ("bac xiu", ["Bạc Xỉu"]),  # không dấu, khớp đúng tên
        ("BẠC XỈU", ["Bạc Xỉu"]),
        ("cà phê sữa", ["Cà phê sữa"]),
        ("tra dao", ["Trà Đào Cam Sả"]),  # thiếu chữ
        ("capuchino", ["Cappuccino"]),  # gõ sai chính tả
        ("bac xiu muoi", ["Bạc xỉu kem muối"]),  # không lẫn với "Bạc Xỉu"
        ("olong", ["Trà sữa olong kem nhãn"]),
        ("cf sữa", ["Cà phê sữa"]),  # viết tắt
        ("Cafe đen", ["Cà phê đen"]),
        ("ts hạt dẻ", ["Trà sữa hạt dẻ"]),
        ("capu", ["Cappuccino"]),
        ("black coffee", ["Cà phê đen"]),
    ],
)
def test_single_match(query, expected, products):
    assert names(query, products) == expected


@pytest.mark.parametrize(
    "query, expected",
    [
        ("matcha", ["Matcha Latte", "Trà sữa Matcha"]),
        ("cacao", ["Cacao dầm flan", "Cacao kem sữa"]),
        ("muoi", ["Bạc xỉu kem muối", "Cà phê muối"]),
    ],
)
def test_ambiguous(query, expected, products):
    assert names(query, products) == expected


@pytest.mark.parametrize("query", ["bánh mì", "trà sữa trân châu", "", "   "])
def test_not_found(query, products):
    assert match(query, products) == []


@pytest.mark.parametrize("query,first", [
    ("trà sữa olong nướng", "Trà sữa olong kem nhãn"), ("tra sua sen vang", "Trà sữa sen xanh dừa"), ("cà phê trứng muối", "Cà phê kem trứng"),
    ("matcha xoài", "Matcha Latte"), ("cacao nóng", "Cacao"), ("trà đào sữa", "Trà Đào Cam Sả")])
def test_nearest_dish(query, first, products):
    assert any(p["name"].startswith(first) for p in nearest(query, products)), [p["name"] for p in nearest(query, products)]


@pytest.mark.parametrize("query", ["sinh tố bơ", "nuoc chanh mat", "bánh mì", "americano", "thực đơn", "đồ ăn vặt", ""])
def test_nothing_near(query, products):
    assert nearest(query, products) == []


def test_nearest_skips_dishes_not_on_sale(products):
    off = [{**p, "is_available": False} if p["name"] == "Matcha Latte" else p for p in products]
    assert "Matcha Latte" not in [p["name"] for p in nearest("matcha xoài", off)]


@pytest.mark.parametrize("message, name", [
    ("bac xiu ba bau uong duoc khong", "Bạc Xỉu"), ("mình đau dạ dày, cà phê sữa có sao không", "Cà phê sữa"),
    ("trà sữa matcha có caffeine không", "Trà sữa Matcha"), ("cà phê có hại không", None), ("mình dị ứng sữa", None), ("", None)])
def test_named_finds_the_one_dish_in_a_long_message(products, message, name):
    assert named(message, products) == name
