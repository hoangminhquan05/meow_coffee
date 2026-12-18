"""Model chuyển nhân viên chỉ vì lịch sử vừa có lượt chuyển nhân viên (iPhone thật 15/12/2026) → gọi lại một lần, không kèm
lịch sử; lý do sức khỏe thì chỉ nhận lần gọi lại khi đó là gợi ý theo một vị khách muốn / món bán chạy (safety.own_wish)."""

from datetime import datetime, timedelta, timezone

import pytest

from app import answers, safety
from app.handoff_echo import copied, usable
from app.llm import Decision
from app.tools import parse_call
from test_main_tools import A, call, make, send  # noqa: F401 — make là fixture

NOW = datetime(2026, 12, 15, 22, 55, tzinfo=timezone.utc)
PRICE = call("tra_mon", ten="bạc xỉu", hoi="gia")


def turn(ly_do=None, *, name="chuyen_nhan_vien", minutes=1):
    args = {"ly_do": ly_do} if ly_do else {"ten": "trà vải", "hoi": "vi"}
    return {"user": "x", "assistant": "y", "created_at": (NOW - timedelta(minutes=minutes)).isoformat(),
            "tools": [{"name": name, "args": args}]}


# ---- điều kiện ----

def test_copied_after_non_health_handoff():
    assert copied(call("chuyen_nhan_vien", ly_do="khieu_nai"), [turn("don_hang")])
    assert copied(call("chuyen_nhan_vien", ly_do="ngoai_pham_vi"), [turn("khieu_nai"), turn(name="tra_mon")])


def test_copied_after_health_handoff_once_other_tool_came_between():
    # lưới chặn câu dị ứng → khách hỏi giá trà vải → "món chua chua ngọt ngọt" (đúng chuỗi trên iPhone)
    assert copied(call("chuyen_nhan_vien", ly_do="khieu_nai"), [turn("di_ung"), turn(name="tra_mon")])


@pytest.mark.parametrize("ly_do", ["di_ung", "caffeine", "suc_khoe"])
def test_copied_right_after_health_handoff_too(ly_do):
    # iPhone 18/12/2026: sau câu thai kỳ, "món nào bán chạy nhất" cũng bị chuyển nhân viên → hỏi lại, usable quyết định
    assert copied(call("chuyen_nhan_vien", ly_do="suc_khoe"), [turn(ly_do)])


@pytest.mark.parametrize("ly_do", ["di_ung", "caffeine", "suc_khoe"])
def test_copied_health_reason_is_asked_again_too(ly_do):
    assert copied(call("chuyen_nhan_vien", ly_do=ly_do), [turn("di_ung"), turn(name="tra_mon")])


# ---- dùng lần gọi lại không ----

@pytest.mark.parametrize("again", [PRICE, call("goi_y", loai="trà"), call("goi_y"), call("thong_tin_quan", chu_de="dia_chi")])
def test_non_health_handoff_takes_any_other_tool(again):
    assert usable(call("chuyen_nhan_vien", ly_do="khieu_nai"), again)


@pytest.mark.parametrize("loai", ["chua", "ngọt", "chua chua ngọt ngọt", "vị đắng", "món béo", "Chua"])
def test_health_handoff_takes_a_plain_taste_wish(loai):
    assert usable(call("chuyen_nhan_vien", ly_do="di_ung"), call("goi_y", loai=loai))
    assert usable(call("chuyen_nhan_vien", ly_do="suc_khoe"), call("goi_y", loai=loai, gia="dưới 30k", nong_da="da"))


@pytest.mark.parametrize("again", [call("goi_y", ban_chay=True), call("goi_y", ban_chay=True, nong_da="da"),
                                   call("goi_y", loai="ngọt", ban_chay=True)])
def test_health_handoff_takes_best_sellers(again):
    assert usable(call("chuyen_nhan_vien", ly_do="suc_khoe"), again)


@pytest.mark.parametrize("again", [
    call("goi_y"),  # "vậy uống gì được", "thế mình nên chọn gì"
    call("goi_y", ban_chay=True, khong_ca_phe=True), call("goi_y", ban_chay=True, loai="không sữa"),
    call("goi_y", ban_chay=True, loai="trà"),
    call("goi_y", loai="không có sữa"), call("goi_y", loai="không sữa"), call("goi_y", loai="không đường"),
    call("goi_y", loai="ít ngọt"), call("goi_y", loai="không đắng"), call("goi_y", loai="ngọt không sữa"),
    call("goi_y", loai="trà chua"), call("goi_y", loai="ngọt", khong_ca_phe=True), call("goi_y", loai="sữa chua"),
    PRICE, call("tra_mon", ten="trà sữa", hoi="thanh_phan"), Decision(reply="Dạ?"),
    call("chuyen_nhan_vien", ly_do="ngoai_pham_vi"),
])
def test_health_handoff_keeps_everything_else(again):
    assert not usable(call("chuyen_nhan_vien", ly_do="di_ung"), again)


def test_not_copied_without_handoff_in_history_or_other_tools():
    assert not copied(call("chuyen_nhan_vien", ly_do="khieu_nai"), [turn(name="tra_mon")])
    assert not copied(call("chuyen_nhan_vien", ly_do="khieu_nai"), [])
    assert not copied(PRICE, [turn("don_hang")])
    assert not copied(Decision(reply="Dạ?"), [turn("don_hang")])
    mixed = Decision(calls=(parse_call("tra_mon", {"ten": "bạc xỉu", "hoi": "gia"}),
                            parse_call("chuyen_nhan_vien", {"ly_do": "khieu_nai"})))
    assert not copied(mixed, [turn("don_hang")])


# ---- qua API ----

def test_asks_again_without_history_and_uses_the_lookup(make, caplog):
    client, llm = make(call("chuyen_nhan_vien", ly_do="don_hang"), call("chuyen_nhan_vien", ly_do="khieu_nai"), PRICE)
    with client:
        assert send(client, "đơn mình giao chưa")["status"] == "handoff"
        with caplog.at_level("INFO", logger="chatbot"):
            r = send(client, "bạc xỉu giá bao nhiêu")
        assert r["status"] == "reply" and "Bạc Xỉu" in r["text"]
        assert len(llm.calls) == 3 and llm.calls[1][0] != [] and llm.calls[2] == ([], "bạc xỉu giá bao nhiêu")
        assert "gọi lại model" in caplog.text and "bạc xỉu" not in caplog.text.lower()  # log không ghi câu khách
        saved = client.get("/assistant/history", headers=A).json()["items"][0]
        assert saved["status"] == "reply"


def test_guarded_health_question_then_follow_up_still_hands_off(make):
    assert safety.check("mình dị ứng sữa")
    client, llm = make(call("chuyen_nhan_vien", ly_do="di_ung"), call("goi_y"))
    with client:
        assert send(client, "mình dị ứng sữa")["status"] == "handoff"  # lưới chặn, không gọi model
        r = send(client, "thế mình nên chọn gì")
        assert r["status"] == "handoff" and r["text"] == answers.HANDOFF and "tabs" not in r
        assert len(llm.calls) == 2 and llm.calls[1] == ([], "thế mình nên chọn gì")


def test_guarded_health_question_then_copied_handoff_for_best_sellers_gets_suggestions(make):
    client, llm = make(call("chuyen_nhan_vien", ly_do="suc_khoe"), call("goi_y", ban_chay=True))
    with client:
        assert send(client, "người đang trong thai kỳ nên uống gì")["status"] == "handoff"
        r = send(client, "món nào bán chạy nhất ?", location_skipped=True)
        assert r["status"] == "recommend" and len(llm.calls) == 2


def test_after_allergy_and_another_question_taste_wish_gets_suggestions(make):
    # đúng chuỗi trên iPhone: lưới chặn câu dị ứng → hỏi giá → model chép chuyen_nhan_vien{di_ung} cho câu xin món chua
    client, llm = make(PRICE, call("chuyen_nhan_vien", ly_do="di_ung"), call("goi_y", loai="chua"))
    with client:
        assert send(client, "mình dị ứng sữa")["status"] == "handoff"
        assert send(client, "bạc xỉu giá bao nhiêu")["status"] == "reply"
        r = send(client, "tôi muốn uống món chua chua ngọt ngọt", location_skipped=True)
        assert r["status"] == "recommend" and len(llm.calls) == 3
        assert llm.calls[2] == ([], "tôi muốn uống món chua chua ngọt ngọt")


def test_after_allergy_and_another_question_vague_ask_still_hands_off(make):
    client, llm = make(PRICE, call("chuyen_nhan_vien", ly_do="di_ung"), call("goi_y", loai="không có sữa"))
    with client:
        send(client, "mình dị ứng sữa")
        send(client, "bạc xỉu giá bao nhiêu")
        r = send(client, "món nào không có sữa", location_skipped=True)
        assert r["status"] == "handoff" and r["text"] == answers.HANDOFF and len(llm.calls) == 3


@pytest.mark.parametrize("again", [call("chuyen_nhan_vien", ly_do="ngoai_pham_vi"), Decision(reply="Dạ, bạn hỏi gì ạ?"),
                                   TimeoutError()])
def test_second_call_without_a_lookup_keeps_the_handoff(make, again):
    client, llm = make(call("chuyen_nhan_vien", ly_do="don_hang"), call("chuyen_nhan_vien", ly_do="khieu_nai"), again)
    with client:
        send(client, "đơn mình giao chưa")
        r = send(client, "cho gặp quản lý")
        assert r["status"] == "handoff" and r["text"] == answers.HANDOFF and len(llm.calls) == 3


def test_no_second_call_without_handoff_in_history(make):
    client, llm = make(call("chuyen_nhan_vien", ly_do="khieu_nai"))
    with client:
        assert send(client, "cho gặp quản lý")["status"] == "handoff" and len(llm.calls) == 1
