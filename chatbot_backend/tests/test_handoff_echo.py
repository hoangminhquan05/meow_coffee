"""Model chuyển nhân viên chỉ vì lịch sử vừa có lượt chuyển nhân viên (iPhone thật 15/12/2026) → gọi lại một lần, không kèm
lịch sử. Lượt chuyển vì sức khỏe không tới đây: safety.for_model đã bỏ khỏi lịch sử (28/12/2026)."""

from datetime import datetime, timedelta, timezone

import pytest

from app import answers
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


@pytest.mark.parametrize("ly_do", ["di_ung", "caffeine", "suc_khoe"])
def test_health_reason_is_about_this_message_not_copied(ly_do):
    assert not copied(call("chuyen_nhan_vien", ly_do=ly_do), [turn("don_hang")])


# ---- dùng lần gọi lại không ----

@pytest.mark.parametrize("again", [PRICE, call("goi_y", loai="trà"), call("goi_y"), call("thong_tin_quan", chu_de="dia_chi")])
def test_takes_any_other_tool(again):
    assert usable(again)


@pytest.mark.parametrize("again", [Decision(reply="Dạ?"), call("chuyen_nhan_vien", ly_do="ngoai_pham_vi")])
def test_keeps_the_handoff_otherwise(again):
    assert not usable(again)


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
