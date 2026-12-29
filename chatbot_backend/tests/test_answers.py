"""Câu trả lời dựng từ dữ liệu (không phụ thuộc model): truyền Intent trực tiếp."""

import pytest

from app.answers import answer, money
from app.schemas import Intent, checked


def ask(menu, **kw):
    return answer(checked(Intent(**kw)), menu)


def test_money():
    assert money(22000) == "22.000đ"
    assert money(5000) == "5.000đ"


def test_price_with_size(menu):
    assert ask(menu, action="search_menu", query="Cà phê sữa", field="price", size="M") == (
        "reply", "Dạ, Cà phê sữa size M giá 22.000đ ạ.")


def test_price_all_sizes_in_order(menu):
    status, text = ask(menu, action="search_menu", query="bac xiu", field="price")
    assert status == "reply"
    assert text == "Dạ, Bạc Xỉu có giá: S 25.000đ, M 30.000đ, L 35.000đ ạ."


def test_missing_size(menu):
    _, text = ask(menu, action="search_menu", query="trà gừng mật ong", field="price", size="L")
    assert text == "Dạ, Trà gừng mật ong không có size L, quán có các size: S 15.000đ, M 20.000đ ạ."


def test_single_price_default(menu, products):
    products[0]["price"] = {"default": 15000}
    menu.set_products(products)
    _, text = ask(menu, action="search_menu", query=products[0]["name"], field="price", size="M")
    assert text.endswith("giá 15.000đ ạ.")


def test_unavailable(menu):
    for field in ("price", "availability", "sizes"):
        assert ask(menu, action="search_menu", query="trà vải", field=field) == (
            "reply", "Dạ, Trà vải hiện đang tạm hết ạ.")


def test_available(menu):
    assert ask(menu, action="search_menu", query="cà phê đen", field="availability")[1] == (
        "Dạ, Cà phê đen vẫn đang bán ạ.")


def test_ingredients(menu):
    _, text = ask(menu, action="search_menu", query="cappuccino", field="ingredients")
    assert text.startswith("Dạ, Cappuccino gồm: ") and "Bột cacao" in text


def test_ingredients_empty_handoff(menu):
    status, text = ask(menu, action="search_menu", query="trà lựu đỏ", field="ingredients")
    assert status == "handoff"
    assert "chưa cập nhật thành phần của Trà lựu đỏ" in text


@pytest.mark.parametrize(
    "query, expected",
    [("trà gừng mật ong", "chỉ có nóng"), ("trà mãng cầu", "chỉ có đá"),
     ("cà phê đen", "có cả nóng và đá")],
)
def test_temperature(menu, query, expected):
    assert expected in ask(menu, action="search_menu", query=query, field="temperature")[1]


def test_sizes(menu):
    assert ask(menu, action="search_menu", query="olong", field="sizes")[1] == (
        "Dạ, Trà sữa olong kem nhãn có các size: M 30.000đ, L 35.000đ ạ.")


def test_ambiguous_clarify(menu):
    status, text = ask(menu, action="search_menu", query="matcha", field="price")
    assert status == "clarify"
    assert "Matcha Latte" in text and "Trà sữa Matcha" in text


def test_long_list_is_capped(menu):
    status, text = ask(menu, action="search_menu", query="trà", field="price")
    assert status == "clarify" and "món khác" in text


def test_not_found(menu):
    assert ask(menu, action="search_menu", query="bánh mì", field="price") == (
        "reply", 'Dạ, quán không có món "bánh mì". Bạn xem lại tên món giúp mình nhé.')


def test_faq(menu):
    assert "12 Đường Test" in ask(menu, action="faq", faq_topic="address")[1]
    assert "0900000000" in ask(menu, action="faq", faq_topic="phone")[1]
    assert "từ 07:00 đến 21:00" in ask(menu, action="faq", faq_topic="online_order_hours")[1]


def test_faq_online_paused_and_missing(menu):
    menu.set_shop({"open_time": "07:00", "close_time": "21:00", "online_paused": True})
    assert "tạm ngưng" in ask(menu, action="faq", faq_topic="online_order_hours")[1]
    assert ask(menu, action="faq", faq_topic="address")[0] == "handoff"


def test_handoff(menu):
    assert ask(menu, action="handoff")[0] == "handoff"


@pytest.mark.parametrize(
    "intent",
    [Intent(action="search_menu", field="price"),  # thiếu query
     Intent(action="search_menu", query="bac xiu"),  # thiếu field
     Intent(action="faq")],  # thiếu faq_topic
)
def test_incomplete_intent_becomes_clarify(menu, intent):
    assert answer(checked(intent), menu)[0] == "clarify"


def test_greet(menu):
    from app.answers import GREET

    assert ask(menu, action="greet") == ("reply", GREET)


@pytest.mark.parametrize(
    "query, temp, field, expected",
    [
        ("trà atiso", "hot", "price", "Dạ, Trà Atiso (nóng) có giá:"),  # món có cả hai
        ("trà mãng cầu", "hot", "price",
         "Dạ, Trà mãng cầu chỉ có đá (lạnh), không có nóng ạ. Trà mãng cầu có giá:"),
        ("trà gừng mật ong", "cold", "availability",
         "Dạ, Trà gừng mật ong chỉ có nóng, không có đá ạ. Trà gừng mật ong vẫn đang bán ạ."),
        ("trà mãng cầu", "cold", "sizes", "Dạ, Trà mãng cầu (đá) có các size: S 17.000đ, M 22.000đ, L 27.000đ ạ."),
        ("trà vải", "hot", "price", "Dạ, Trà vải hiện đang tạm hết ạ."),  # tạm hết báo trước
    ],
)
def test_temp_with_price_sizes_availability(menu, query, temp, field, expected):
    status, text = ask(menu, action="search_menu", query=query, field=field, temp=temp)
    assert status == "reply" and text.startswith(expected), text


def test_temp_unknown_temperature(menu, products):
    for p in products:
        if p["name"] == "Cà phê đen":
            p.pop("temperature")
    menu.set_products(products)
    _, text = ask(menu, action="search_menu", query="cà phê đen", field="price", temp="hot")
    assert "chưa ghi rõ Cà phê đen có nóng" in text


def test_checked_drops_useless_temp():
    assert checked(Intent(action="search_menu", query="x", field="temperature", temp="hot")).temp is None
    assert checked(Intent(action="handoff", temp="cold")).temp is None
    assert checked(Intent(action="search_menu", query="x", field="price", temp="cold")).temp == "cold"
