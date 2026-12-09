"""Khớp tên món trên menu thật (25 món chụp ngày 08/12/2026)."""

import pytest

from app.catalog import match, normalize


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
