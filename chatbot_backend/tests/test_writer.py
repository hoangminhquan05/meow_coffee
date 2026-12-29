"""Lần gọi 2 (app/writer.py): dữ kiện gửi model + bộ kiểm tra câu model viết."""

import pytest

from app import writer

REC = writer.recommend_facts("món đá dưới 30.000đ", [
    {"name": "Trà mãng cầu", "size": "S", "price": 17000, "reason": "trời đang 33°C, món đá cho mát"},
    {"name": "Trà ổi hồng", "size": "S", "price": 20000, "reason": "bạn từng gọi món này"},
    {"name": "Lục trà dưa lưới", "size": "S", "price": 20000, "reason": ""},
])


def test_recommend_facts_shape():
    assert REC["dieu_kien"] == "món đá dưới 30.000đ"
    assert REC["mon"][0] == {"ten": "Trà mãng cầu", "size": "S", "gia": "17.000đ",
                             "ly_do": "trời đang 33°C, món đá cho mát"}
    assert "ly_do" not in REC["mon"][2]


@pytest.mark.parametrize("text", [
    "Dạ, món đá dưới 30.000đ cho bạn đây ạ! Trời đang 33°C, bạn thử Trà mãng cầu cho mát nhé.",
    "Dạ, mình gợi ý Trà ổi hồng vì bạn từng gọi món này, còn Lục trà dưa lưới chỉ 20.000đ thôi ạ.",
    "Dạ, mấy món trà đá này đều dưới 30k, bạn xem 3 món bên dưới nhé.",
])
def test_check_accepts_facts_only(text):
    assert writer.check(text, REC)


@pytest.mark.parametrize("text", [
    "Dạ, Trà mãng cầu chỉ 15.000đ thôi ạ.",  # giá sai
    "Dạ, bạn thử Trà mãng cầu 25k nhé.",
    "Dạ, trời 35°C nên uống Trà ổi hồng nhé.",  # nhiệt độ không có trong dữ kiện
    "Dạ, ngoài ra quán còn trà ô long nóng rất ngon ạ.",  # bịa món
    "Dạ, bạn thử thêm cà phê sữa nhé.",
    "Dạ, Trà mãng cầu ít caffeine, tốt cho sức khỏe ạ.",
    "Dạ, có các món:\n- Trà mãng cầu\n- Trà ổi hồng",  # gạch đầu dòng
    "", None, "Dạ, " + "rất ngon " * 60,
    "Dạ, Lục trà dưa lưới đang bán chạy nhất ạ.",  # bán chạy: dữ kiện không nói
])
def test_check_rejects(text):
    assert not writer.check(text, REC)


def test_context_words_need_facts():
    hot = writer.recommend_facts("món đá", [{"name": "Trà ổi hồng", "size": "S", "price": 20000,
                                              "reason": "trời đang 33°C, món đá cho mát"}])
    plain = writer.recommend_facts("món đá", [{"name": "Trà ổi hồng", "size": "S", "price": 20000}])
    text = "Dạ, trời đang nóng, bạn thử Trà ổi hồng cho mát nhé."
    assert writer.check(text, hot) and not writer.check(text, plain)
    assert not writer.check("Dạ, Trà ổi hồng hợp tiết trời hiện tại ạ.", plain)
    popular = writer.recommend_facts("món bán chạy", [{"name": "Trà ổi hồng", "size": "S", "price": 20000}])
    assert writer.check("Dạ, món bán chạy là Trà ổi hồng ạ.", popular)
    assert not writer.check("Dạ, Trà ổi hồng đang bán chạy ạ.", plain)


def test_product_and_not_found_facts(products):
    flan = next(p for p in products if p["name"] == "Cacao dầm flan")
    f = writer.product_facts(flan)
    assert f["ten"] == "Cacao dầm flan" and f["con_ban"] is True and f["nong_da"] == "chỉ có đá"
    assert f["gia"]["S"] == "22.000đ" and any("flan" in i.lower() for i in f["thanh_phan"])
    ok = f"Dạ, Cacao dầm flan size S {f['gia']['S']}, chỉ có đá, gồm {', '.join(f['thanh_phan'])} ạ."
    assert writer.check(ok, f)
    assert not writer.check("Dạ, Cacao dầm flan có thêm trân châu ạ.", f)  # thành phần không có
    nf = writer.not_found_facts("sinh tố bơ", products)
    assert nf["khong_co_mon"] == "sinh tố bơ" and set(nf["quan_co_cac_nhom"]) == {"Cà phê", "Trà", "Trà trái cây", "Trà sữa"}
    assert writer.check("Dạ, quán chưa có sinh tố bơ ạ, quán có cà phê, trà và trà sữa, bạn xem thử nhé.", nf)
    assert not writer.check("Dạ, quán chưa có sinh tố bơ nhưng có nước ép cam ạ.", nf)


def test_user_message_is_compact_json():
    msg = writer.user_message("món đá dưới 30k", {"dieu_kien": "món đá"})
    assert msg == 'Khách hỏi: món đá dưới 30k\nDữ liệu: {"dieu_kien": "món đá"}'
