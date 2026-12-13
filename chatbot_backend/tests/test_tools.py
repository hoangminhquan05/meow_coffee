"""Công cụ của cách D (app/tools.py): kiểm tra tham số model gửi + câu mẫu, trên menu chụp."""

import pytest

from app import answers
from app.recommend import Ask
from app.tools import (ARGS, BAD_CALL, DELIVERY_TOOLS, TOOLS, BadCall, ChuyenNhanVien, GoiY, TraMon, join,
                       parse_call, run_simple, safe_reply)


def test_tool_definitions_match_argument_models():
    assert [t["function"]["name"] for t in DELIVERY_TOOLS] == list(ARGS)
    for t in DELIVERY_TOOLS:
        props = t["function"]["parameters"]["properties"]
        assert set(props) == set(ARGS[t["function"]["name"]].model_fields)


def test_parse_call_ok_and_tidy():
    c = parse_call("tra_mon", {"ten": " bạc xỉu ", "hoi": "GIA", "size": "l", "nong_da": ""})
    assert c.args == TraMon(ten="bạc xỉu", hoi="gia", size="L")
    g = parse_call("goi_y", '{"gia": "trên 30k", "khong_ca_phe": "true", "loai": "null"}')
    assert g.args == GoiY(gia="trên 30k", khong_ca_phe=True)
    assert parse_call("chuyen_nhan_vien", {}).args == ChuyenNhanVien(ly_do="ngoai_pham_vi")
    assert parse_call("goi_y", {"ban_chay": True, "la_gi": 1}).args == GoiY(ban_chay=True)  # thừa → bỏ


@pytest.mark.parametrize("name, args", [
    ("dat_hang", {}),  # không có công cụ
    ("tra_mon", {"hoi": "gia"}),  # thiếu tên món
    ("tra_mon", {"ten": "bạc xỉu", "hoi": "calo"}),
    ("goi_y", {"nong_da": "am"}),
    ("goi_y", {"gia": "x" * 41}),
    ("thong_tin_quan", {}),
    ("goi_y", "không phải json"),
    ("goi_y", ["mảng"]),
])
def test_parse_call_rejects(name, args):
    with pytest.raises(BadCall):
        parse_call(name, args)


def test_goi_y_to_ask():
    a = GoiY(gia="dưới 30k", nong_da="da", khong_ca_phe=True, loai="trà", size="M",
             so_voi_truoc="dat_hon", ban_chay=True).ask()
    assert a == Ask(gia="dưới 30k", temp="cold", no_coffee=True, like="trà", size="M",
                    compare="pricier", popular=True)
    assert GoiY(so_voi_truoc="re_hon").ask().compare == "cheaper"
    assert GoiY().ask() == Ask()


def run(menu, name, **args):
    return run_simple(parse_call(name, args), menu)


def test_tra_mon_one_fact(menu):
    price = menu.products()[[p["name"] for p in menu.products()].index("Bạc Xỉu")]["price"]
    listed = ", ".join(f"{s} {answers.money(price[s])}" for s in ("S", "M", "L") if s in price)
    assert run(menu, "tra_mon", ten="bac xiu", hoi="gia") == ("reply", f"Dạ, Bạc Xỉu có giá: {listed} ạ.")
    status, text = run(menu, "tra_mon", ten="bạc xỉu", hoi="gia", size="M")
    assert status == "reply" and text.startswith("Dạ, Bạc Xỉu size M giá ")
    assert run(menu, "tra_mon", ten="trà vải", hoi="con_ban") == ("reply", "Dạ, Trà vải hiện đang tạm hết ạ.")
    assert run(menu, "tra_mon", ten="trà gừng", hoi="nong_da")[1] == "Dạ, Trà gừng mật ong chỉ có nóng ạ."


def test_tra_mon_all_facts_one_answer(menu):
    status, text = run(menu, "tra_mon", ten="trà gừng mật ong", hoi="tat_ca")
    assert status == "reply" and text.startswith("Dạ, Trà gừng mật ong có giá")
    assert text.count("Dạ, ") == 1 and "chỉ có nóng" in text and " gồm: " in text


def test_tra_mon_not_found_or_ambiguous_asks_once(menu):
    status, text = run(menu, "tra_mon", ten="sinh tố bơ", hoi="tat_ca")
    assert status == "reply" and text.count("không có món") == 1
    status, text = run(menu, "tra_mon", ten="trà sữa", hoi="tat_ca")
    assert status == "clarify" and text.startswith("Bạn muốn hỏi món nào")


def test_shop_info_and_handoff(menu):
    assert run(menu, "thong_tin_quan", chu_de="dia_chi") == ("reply", "Dạ, quán ở 12 Đường Test, Quận 1 ạ.")
    assert run(menu, "thong_tin_quan", chu_de="gio_mo_cua")[1].startswith("Dạ, quán mở cửa và nhận đơn online từ 07:00")
    assert run(menu, "chuyen_nhan_vien", ly_do="caffeine") == ("handoff", answers.HANDOFF)


def test_dish_name_with_underscores(menu):
    assert parse_call("tra_mon", {"ten": "ca_phe_den", "hoi": "gia"}).args.ten == "ca phe den"
    assert run(menu, "tra_mon", ten="tra_gung", hoi="nong_da")[1] == "Dạ, Trà gừng mật ong chỉ có nóng ạ."


def test_goi_y_is_not_a_template_tool(menu):
    with pytest.raises(BadCall):
        run(menu, "goi_y", gia="dưới 30k")


@pytest.mark.parametrize("text, ok", [
    ("Dạ, chào bạn! Bạn muốn hỏi món nào ạ?", True),
    ("Dạ, cảm ơn bạn, hẹn gặp lại ạ!", True),
    ("Bạc Xỉu giá 25.000đ ạ", False),  # tự nêu giá khi chưa tra
    ("", False), (None, False), ("x" * 301, False),
    ('<tool_call>{"name": "tra_mon"}</tool_call>', False),
    # bịa món dù không có số (model gốc, 11/12/2026) / bịa giờ mở cửa
    ("Dạ, nếu bạn muốn món nóng, chúng tôi có trà gừng, trà ô long nóng, hoặc trà sữa nóng.", False),
    ("Dạ, quán mở cửa từ sáng tới tối ạ.", False),
    ("Dạ, bạn muốn đặt bạc xỉu thì mình cần tra thông tin món này.", False),
    ("Rất vui được giúp bạn! 😊", True),
    ("Dạ, bạn muốn hỏi món nào ạ?", True),
])
def test_safe_reply(text, ok):
    status, out = safe_reply(text)
    assert (status, out) == (("reply", text.strip()) if ok else ("clarify", answers.CLARIFY))


def test_join_keeps_one_greeting():
    assert join(["Dạ, A ạ.", "Dạ, b ạ."]) == "Dạ, A ạ. B ạ."
    assert "ví dụ" in BAD_CALL
