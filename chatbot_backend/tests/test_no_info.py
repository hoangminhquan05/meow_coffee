"""Câu hỏi về quán chưa có dữ liệu (app/no_info.py): nói chưa có thông tin, đưa số điện thoại, không đoán."""

import re

import pytest
from conftest import SHOP
from test_main_tools import call, make, send  # noqa: F401

from app import no_info
from app.llm import Decision

PHONE = f"Bạn gọi quán theo số {SHOP['phone']} để hỏi giúp mình nhé."


@pytest.mark.parametrize("message,topic", [
    ("quán có wifi ko, pass gì z", "wifi"), ("mat khau wifi la gi", "wifi"), ("có chỗ đậu xe ô tô không ạ", "chỗ đậu xe"), ("co cho gui xe khong", "chỗ đậu xe"),
    ("đặt bàn 4 người tối nay được không", "đặt bàn"), ("dat ban truoc duoc khong", "đặt bàn"), ("quán có giữ chỗ trước không", "đặt bàn"),
    ("quan co cho mang cho meo vao ko", "thú cưng"), ("quán có thú cưng để chơi không", "thú cưng"), ("dẫn chó theo được không", "thú cưng"),
    ("quán có bán bánh ngọt ko", "bánh"), ("co banh mi khong", "bánh"), ("có bán đồ ăn sáng không", "đồ ăn"),
    ("quán rộng ko, ngồi học nhóm 6 người được ko", "chỗ ngồi"), ("quán có mấy chi nhánh", "chi nhánh"), ("hôm nay có khuyến mãi gì ko shop", "khuyến mãi"),
    ("quán còn tuyển phục vụ part time ko ạ", "tuyển dụng"), ("trả tiền mặt được không", "hình thức thanh toán")])
def test_shop_question_without_data(make, message, topic):  # noqa: F811
    client, llm = make()
    with client:
        r = send(client, message)
    assert r["text"] == f"Dạ, mình chưa có thông tin về {topic} ạ. {PHONE}"
    assert r["status"] == "handoff" and llm.calls == []  # app hiện thêm nút "Chat với nhân viên"; không gọi model nên không đoán


@pytest.mark.parametrize("message", [
    "gợi ý món đá dưới 30k", "Quên nói, máy lạnh shop mình lạnh teo nên uống nóng nha", "ngồi học nhóm uống gì cho tỉnh", "cacao dầm flan có bánh không",
    "đặt cho em 2 ly trà đào", "dat cho em 2 ly tra dao", "giu cho em 1 ly", "gia hoi dat ban oi", "con ban khong", "co the goi y mon khong", "giao cho chi nhanh nha",
    "quán ở đâu", "mấy giờ mở cửa", "chuyển khoản rồi mà chưa thấy đơn", "ship 3km bao nhiêu", "mang cho em ly nuoc", "trà đào giá sao"])
def test_other_sentences_are_left_alone(message):
    assert no_info.topics(message) == []


def test_two_topics_and_no_phone():
    assert no_info.text(no_info.topics("quan co wifi va cho dau xe khong"), {}).startswith("Dạ, mình chưa có thông tin về wifi và chỗ đậu xe ạ. Câu này nhân viên")


def test_other_part_of_the_question_is_still_answered(make):  # noqa: F811
    client, _ = make(call("tra_mon", ten="bạc xỉu", hoi="gia"), call("goi_y", ban_chay=True))
    with client:
        r = send(client, "bạc xỉu nhiêu tiền, quán có wifi không")
        assert r["status"] == "reply" and "chưa có thông tin về wifi" in r["text"] and "Bạc Xỉu có giá" in r["text"]
        r = send(client, "có món nào bán chạy, có chỗ đậu xe không")
        assert r["status"] == "recommend" and "chưa có thông tin về chỗ đậu xe" in r["text"]


@pytest.mark.parametrize("wrong", [call("thong_tin_quan", chu_de="dia_chi"), call("phi_giao_hang"), call("goi_y", loai="bánh ngọt"), call("tra_mon", ten="bánh su kem")])
def test_unrelated_tool_picked_by_the_model_is_dropped(make, wrong):  # noqa: F811
    client, _ = make(wrong)
    with client:
        r = send(client, "bánh su kem size s bao nhiêu")
    assert r["text"] == f"Dạ, mình chưa có thông tin về bánh ạ. {PHONE}"


# ---- Model chọn "giờ mở cửa" vì thấy chữ chỉ giờ (27/12/2026) ----

NOT_HOURS = ["khoảng 5h chiều ship tới kịp không shop", "10h sang mai giao dc k", "đặt lúc này thì chừng nào có nước", "7h tối nay tụi em qua 12 người ổn không",
             "đặt trước nửa tiếng qua lấy được không", "có phải trả trước tiền cọc không ạ", "mai 9h minh ghe lay 5 ly", "đóng gói mang đi mất mấy phút",
             "chủ nhật quán có bàn cho 10 người không", "đơn em đặt lúc 3h mà giờ chưa thấy đâu", "sáng mai 7h làm sẵn giùm 3 ly được không"]
HOURS = ["quán mở tới mấy giờ", "sang may h mo", "tối nay mấy h đóng z", "chủ nhật có mở hong", "5h sáng có bán chưa", "9h toi con ban ko", "giờ này còn mở không",
         "mùng 2 tết quán có nghỉ không", "bây giờ còn nhận đơn không", "9h30 con dat duoc ko", "may gio thi ngung nhan don", "khung giờ bán của quán",
         "quán mở mấy giờ, 2h chiều giao kịp không"]


@pytest.mark.parametrize("message", NOT_HOURS)
def test_not_about_hours_goes_to_staff(make, message):
    client, _ = make(call("thong_tin_quan", chu_de="gio_mo_cua"))
    with client:
        r = send(client, message)
        assert not re.search(r"mở|\d\d:\d\d", r["text"]), r["text"]
        assert r["status"] in ("handoff", "reply")


@pytest.mark.parametrize("message", HOURS)
def test_real_hours_question_keeps_hours(message):
    d = call("thong_tin_quan", chu_de="gio_mo_cua")
    assert no_info.hours_if_asked(d, message, []) is d


def test_hours_follow_up_and_other_calls_are_kept():
    d = call("thong_tin_quan", chu_de="gio_mo_cua")
    told = [{"tools": [{"name": "thong_tin_quan", "args": {"chu_de": "gio_mo_cua"}}]}]
    assert no_info.hours_if_asked(d, "còn chủ nhật thì sao", told) is d
    assert no_info.hours_if_asked(d, "còn chủ nhật thì sao", []) is not d
    both = Decision(calls=(*call("tra_mon", ten="trà vải", hoi="gia").calls, *d.calls))
    assert [c.name for c in no_info.hours_if_asked(both, "trà vải nhiêu, 3h giao kịp không", []).calls] == ["tra_mon", "chuyen_nhan_vien"]
    address = call("thong_tin_quan", chu_de="dia_chi")
    assert no_info.hours_if_asked(address, "3h qua lấy được không", []) is address
