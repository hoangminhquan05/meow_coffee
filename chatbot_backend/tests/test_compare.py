"""Model chép "rẻ hơn" của lượt trước cho câu hỏi mới (app thật 12/12/2026) → gọi lại một lần, không kèm lịch sử."""

import json
import unicodedata

import pytest

from app.compare import copied, has_compare_word
from app.debug_log import DebugLog
from app.llm import Decision
from app.recommend import Ask, constraints_from
from app.tools import BadCall
from test_main_tools import call, make, send  # noqa: F401 — make là fixture

COPIED = ("goi_y", {"so_voi_truoc": "re_hon", "ban_chay": True})
FIRST = call("goi_y", gia="trên 25k", nong_da="nong")


@pytest.mark.parametrize("text", [
    "rẻ hơn", "re hon", "rẻ hơnnn", "RẺ HƠN NỮA", "đắt hơn", "dat hon", "mắc hơn chút", "mac hon", "món cao cấp hơn",
    "giá thấp thôi", "mềm hơn", "bớt đi 5k", "đỡ tốn hơn", "nữa đi", "re nua", "ít tiền thôi", "it tien", "do ton tien",
    "giảm xuống chút", "lên chút nữa", unicodedata.normalize("NFD", "rẻ hơn"),
])
def test_compare_words(text):
    assert has_compare_word(text)


@pytest.mark.parametrize("text", [
    "gợi ý món mát dưới 30k", "goi y mon mat duoi 30k", "cho mình món trà đá size M", "món đó còn không", "mon do con khong",
    "mình muốn đặt nước", "trà sữa đậu đỏ", "bột matcha", "nửa đường", "cho mình ca cao đá", "cà cao nóng", "cacao",
    "sữa hạt mắc ca", "trên 30k", "từ 30k trở lên", "món nóng không cà phê", "uống gì cho ấm",
    "ca phe nao vua dang vua beo", "mon cacao nao khong kem banh flan", "chừng ba chục đổ xuống", "30k tro xuong",
])
def test_not_compare_words(text):
    assert not has_compare_word(text)


def test_train_and_val_comparisons_all_have_a_word():
    from pathlib import Path
    seen = 0
    for name in ("train", "val"):
        path = Path(__file__).resolve().parents[1] / "dataset" / "v5" / f"{name}.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines():
            messages = json.loads(line)["messages"]
            for c in messages[-1].get("tool_calls") or []:
                if c["function"]["arguments"].get("so_voi_truoc"):
                    seen += 1
                    assert has_compare_word(messages[-2]["content"]), messages[-2]["content"]
    assert seen == 164


def test_copied_only_when_model_compares():
    assert copied(call(COPIED[0], **COPIED[1]), "gợi ý món mát dưới 30k")
    assert not copied(call(COPIED[0], **COPIED[1]), "rẻ hơn")
    assert not copied(call("goi_y", gia="dưới 30k"), "gợi ý món mát dưới 30k")
    assert not copied(Decision(reply="chào"), "chào")


# ---- qua API ----

def test_asks_again_once_without_history_and_keeps_conditions(make, caplog, tmp_path):
    log = tmp_path / "log.jsonl"
    client, llm = make(FIRST, call(COPIED[0], **COPIED[1]), call("goi_y", gia="dưới 30k", nong_da="da", size="M"),
                       debug_log=DebugLog(log))
    send(client, "gợi ý món nóng trên 25k", location_skipped=True)
    with caplog.at_level("INFO", logger="chatbot"):
        r = send(client, "gợi ý món mát size M dưới 30k", location_skipped=True)
    assert r["status"] == "recommend"
    items = r["tabs"]["personal"]
    assert items and all(i["price"] < 30000 and i["size"] == "M" for i in items)
    assert len(llm.calls) == 3
    assert llm.calls[1][0] != [] and llm.calls[2] == ([], "gợi ý món mát size M dưới 30k")
    assert "gọi lại model" in caplog.text and "món mát" not in caplog.text  # log không ghi câu khách
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [x["goi_lai"] for x in rows] == [False, True]


def test_still_comparing_after_second_call_drops_it(make):
    client, llm = make(FIRST, call(COPIED[0], **COPIED[1]), call("goi_y", gia="dưới 30k", so_voi_truoc="re_hon"))
    send(client, "gợi ý món nóng trên 25k", location_skipped=True)
    r = send(client, "gợi ý món dưới 30k", location_skipped=True)
    assert r["status"] == "recommend" and len(llm.calls) == 3  # đúng một lần gọi lại
    assert all(i["price"] < 30000 for i in r["tabs"]["personal"])


@pytest.mark.parametrize("error", [TimeoutError(), BadCall("hỏng")])
def test_second_call_failing_uses_first_without_comparison(make, error):
    client, llm = make(FIRST, call("goi_y", nong_da="da", so_voi_truoc="re_hon"), error)
    send(client, "gợi ý món nóng trên 25k", location_skipped=True)
    r = send(client, "gợi ý món mát", location_skipped=True)
    assert r["status"] == "recommend" and r["tabs"]["personal"] and len(llm.calls) == 3


def test_second_call_may_choose_another_tool(make):
    client, _ = make(FIRST, call(COPIED[0], **COPIED[1]), call("tra_mon", ten="Bạc Xỉu", hoi="gia"))
    send(client, "gợi ý món nóng trên 25k", location_skipped=True)
    assert "Bạc Xỉu" in send(client, "bạc xỉu bao nhiêu")["text"]


def test_real_comparison_is_not_asked_again(make):
    client, llm = make(FIRST, call("goi_y", so_voi_truoc="re_hon"))
    send(client, "gợi ý món nóng trên 25k", location_skipped=True)
    r = send(client, "rẻ hơn", location_skipped=True)
    assert r["status"] == "recommend" and len(llm.calls) == 2


def test_recheck_can_be_switched_off(make):
    client, llm = make(FIRST, call(COPIED[0], **COPIED[1]), recheck=False)
    send(client, "gợi ý món nóng trên 25k", location_skipped=True)
    send(client, "gợi ý món mát", location_skipped=True)
    assert len(llm.calls) == 2


def test_price_copied_from_previous_turn_is_ignored(make):
    """"rẻ hơn" mà model chép thêm "dưới 30k" của lượt trước: món mới vẫn phải rẻ hơn món vừa gợi ý."""
    client, _ = make(call("goi_y", gia="dưới 30k", nong_da="nong"), call("goi_y", gia="dưới 30k", so_voi_truoc="re_hon"))
    first = send(client, "món nóng dưới 30k", location_skipped=True)
    low = min(i["price"] for i in first["tabs"]["personal"])
    again = send(client, "rẻ hơn", location_skipped=True)
    cards = [i for t in (again.get("tabs") or {}).values() for i in t]
    assert all(i["price"] < low for i in cards) and (cards or "rẻ nhất" in again["text"])


# ---- constraints_from: vừa so sánh vừa nói giá ----

BEFORE = {"temp": "hot", "min_price": 25000, "max_price": 35000, "shown": ["x"], "tab": "personal"}


def limits(compare, gia, previous=BEFORE):
    c, ask = constraints_from(Ask(gia=gia, compare=compare), previous)
    assert ask is None
    return (c.min_budget, c.min_op, c.budget, c.budget_op)


@pytest.mark.parametrize("compare, gia, expected", [
    ("cheaper", None, (None, None, 25000, "lt")),
    ("cheaper", "dưới 30k", (None, None, 30000, "lt")),  # dùng mức giá khách nói
    ("cheaper", "tối đa 20k", (None, None, 20000, "lte")),
    ("cheaper", "trên 20k", (20000, "gt", 25000, "lt")),  # bù cận còn thiếu bằng món trước
    ("cheaper", "trên 40k", (40000, "gt", None, None)),  # trái nhau → theo giá khách nói
    ("cheaper", "5k", (None, None, 25000, "lt")),  # "rẻ hơn 5k": chênh lệch, không phải "dưới 5k"
    ("cheaper", "khoảng 5k", (None, None, 25000, "lt")),
    ("cheaper", "rẻ hơn 10k", (None, None, 25000, "lt")),
    ("cheaper", "rẻ hơn 20k", (None, None, 20000, "lt")),
    ("pricier", None, (35000, "gt", None, None)),
    ("pricier", "đắt hơn 5k", (35000, "gt", None, None)),
    ("pricier", "tối đa 50k", (35000, "gt", 50000, "lte")),
    ("pricier", "dưới 30k", (None, None, 30000, "lt")),
    ("pricier", "40k", (40000, "gt", None, None)),
    ("pricier", "trên 30k", (30000, "gt", None, None)),
])
def test_said_price_with_comparison(compare, gia, expected):
    assert limits(compare, gia) == expected


def test_keeps_old_conditions_and_shown():
    c, _ = constraints_from(Ask(gia="dưới 30k", compare="cheaper"), BEFORE)
    assert c.temp == "hot" and c.exclude == ("x",)


def test_no_previous_suggestion():
    assert limits("cheaper", "dưới 30k", None) == (None, None, 30000, "lt")  # đã nói giá → không hỏi lại
    for gia in (None, "5k"):
        c, ask = constraints_from(Ask(gia=gia, compare="cheaper"), None)
        assert c is None and ask
